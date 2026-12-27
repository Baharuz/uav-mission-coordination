#!/usr/bin/env bash
# Tek komutla ATLAS UAV Mission Coordination yığınını başlatır / durdurur / kontrol eder.
# Kullanım:
#   ./scripts/start-all.sh [start|stop|restart|status] [--no-sim] [--headless] [--no-wait]
# Ortam değişkenleri (isteğe bağlı):
#   ATLAS_PORT=5173          (otomatik seçim: 5173, 5174, 5175)
#   GZ_PARTITION=atlas-sitl-gui
#   RUNTIME_DIR=.../work/runtime
#   PX4_PACKAGE=.../opt/px4-gazebo

# Bu dosya çalıştırılmalıdır. source ile çağrılması terminal kabuğunu etkiler.
if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
  printf '%s\n' 'Bu betiği source ile çalıştırmayın. bash scripts/start-all.sh start --headless komutunu kullanın.' >&2
  return 0
fi

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="${RUNTIME_DIR:-$(cd "$PROJECT_DIR/../runtime" 2>/dev/null && pwd || true)}"
PX4_PACKAGE="${PX4_PACKAGE:-/home/bahar/Documents/Codex/2026-12-03/g/work/px4-package/opt/px4-gazebo}"
GZ_PARTITION="${GZ_PARTITION:-atlas-sitl-gui}"

STATE_DIR="$PROJECT_DIR/.px4-run/stack"
PID_DIR="$STATE_DIR/pids"
LOG_DIR="$STATE_DIR/logs"
SIM_DIR="/tmp/${GZ_PARTITION}"

# Taşınabilir çalışma ortamı yolları
PG_BIN="$RUNTIME_DIR/pg-embedded/node_modules/@embedded-postgres/linux-x64/native/bin/postgres"
PG_DATA="${PG_DATA:-$RUNTIME_DIR/pg-data}"
PG_CTL="${PG_BIN%/*}/pg_ctl"
PG_PORT="${PG_PORT:-55432}"

RABBIT_DIR="$RUNTIME_DIR/rabbit-debs"
EPMD_BIN="$RABBIT_DIR/root/usr/lib/erlang/erts-13.2.2.5/bin/epmd"
RABBIT_BIN="$RABBIT_DIR/root/usr/lib/rabbitmq/bin/rabbitmq-server"
RABBIT_LOG_DIR="/tmp/atlas-rabbit-logs"

NODE_BIN="$RUNTIME_DIR/node/bin/node"
MVN_BIN="$RUNTIME_DIR/maven/bin/mvn"
MVN_REPO="$RUNTIME_DIR/maven-repository"
PX4_PYTHON="$RUNTIME_DIR/px4-ev/venv/bin/python"

# Sistemde global kurulum varsa fallback
[[ -x "$NODE_BIN" ]] || NODE_BIN="$(command -v node || true)"
[[ -x "$MVN_BIN" ]] || MVN_BIN="$(command -v mvn || true)"
if [[ ! -x "$PX4_PYTHON" && -x "$PROJECT_DIR/.px4-run/venv/bin/python" ]]; then
  PX4_PYTHON="$PROJECT_DIR/.px4-run/venv/bin/python"
fi

ACTION="start"
WITH_SIM=1
HEADLESS=0
WAIT_FOR_ENTER=1
INTERACTIVE=0
if [[ -t 0 && -t 1 ]]; then INTERACTIVE=1; fi
for arg in "$@"; do
  if [[ "$arg" == --no-wait ]]; then WAIT_FOR_ENTER=0; fi
done

# Kullanıcı terminalde çalıştırdığında sonuç veya hata ekranda kalır.
finish() {
  local result=$?
  trap - EXIT
  if (( result != 0 )); then
    printf '\n[ATLAS] İşlem başarısız (çıkış kodu %s). Günlükler: %s\n' "$result" "$LOG_DIR" >&2
  fi
  if [[ -e "/proc/$$/fd/9" ]]; then exec 9>&-; fi
  if (( WAIT_FOR_ENTER )) && (( INTERACTIVE )) && [[ "$ACTION" == start || "$ACTION" == restart ]]; then
    printf '\nDevam etmek için Enter tuşuna basın... '
    IFS= read -r _ || true
  fi
  exit "$result"
}
trap finish EXIT

