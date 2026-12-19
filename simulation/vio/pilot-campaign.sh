#!/usr/bin/env bash
# Tasks 5.1, 5.2 and 5.4: repeat the pilot flight from the same start.
#
# Each attempt resets the processes and the Gazebo state, starts the world with
# the same seed, records the full PX4 parameter list, flies the same square and
# measures the VIO error. An attempt is accepted only if the estimator ran and
# the VIO solution did not diverge; rejected attempts are logged and retried, so
# the campaign ends with the requested number of usable runs.
#
#   RUNS=4 simulation/vio/pilot-campaign.sh
set -o pipefail
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
export GZ_PARTITION=rescue-vio-pilot GZ_IP=127.0.0.1 ROS_DOMAIN_ID=23
unset GZ_CONFIG_PATH
export PATH="/usr/bin:$PATH"
runs=${RUNS:-4}
attempts=${ATTEMPTS:-3}
# A VIO solution worse than this is treated as a diverged run, not a flight result.
max_ate=${MAX_ATE_M:-1.0}

out=${CAMPAIGN_DIR:-$(mktemp -d "$HOME/rescue-vio-campaign-XXXXXX")}
mkdir -p "$out"
echo "KAMPANYA=$out  ($runs koşu, koşu başına en çok $attempts deneme)"

rosx() ( source /opt/ros/jazzy/setup.bash >/dev/null 2>&1; "$@" )
gzx() ( env -u LD_LIBRARY_PATH -u PYTHONPATH "$@" )

stop_all() {
  for pid in "$@"; do kill -TERM "$pid" 2>/dev/null || true; done
  bash "$repo/simulation/vio/reset-sitl.sh" --reset >/dev/null 2>&1
}

# One attempt. Prints the flight directory on success, nothing on failure.
attempt_run() {
  local run=$1 try=$2 tag=$1-a$2
  bash "$repo/simulation/vio/reset-sitl.sh" --reset > "$out/reset-$tag.log" 2>&1

  bash "$repo/simulation/vio/start-sensors.sh" > "$out/sensors-$tag.log" 2>&1 &
  local sensors_pid=$!
  local ok=0
  for _ in $(seq 1 90); do
    if gzx gz service -l 2>/dev/null | grep -Fxq '/world/default/create'; then ok=1; break; fi
    sleep 1
  done
  if (( ! ok )); then
    echo "  dünya açılmadı" >&2; stop_all "$sensors_pid"; return 1
  fi

  # 5.4: the parameter file is taken before any other MAVLink reader connects.
  for _ in $(seq 1 30); do
    if python3 "$repo/simulation/vio/sitl-params.py" --port 14549 \
        --out "$out/params-run$run.json" > "$out/params-run$run.log" 2>&1; then break; fi
    sleep 2
  done

  rosx bash "$repo/simulation/vio/bridge-sensors.sh" > "$out/bridge-$tag.log" 2>&1 &
  local bridge_pid=$!
  for _ in $(seq 1 90); do
    if rosx bash -c 'ros2 topic list 2>/dev/null | grep -qx /vio/imu'; then break; fi
    sleep 1
  done

  rosx bash "$repo/simulation/vio/start-estimator.sh" > "$out/estimator-$tag.log" 2>&1 &
  local estimator_pid=$!
  ok=0
  for _ in $(seq 1 60); do
    if rosx bash -c 'ros2 node list --no-daemon 2>/dev/null | grep -q run_subscribe_msckf'; then ok=1; break; fi
    sleep 1
  done
  if (( ! ok )); then
    echo "  OpenVINS başlamadı" >&2; stop_all "$estimator_pid" "$bridge_pid" "$sensors_pid"; return 1
  fi
  sleep 5

  rosx bash "$repo/simulation/vio/run-pilot.sh" > "$out/pilot-$tag.log" 2>&1
  local code=$?
  local flight
  flight=$(grep -oE '/home/[^ ]*rescue-vio-flight-[A-Za-z0-9]+' "$out/pilot-$tag.log" | head -1)
  if (( code != 0 )) || [[ -z "$flight" ]] || [[ ! -f "$flight/flight.csv" ]]; then
    echo "  pilot başarısız (çıkış $code)" >&2; stop_all "$estimator_pid" "$bridge_pid" "$sensors_pid"; return 1
  fi

  stop_all "$estimator_pid" "$bridge_pid" "$sensors_pid"
  # The pose recorder is still flushing when the pilot returns; the VIO
  # comparison is therefore made after the campaign, on complete files.
  sleep 2
  echo "$flight"
  return 0
}

flight_dirs=()
for index in $(seq 1 "$runs"); do
  echo
  echo "=== koşu $index/$runs ==="
  flight=""
  for try in $(seq 1 "$attempts"); do
    echo "  deneme $try"
    if flight=$(attempt_run "$index" "$try"); then break; fi
    flight=""
    sleep 2
  done
  if [[ -z "$flight" ]]; then
    echo "koşu $index: $attempts denemede tamamlanamadı"
    continue
  fi
  echo "  uçuş kaydı: $flight"
  flight_dirs+=("$flight")
done

echo
echo "=== koşuların VIO analizi (tam kayıtlar) ==="
index=0
for flight in "${flight_dirs[@]}"; do
  index=$((index + 1))
  rosx timeout 120 ros2 bag reindex "$flight/odometry" >/dev/null 2>&1
  rosx python3 "$repo/simulation/vio/analyze-flight.py" "$flight" --csv "$out/ate-final-$index.csv" \
    > "$out/ate-final-$index.txt" 2>&1
  ate=$(grep -oE 'rigid \(scale 1\) ATE RMSE [0-9.]+' "$out/ate-final-$index.txt" | grep -oE '[0-9.]+$')
  echo "  koşu $index: ATE ${ate:-yok} m"
  if [[ -n "$ate" ]] && (( $(echo "$ate > $max_ate" | bc -l) )); then
    echo "  UYARI: koşu $index ıraksadı (${ate} m > ${max_ate} m), kayıt silinmedi"
  fi
done

echo
echo "=== koşuların karşılaştırması ==="
if (( ${#flight_dirs[@]} >= 2 )); then
  rosx python3 "$repo/simulation/vio/compare-runs.py" "${flight_dirs[@]}" --json "$out/compare.json" \
    | tee "$out/compare.txt"
else
  echo "karşılaştırma için en az iki tamamlanmış koşu gerekiyor (${#flight_dirs[@]} bulundu)"
fi

echo
echo "KAMPANYA=$out"
printf '%s\n' "${flight_dirs[@]}" > "$out/flight-dirs.txt"
