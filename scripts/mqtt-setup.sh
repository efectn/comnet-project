#!/usr/bin/env bash
# Create the local MQTT CA, broker certificate and test accounts once.
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v openssl >/dev/null; then
    echo "Install openssl to create the MQTT certificates." >&2
    exit 1
fi

dir=config/mosquitto/generated
users=(sensor1 sensor2 collector)
umask 077
mkdir -p "$dir"

if [[ ! -s $dir/ca.key || ! -s $dir/ca.crt ]]; then
    openssl req -x509 -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
        -keyout "$dir/ca.key" -out "$dir/ca.crt" -days 1825 \
        -subj "/CN=Smart Campus MQTT CA" -config <(cat <<'EOF'
[req]
distinguished_name = dn
x509_extensions = ca
[dn]
[ca]
basicConstraints = critical, CA:TRUE
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid:always
EOF
)
    rm -f "$dir/server.crt"
fi

# Clients connect with the Compose service name, so it must be in the SAN.
if [[ ! -s $dir/server.key || ! -s $dir/server.crt ]]; then
    openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
        -keyout "$dir/server.key" -out "$dir/server.csr" -subj "/CN=broker"
    openssl x509 -req -in "$dir/server.csr" -CA "$dir/ca.crt" -CAkey "$dir/ca.key" \
        -CAcreateserial -CAserial "$dir/ca.srl" -days 365 -out "$dir/server.crt" \
        -extfile <(cat <<'EOF'
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = DNS:broker
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid, issuer
EOF
)
    rm -f "$dir/server.csr"
fi
openssl verify -CAfile "$dir/ca.crt" "$dir/server.crt"

new_password=false
for user in "${users[@]}"; do
    if [[ ! -s $dir/$user.password ]]; then
        openssl rand -hex 16 > "$dir/$user.password"
        new_password=true
    fi
done

if [[ $new_password == true || ! -s $dir/passwd ]]; then
    # Compose mounts this path on broker, so it must exist as a file first.
    touch "$dir/passwd"
    for user in "${users[@]}"; do
        printf '%s:%s\n' "$user" "$(cat "$dir/$user.password")"
    done | docker compose run --rm --no-deps --entrypoint "" -T broker sh -ec '
        umask 077
        cat > /tmp/passwd
        mosquitto_passwd -U /tmp/passwd >&2
        cat /tmp/passwd
    ' > "$dir/passwd.new"
    [[ $(wc -l < "$dir/passwd.new") -eq ${#users[@]} ]]
    mv "$dir/passwd.new" "$dir/passwd"
fi
echo "MQTT certificates and accounts are in $dir"