for arg in "$@"; do
  case "$arg" in
    start|stop|restart|status) ACTION="$arg" ;;
    --no-sim) WITH_SIM=0 ;;
    --headless) HEADLESS=1 ;;
    --no-wait) WAIT_FOR_ENTER=0 ;;
    -h|--help)
      sed -n '2,10p' "$0" | sed 's/^# \?//'
      WAIT_FOR_ENTER=0
      exit 0
      ;;
    *)
      echo "Bilinmeyen argüman: $arg" >&2
      echo "Kullanım: $0 [start|stop|restart|status] [--no-sim] [--headless] [--no-wait]" >&2
      exit 1
      ;;
  esac
done

log()  { printf '\033[1;34m[ATLAS]\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m[ OK  ]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[UYARI]\033[0m %s\n' "$*"; }
err()  { printf '\033[1;31m[HATA ]\033[0m %s\n' "$*" >&2; }

tcp_listening() {
  local port="$1"
  [[ "$port" =~ ^[0-9]{1,5}$ ]] && [[ -n "$(ss -H -tln "sport = :$port")" ]]
}

udp_listening() {
  local port="$1"
  [[ "$port" =~ ^[0-9]{1,5}$ ]] && [[ -n "$(ss -H -uln "sport = :$port")" ]]
}

wait_tcp() {
  local name="$1" port="$2" timeout="${3:-30}"
  local elapsed=0
  while ! tcp_listening "$port"; do
    if (( elapsed >= timeout )); then
      err "$name (TCP:$port) ${timeout}s içinde ayağa kalkmadı. Log: $LOG_DIR/${name}.log"
      return 1
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done
  ok "$name hazır (TCP:$port)"
}

wait_udp() {
  local name="$1" port="$2" timeout="${3:-30}"
  local elapsed=0
  while ! udp_listening "$port"; do
    if (( elapsed >= timeout )); then
      err "$name (UDP:$port) ${timeout}s içinde ayağa kalkmadı. Log: $LOG_DIR/${name}.log"
      return 1
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done
  ok "$name hazır (UDP:$port)"
}

# PID tekrar kullanıldığında eski bir kaydın başka bir süreci durdurmasını engeller.
owned_process() {
  local pid=$1 expected=$2 stat
  local -a fields
  [[ "$pid" =~ ^[1-9][0-9]*$ && "$expected" =~ ^[0-9]+$ ]] || return 1
  { IFS= read -r stat < "/proc/$pid/stat"; } 2>/dev/null || return 1
  read -r -a fields <<< "${stat##*) }"
  [[ "${fields[0]:-}" != Z && "${fields[2]:-}" == "$pid" &&
     "${fields[3]:-}" == "$pid" && "${fields[19]:-}" == "$expected" ]]
}

launch_bg() {
  local name=$1
  shift
  mkdir -p "$PID_DIR" "$LOG_DIR"
  setsid bash -c '
    file=$1
    shift
    IFS= read -r stat < /proc/$$/stat || exit 1
    read -r -a fields <<< "${stat##*) }"
    printf "%s %s\n" "$$" "${fields[19]}" > "$file" || exit 1
    exec "$@"
  ' bash "$PID_DIR/$name.pid" "$@" > "$LOG_DIR/$name.log" 2>&1 < /dev/null 9>&- &
}

launch_in() {
  local name=$1 directory=$2
  shift 2
  launch_bg "$name" bash -c 'cd "$1" || exit; shift; exec "$@"' bash "$directory" "$@"
}

is_pid_running() {
  local pid stamp
  { read -r pid stamp < "$PID_DIR/$1.pid"; } 2>/dev/null || return 1
  owned_process "$pid" "$stamp"
}

