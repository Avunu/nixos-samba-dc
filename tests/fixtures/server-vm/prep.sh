# Test-only stand-ins for what the deployment provides. They run before
# the DC, and they are not part of the module. ipa0 carries the DC's stable address.
# appnet0 carries a node-specific address, which Samba must not advertise. The certificates
# are a test root, an intermediate and two leaves: v1 is installed, and v2 is kept for the
# renewal test. The passwords are test values, in files that only root can read.
#
# The two-node tests put the DC's address on eth1, where the client can reach it, and then
# no dummy is needed. Without that address, the DC's dummy interface is created as before.
umask 077

addresses=$(ip -4 -o addr show)
if ! grep -q ' 198\.51\.100\.10/' <<<"$addresses"; then
  ip link add ipa0 type dummy
  ip addr add 198.51.100.10/32 dev ipa0
  ip link set ipa0 up
fi
ip link add appnet0 type dummy
ip addr add 203.0.113.10/24 dev appnet0
ip link set appnet0 up

ssl=/var/lib/samba-test/tls
install -d -m 0700 -o root -g root "$ssl"
cd "$ssl" || exit 1
openssl req -x509 -newkey rsa:2048 -nodes -keyout root.key -out root.pem -days 30 \
  -subj "/CN=Test Root" -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
printf 'basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n' > ca.ext
openssl req -newkey rsa:2048 -nodes -keyout int.key -out int.csr -subj "/CN=Test Intermediate" 2>/dev/null
openssl x509 -req -in int.csr -CA root.pem -CAkey root.key -CAcreateserial -out int.pem \
  -days 30 -extfile ca.ext 2>/dev/null
printf 'basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:dc1.ad.example.com,IP:198.51.100.10\n' > leaf.ext
# The leaves are ECDSA P-384, the key type the module requests. The root and intermediate stay RSA.
for version in v1 v2; do
  openssl req -newkey ec -pkeyopt ec_paramgen_curve:secp384r1 -nodes -keyout "$version.key" -out "$version.csr" \
    -subj "/CN=dc1.ad.example.com" 2>/dev/null
  openssl x509 -req -in "$version.csr" -CA int.pem -CAkey int.key -CAcreateserial \
    -out "$version.pem" -days 30 -extfile leaf.ext 2>/dev/null
  cat "$version.pem" int.pem > "$version-chain.pem"
done

tls=/var/lib/samba/private/tls
install -d -m 0700 -o root -g root "$tls"
install -m 0600 -o root -g root v1.key "$tls/key.pem"
install -m 0644 -o root -g root v1-chain.pem "$tls/cert.pem"
install -m 0644 -o root -g root root.pem "$tls/ca.pem"

printf '%s' 'Admin-Test-2026-Passphrase!' > /var/lib/samba-test/admin-password
printf '%s' 'Bind-Test-2026-Passphrase!' > /var/lib/samba-test/bind-password
