#!/usr/bin/env bash
# Task 5.2: put the local SITL run back to a known state before each attempt.
#
# Every flight of the campaign starts from the same point: no leftover PX4,
# Gazebo or ROS process, a cleared Gazebo partition and a fresh run directory.
# The world seed itself is passed to Gazebo by the caller (start-sensors.sh uses
# --seed 42), so the same seed is used for every run.
set -o pipefail

PATTERNS=(
  "[r]un_subscribe_msckf"
  "[r]os_gz_bridge"
  "[g]z sim"
  "[p]x4-gazebo/bin/px4"
)

stop_processes() {
  local found=0
  for pattern in "${PATTERNS[@]}"; do
    if pgrep -f "$pattern" >/dev/null; then
      found=1
      pkill -TERM -f "$pattern" 2>/dev/null || true
    fi
  done
  if (( found )); then
    sleep 3
    for pattern in "${PATTERNS[@]}"; do
      pkill -KILL -f "$pattern" 2>/dev/null || true
    done
  fi
}

show_state() {
  echo "--- kalan süreçler ---"
  local any=0
  for pattern in "${PATTERNS[@]}"; do
    if pgrep -f "$pattern" >/dev/null; then
      any=1
      pgrep -af "$pattern" | head -3
    fi
  done
  (( any )) || echo "yok"
  echo "--- bölmeler ---"
  ls -d "$HOME"/.gz/sim/* 2>/dev/null | head -5 || echo "yok"
}

case "${1:---reset}" in
  --check)
    show_state
    ;;
  --reset)
    echo "SITL sıfırlanıyor (bölme: ${GZ_PARTITION:-rescue-vio-pilot})"
    stop_processes
    rm -rf "${XDG_DATA_HOME:-$HOME/.gz}" 2>/dev/null || true
    show_state
    echo "hazır"
    ;;
  *)
    echo "kullanım: $0 [--reset|--check]" >&2
    exit 2
    ;;
esac