stop_one() {
  local name=$1 pidfile="$PID_DIR/$1.pid" pid stamp signal=TERM
  [[ -f "$pidfile" ]] || return 0
  if read -r pid stamp < "$pidfile" && owned_process "$pid" "$stamp"; then
    [[ "$name" != postgres ]] || signal=INT
    kill "-$signal" -- "-$pid" || return 1
    local i
    for ((i = 0; i < 40; i++)); do
      owned_process "$pid" "$stamp" || break
      sleep 0.5
    done
    if owned_process "$pid" "$stamp"; then
      err "$name kapanmadı. Süreç kaydı korundu ($pid)."
      return 1
    fi
    ok "$name durduruldu (PID $pid)"
  else
    warn "$name için geçerli sahiplik kaydı yok."
  fi
  unlink "$pidfile"
}

stop_all() {
  log "Başlatılan servisler durduruluyor..."
  local services=(
    px4-fleet
    px4-uav-003 px4-uav-002 px4-uav-001
    gazebo
    atlas-frontend
    fleet-soap
    camel-esb
    api-gateway
    telemetry-service
    mission-service
    rabbitmq
    epmd
    postgres
  )
  local failed=0
  for svc in "${services[@]}"; do
    stop_one "$svc" || failed=1
  done
  (( failed == 0 )) || return 1
  [[ ! -f "$STATE_DIR/atlas-port" ]] || unlink "$STATE_DIR/atlas-port"
  ok "Tüm yönetilen süreçler durduruldu."
}

choose_atlas_port() {
  if [[ -n "${ATLAS_PORT:-}" ]]; then
    if [[ ! "$ATLAS_PORT" =~ ^[1-9][0-9]{0,4}$ ]] || (( ATLAS_PORT > 65535 )); then
      err "ATLAS_PORT 1–65535 aralığında olmalı."
      return 1
    fi
    if tcp_listening "$ATLAS_PORT"; then
      err "Belirtilen ATLAS_PORT=$ATLAS_PORT zaten kullanımda."
      return 1
    fi
    echo "$ATLAS_PORT"
    return 0
  fi
  for candidate in 5173 5174 5175; do
    if ! tcp_listening "$candidate"; then
      echo "$candidate"
      return 0
    fi
  done
  err "5173-5175 portlarının tamamı dolu. ATLAS_PORT=... ile boş bir port belirtin."
  return 1
}

check_prereqs() {
  local missing=0
  for bin in "$NODE_BIN" "$MVN_BIN" "$PG_BIN" "$PG_CTL" "$RABBIT_BIN" python3 java curl ss setsid; do
    if [[ -z "$bin" ]] || ! command -v "$bin" >/dev/null 2>&1 && [[ ! -x "$bin" ]]; then
      err "Gerekli ikili dosya bulunamadı: $bin"
      missing=1
    fi
  done
  if (( WITH_SIM )); then
    if [[ ! -x "$PX4_PACKAGE/bin/px4" ]]; then
      err "PX4 paketi bulunamadı: $PX4_PACKAGE/bin/px4"
      missing=1
    fi
    if [[ ! -x "$PX4_PYTHON" ]]; then
      err "MAVSDK Python ortamı bulunamadı: $PX4_PYTHON"
      missing=1
    fi
    if [[ ! -f /opt/ros/jazzy/setup.bash ]]; then
      err "ROS Jazzy setup dosyası bulunamadı: /opt/ros/jazzy/setup.bash"
      missing=1
    fi
  fi
  if [[ ! -s "$PG_DATA/PG_VERSION" ]]; then
    err "Hazırlanmış PostgreSQL veri dizini bulunamadı: $PG_DATA"
    missing=1
  fi
  if ! python3 -c 'import lxml.etree' 2>/dev/null; then
    err "Fleet SOAP için Python lxml bulunamadı."
    missing=1
  fi
  (( missing == 0 ))
}

