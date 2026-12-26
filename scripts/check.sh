#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p evidence
out=$(mktemp -d "evidence/$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
echo "$out"
exec > >(tee "$out/check.log") 2>&1

run() {
    docker compose exec -T "$@"
}

uname -srm
grep PRETTY_NAME /etc/os-release
docker version --format 'Docker {{.Client.Version}} / {{.Server.Version}}'
docker compose version
docker compose --all-resources config -q
echo "Compose config OK"
docker compose ps
run proxy caddy version
run app1 python --version
run client1 sh -ec 'curl --version; dig -v; tcpdump --version; ip -V; openssl version'

proxy=$(docker compose ps -q proxy)
project=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$proxy")
docker network inspect "${project}_"{users,devices,backend} \
    -f '{{.Name}} internal={{.Internal}} {{json .IPAM.Config}} {{range .Containers}}{{.Name}}={{.IPv4Address}} {{end}}'
[[ $(docker network inspect "${project}_backend" -f '{{.Internal}}') == true ]]
[[ $(run proxy cat /proc/sys/net/ipv4/ip_forward) == 0 ]]

check_networks() {
    local id networks
    id=$(docker compose ps -q "$1")
    networks=$(docker inspect -f '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}' "$id")
    echo "$1: $networks"
    [[ $networks == "$2 " ]]
    run "$1" sh -ec 'ip addr; ip route'
}

ip_of() {
    docker inspect -f "{{(index .NetworkSettings.Networks \"${project}_$2\").IPAddress}}" "$(docker compose ps -q "$1")"
}

for client in client1 client2; do check_networks "$client" "${project}_users"; done
for app in app1 app2; do check_networks "$app" "${project}_backend"; done
check_networks proxy "${project}_backend ${project}_users"

# Observe Caddy's probes before sending client requests.
backend_ip=$(ip_of proxy backend)
since=$(date -u +%FT%TZ)
sleep 3
for app in app1 app2; do
    docker compose logs --since "$since" "$app" | grep -F "$backend_ip - - " | grep -F '"GET /health HTTP/1.1" 200'
done

for client in client1 client2; do
    portal=$(run "$client" printenv PORTAL)
    echo "$client -> $portal"
    run "$client" dig "$portal" A
    [[ $(run "$client" dig +short "$portal" A) == "$(ip_of proxy users)" ]]
    health=$(run "$client" curl -vsS --max-time 5 -w '%{http_code}' "https://$portal/health")
    echo "$health"
    [[ $health == $'ok\n200' ]]

    replies=()
    for _ in {1..4}; do
        replies+=("$(run "$client" curl -fsS --max-time 5 "https://$portal/")")
    done
    echo "${replies[*]}"
    [[ ${replies[*]} == "app1 app2 app1 app2" || ${replies[*]} == "app2 app1 app2 app1" ]]

    client_ip=$(ip_of "$client" users)
    docker compose logs --since "$since" --no-log-prefix proxy |
        grep -F '"logger":"http.log.access"' | grep -F "\"remote_ip\":\"$client_ip\"" |
        grep -F '"status":200' | tail -n 1

    for app in app1 app2; do
        url="http://$(ip_of "$app" backend):8080/health"
        echo "proxy -> $app $url"
        [[ $(run proxy wget -T 3 -qO- "$url") == ok ]]
        echo "$client -> $url"
        # Accept only connection failure or timeout before TCP connects.
        code=0
        peer=$(run "$client" curl -sS -o /dev/null -w '%{remote_ip}' --max-time 2 "$url") || code=$?
        [[ -z $peer && ( $code == 7 || $code == 28 ) ]]
    done
done
echo "Web and isolation checks passed"
