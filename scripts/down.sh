#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1:-}" in
    "") docker compose --all-resources down ;;
    --clean)
        docker compose --all-resources down --volumes
        rm -rf config/mosquitto/generated
        ;;
    *) echo "Usage: $0 [--clean]" >&2; exit 2 ;;
esac