verify_stack() {
  local origin="http://localhost:$1" cors
  if ! curl -fsS --max-time 5 http://127.0.0.1:3001/health >/dev/null; then
    err "Mission Service sağlık kontrolü başarısız. Veritabanı bağlantısını kontrol edin."
    return 1
  fi
  cors="$(curl -fsS --max-time 5 -o /dev/null -D - -X OPTIONS \
    -H "Origin: $origin" -H 'Access-Control-Request-Method: GET' \
    -H 'Access-Control-Request-Headers: x-api-key' http://127.0.0.1:3000/api/fleet)" || return 1
  if ! tr -d '\r' <<< "$cors" | grep -Fxi "access-control-allow-origin: $origin" >/dev/null; then
    err "Gateway CORS ayarı $origin ile uyuşmuyor. Gateway FRONTEND_ORIGIN değerini kontrol edin."
    return 1
  fi
  if ! (
    cd "$PROJECT_DIR/services/api-gateway"
    FRONTEND_URL="$origin" "$NODE_BIN" --env-file-if-exists=.env -e '
      const { spawnSync } = require("node:child_process");
      process.exit(spawnSync("python3", [process.argv[1]], { stdio: "inherit" }).status ?? 1);
    ' "$PROJECT_DIR/scripts/verify-demo-health.py"
  ); then
    err "SOA sağlık testi başarısız. Log dizini: $LOG_DIR"
    return 1
  fi
}

verify_sim() {
  if ! (
    cd "$PROJECT_DIR/services/api-gateway"
    "$NODE_BIN" --env-file-if-exists=.env -e '
      const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
      const expected = [1, 2, 3].map(id => "UAV-00" + id);
      (async () => {
        for (let attempt = 0; attempt < 45; attempt++) {
          try {
            const res = await fetch("http://127.0.0.1:3000/api/fleet", {
              headers: { "x-api-key": process.env.VIEWER_API_KEY },
              signal: AbortSignal.timeout(2000)
            });
            if (res.ok) {
              const fleet = await res.json();
              if (expected.every((serial, index) => fleet.some(row =>
                row.serial_number === serial && row.connected === true &&
                row.mav_system_id === index + 1))) return;
            }
          } catch {}
          await sleep(1000);
        }
        process.exitCode = 1;
      })();
    '
  ); then
    err "Üç PX4 aracının canlı telemetrisi /api/fleet üzerinde doğrulanamadı."
    return 1
  fi
  ok "UAV-001, UAV-002 ve UAV-003 canlı telemetrisi API üzerinden doğrulandı."
}

