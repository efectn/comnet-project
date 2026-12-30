#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

./scripts/mqtt-setup.sh
mkdir -p results/raw
docker compose config --quiet
docker compose --all-resources up -d --build --wait --wait-timeout 90
for client in client1 client2; do
    docker compose exec -T proxy cat /data/caddy/pki/authorities/local/root.crt |
        docker compose exec -T "$client" sh -ec '
            cat > /usr/local/share/ca-certificates/campus.crt
            update-ca-certificates
            curl -fsS --retry 5 --retry-all-errors --max-time 5 "https://$PORTAL/health"
        '
done