start_all() {
  mkdir -p "$PID_DIR" "$LOG_DIR"
  check_prereqs
  ss -H -tln >/dev/null || { err "Yerel portlar kontrol edilemedi."; return 1; }

  local atlas_port="" reuse_frontend=0
  if is_pid_running atlas-frontend && [[ -f "$STATE_DIR/atlas-port" ]]; then
    local saved_port
    saved_port="$(cat "$STATE_DIR/atlas-port")"
    if tcp_listening "$saved_port"; then
      atlas_port="$saved_port"
      reuse_frontend=1
    fi
  fi
  # A second terminal may see the ports but not the original PID namespace.
  # Reuse only the local production build. Never adopt or stop a foreign PID.
  if [[ -z "$atlas_port" && -f "$STATE_DIR/atlas-port" && -f "$PROJECT_DIR/frontend/dist/index.html" ]]; then
    local previous_port
    previous_port="${ATLAS_PORT:-$(cat "$STATE_DIR/atlas-port")}"
    if tcp_listening "$previous_port" && tcp_listening 3000 &&
       curl -fsS --max-time 3 "http://localhost:$previous_port/" | cmp -s - "$PROJECT_DIR/frontend/dist/index.html"; then
      atlas_port="$previous_port"
      reuse_frontend=1
      echo "$atlas_port" > "$STATE_DIR/atlas-port"
    fi
  fi
  if [[ -z "$atlas_port" ]]; then
    atlas_port="$(choose_atlas_port)"
    echo "$atlas_port" > "$STATE_DIR/atlas-port"
    if [[ "$atlas_port" != "5173" ]]; then
      warn "5173 portu başka bir süreç tarafından kullanılıyor; ATLAS $atlas_port portunda başlatılacak."
    fi
  fi

  # 1. PostgreSQL (55432)
  if tcp_listening "$PG_PORT"; then
    ok "PostgreSQL zaten çalışıyor (TCP:$PG_PORT)"
  else
    log "PostgreSQL başlatılıyor (TCP:$PG_PORT)..."
    if "$PG_CTL" status -D "$PG_DATA" >/dev/null 2>&1; then
      err "PostgreSQL bu veri dizininde çalışıyor ancak $PG_PORT portunu dinlemiyor."
      return 1
    fi
    launch_bg postgres "$PG_BIN" -D "$PG_DATA" -h 127.0.0.1 -p "$PG_PORT" -k /tmp
    wait_tcp postgres "$PG_PORT" 25
  fi

  # 2. RabbitMQ (5672 / 15672)
  if tcp_listening 5672; then
    ok "RabbitMQ zaten çalışıyor (TCP:5672)"
  else
    log "RabbitMQ (EPMD + Broker) başlatılıyor (TCP:5672)..."
    if ! tcp_listening 4369 && [[ -x "$EPMD_BIN" ]]; then
      launch_bg epmd "$EPMD_BIN"
      wait_tcp epmd 4369 10
    fi
    mkdir -p "$RABBIT_LOG_DIR"
    launch_bg rabbitmq env \
      HOME="$RABBIT_DIR/data" \
      PATH="$RABBIT_DIR/root/usr/bin:$RABBIT_DIR/root/usr/lib/rabbitmq/bin:/usr/bin:/bin" \
      RABBITMQ_HOME="$RABBIT_DIR/root/usr/lib/rabbitmq/lib/rabbitmq_server-3.12.1" \
      RABBITMQ_CONFIG_FILE="$RABBIT_DIR/rabbitmq.conf" \
      RABBITMQ_MNESIA_BASE="$RABBIT_DIR/data" \
      RABBITMQ_LOG_BASE="$RABBIT_LOG_DIR" \
      RABBITMQ_ENABLED_PLUGINS_FILE="$RABBIT_DIR/enabled_plugins" \
      RABBITMQ_NODENAME="rabbit@localhost" \
      RABBITMQ_PID_FILE="$RABBIT_LOG_DIR/rabbit.pid" \
      "$RABBIT_BIN"
    wait_tcp rabbitmq 5672 40
  fi

  # 3. Mission Service (3001)
  if tcp_listening 3001; then
    ok "Mission Service zaten çalışıyor (TCP:3001)"
  else
    log "Mission Service başlatılıyor (TCP:3001)..."
    launch_in mission-service "$PROJECT_DIR/services/mission-service" \
      "$NODE_BIN" --env-file-if-exists=.env server.js
    wait_tcp mission-service 3001 20
  fi

  # 4. Telemetry Service (50051 gRPC / 50052 HTTP)
  if tcp_listening 50051 && tcp_listening 50052; then
    ok "Telemetry Service zaten çalışıyor (TCP:50051 / 50052)"
  else
    log "Telemetry Service başlatılıyor (TCP:50051 / 50052)..."
    launch_in telemetry-service "$PROJECT_DIR/services/telemetry-service" \
      "$NODE_BIN" --env-file-if-exists=.env server.js
    wait_tcp telemetry-service 50051 20
    wait_tcp telemetry-service 50052 20
  fi

  # 5. API Gateway (3000)
  if tcp_listening 3000; then
    ok "API Gateway zaten çalışıyor (TCP:3000)"
  else
    log "API Gateway başlatılıyor (TCP:3000, FRONTEND_ORIGIN=http://localhost:${atlas_port})..."
    launch_in api-gateway "$PROJECT_DIR/services/api-gateway" \
      env FRONTEND_ORIGIN="http://localhost:$atlas_port" "$NODE_BIN" server.js
    wait_tcp api-gateway 3000 20
  fi

  # 6. Fleet SOAP (8082)
  if tcp_listening 8082; then
    ok "Fleet SOAP zaten çalışıyor (TCP:8082)"
  else
    log "Fleet SOAP başlatılıyor (TCP:8082)..."
    launch_in fleet-soap "$PROJECT_DIR/services/fleet-soap" \
      env FLEET_SOAP_PORT=8082 python3 server.py
    wait_tcp fleet-soap 8082 20
  fi

  # 7. Apache Camel ESB (8081)
  if tcp_listening 8081; then
    ok "Apache Camel ESB zaten çalışıyor (TCP:8081)"
  else
    log "Apache Camel ESB derlenip başlatılıyor (TCP:8081)..."
    local mvn_opts=()
    if [[ -d "$MVN_REPO" ]]; then
      mvn_opts+=("-Dmaven.repo.local=$MVN_REPO")
    fi
    launch_in camel-esb "$PROJECT_DIR/services/integration-service" \
      "$MVN_BIN" "${mvn_opts[@]}" compile exec:java
    wait_tcp camel-esb 8081 60
  fi

  # 8. ATLAS Frontend (5173 veya 5174)
  if (( reuse_frontend )); then
    ok "ATLAS arayüzü zaten çalışıyor (http://localhost:${atlas_port})"
  else
    log "ATLAS arayüzü başlatılıyor (http://localhost:${atlas_port})..."
    (
      cd "$PROJECT_DIR/frontend"
      export PATH="${NODE_BIN%/*}:$PATH"
      VITE_API_URL=http://localhost:3000 "$NODE_BIN" node_modules/vite/bin/vite.js build
    )
    launch_in atlas-frontend "$PROJECT_DIR/frontend" env PATH="${NODE_BIN%/*}:$PATH" \
      "$NODE_BIN" node_modules/vite/bin/vite.js preview --host localhost --port "$atlas_port" --strictPort
    wait_tcp atlas-frontend "$atlas_port" 25
  fi

  verify_stack "$atlas_port" || return 1

  # 9. Gazebo + 3x PX4 + MAVSDK (isteğe bağlı --no-sim ile atlanabilir)
  if (( WITH_SIM )); then
    (
      set +u
      source /opt/ros/jazzy/setup.bash
      set -u
      export GZ_PARTITION
      export GZ_SIM_RESOURCE_PATH="$PX4_PACKAGE/share/gz/models:$PX4_PACKAGE/share/gz/worlds"
      export GZ_SIM_SERVER_CONFIG_PATH="$PX4_PACKAGE/share/gz/server.config"
      export GZ_SIM_SYSTEM_PLUGIN_PATH="$PX4_PACKAGE/lib/gz/plugins"
      export GZ_HOMEDIR="$SIM_DIR" GZ_FUEL_CACHE_PATH="$SIM_DIR/fuel" GZ_LOG_PATH="$SIM_DIR/log"
      mkdir -p "$SIM_DIR/log" "$SIM_DIR/fuel" \
        "$SIM_DIR/vehicle-0" "$SIM_DIR/vehicle-1" "$SIM_DIR/vehicle-2"
      ln -sfn "$PX4_PACKAGE/etc" "$SIM_DIR/vehicle-0/etc"
      ln -sfn "$PX4_PACKAGE/etc" "$SIM_DIR/vehicle-1/etc"
      ln -sfn "$PX4_PACKAGE/etc" "$SIM_DIR/vehicle-2/etc"

      if is_pid_running gazebo; then
        ok "Gazebo zaten çalışıyor (GZ_PARTITION=$GZ_PARTITION)"
      else
        local gz_args=(-r)
        if (( HEADLESS )); then
          gz_args=(-s -r)
          log "Gazebo (headless) başlatılıyor (GZ_PARTITION=$GZ_PARTITION)..."
        else
          log "Gazebo GUI başlatılıyor (GZ_PARTITION=$GZ_PARTITION)..."
        fi

        launch_bg gazebo gz sim "${gz_args[@]}" "$PX4_PACKAGE/share/gz/worlds/default.sdf"

        local gz_ready=0
        for _ in $(seq 1 30); do
          if gz topic -l 2>/dev/null | grep '^/world/default/clock$'; then
            gz_ready=1
            break
          fi
          sleep 1
        done
        if (( ! gz_ready )); then
          err "Gazebo hazır hale gelmedi. Log: $LOG_DIR/gazebo.log"
          return 1
        fi
        ok "Gazebo dünyası hazır (GZ_PARTITION=$GZ_PARTITION)"
      fi

      local specs=(
        "px4-uav-001:0:1:0,0:14580"
        "px4-uav-002:1:2:3,0:14581"
        "px4-uav-003:2:3:0,3:14582"
      )
      for spec in "${specs[@]}"; do
        IFS=':' read -r name inst sysid pose udp_src <<< "$spec"
        if udp_listening "$udp_src"; then
          ok "$name zaten çalışıyor (UDP:$udp_src)"
          continue
        fi
        log "$name başlatılıyor (instance=$inst, MAV_SYS_ID=$sysid, pose=$pose)..."
        launch_in "$name" "$SIM_DIR/vehicle-$inst" env \
          PX4_GZ_STANDALONE=1 PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500 \
          PX4_GZ_WORLD=default PX4_GZ_MODEL_POSE="$pose" PX4_PARAM_MAV_SYS_ID="$sysid" \
          "$PX4_PACKAGE/bin/px4" -i "$inst" -d
      done

      wait_udp px4-uav-001 14580 40
      wait_udp px4-uav-002 14581 40
      wait_udp px4-uav-003 14582 40

      if is_pid_running px4-fleet && udp_listening 14540 && udp_listening 14541 && udp_listening 14542; then
        ok "MAVSDK okuyucusu (px4_fleet.py) zaten çalışıyor (UDP:14540-14542)"
      else
        log "MAVSDK üç araçlı telemetri okuyucusu (px4_fleet.py) başlatılıyor..."
        launch_in px4-fleet "$PROJECT_DIR" \
          "$PX4_PYTHON" -B services/telemetry-service/px4_fleet.py
        wait_udp px4-fleet 14540 20
        wait_udp px4-fleet 14541 20
        wait_udp px4-fleet 14542 20
      fi
      verify_sim || return 1
    )
  fi

  echo ""
  show_status
  echo ""
  log "ATLAS Arayüzü : http://localhost:${atlas_port}"
  log "Log klasörü   : $LOG_DIR"
  log "Durdurmak için: ./scripts/start-all.sh stop"
}

show_status() {
  ss -H -tln >/dev/null || { err "Yerel portlar kontrol edilemedi."; return 1; }
  local atlas_port="5173"
  if [[ -f "$STATE_DIR/atlas-port" ]]; then
    atlas_port="$(cat "$STATE_DIR/atlas-port")"
  fi

  printf '\n%-24s %-12s %-10s\n' "Servis" "Port" "Durum"
  printf '%-24s %-12s %-10s\n' "------------------------" "------------" "----------"

  local rows=(
    "PostgreSQL:tcp:$PG_PORT"
    "RabbitMQ AMQP:tcp:5672"
    "RabbitMQ Management:tcp:15672"
    "Mission Service:tcp:3001"
    "Telemetry gRPC:tcp:50051"
    "Telemetry HTTP:tcp:50052"
    "API Gateway:tcp:3000"
    "Apache Camel ESB:tcp:8081"
    "Fleet SOAP:tcp:8082"
    "ATLAS Frontend:tcp:$atlas_port"
    "PX4 UAV-001 (MAVLink):udp:14580"
    "PX4 UAV-002 (MAVLink):udp:14581"
    "PX4 UAV-003 (MAVLink):udp:14582"
    "MAVSDK UAV-001:udp:14540"
    "MAVSDK UAV-002:udp:14541"
    "MAVSDK UAV-003:udp:14542"
  )
  for row in "${rows[@]}"; do
    IFS=':' read -r label proto port <<< "$row"
    local state="KAPALI"
    if [[ "$proto" == "tcp" ]] && tcp_listening "$port"; then
      state="AKTIF"
    elif [[ "$proto" == "udp" ]] && udp_listening "$port"; then
      state="AKTIF"
    fi
    printf '%-24s %-12s %-10s\n' "$label" "${proto^^}:$port" "$state"
  done
}

if [[ "$ACTION" != status ]]; then
  mkdir -p "$STATE_DIR"
  exec 9>"$STATE_DIR/lock"
  flock -n 9 || { err "Başka bir ATLAS başlatma veya durdurma işlemi çalışıyor."; exit 1; }
  # İşlem çıktısı, terminal kapansa bile son başlatma/durdurma kaydında bulunur.
  mkdir -p "$LOG_DIR"
  if command -v tee >/dev/null; then
    exec > >(tee -a "$LOG_DIR/start-all.log" 9>&-) 2>&1
  fi
fi

case "$ACTION" in
  start)   start_all ;;
  stop)    stop_all ;;
  restart) stop_all; start_all ;;
  status)  show_status ;;
esac
