# samba-dc-pkinit-check over generated files, one case for each fault, with no VM. The files are
# made inside the check's own build directory, so no key is in the store, and the output is a
# marker. The expected owner is passed with --owner: a build runs as an unprivileged user, so the
# files are owned by that user, and the DC's root owner is checked by the VM test (--owner root).
# checks.script "pkinit-check" gives the check pkinit-check.
{ pkgs, checks }:
let
  check = import ../lib/pkinit-check.nix { inherit pkgs; };
in
checks.script "pkinit-check"
  {
    tools = [
      check
      pkgs.coreutils
      pkgs.gnugrep
      pkgs.openssl
    ];
  }
  ''
    set -u
    check=${check}/bin/samba-dc-pkinit-check
    fail=0
    work=$PWD/pki
    mkdir -p "$work"
    cd "$work" || exit 1

    # A root CA, and a KDC certificate signed by it with the KDC usages and the KPKdc EKU.
    openssl req -x509 -newkey rsa:2048 -nodes -keyout root.key -out root.pem -days 30 \
      -subj "/CN=Test Root" -addext "basicConstraints=critical,CA:TRUE" \
      -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
    openssl req -new -newkey rsa:2048 -nodes -keyout kdc.key -out kdc.csr -subj "/CN=dc1.ad.example.com" 2>/dev/null
    printf '%s\n' "basicConstraints=critical,CA:FALSE" "keyUsage=critical,digitalSignature,keyEncipherment" \
      "extendedKeyUsage=serverAuth,1.3.6.1.5.2.3.5" \
      "subjectAltName=DNS:dc1.ad.example.com,IP:198.51.100.10" > kdc.ext
    openssl x509 -req -in kdc.csr -CA root.pem -CAkey root.key -CAcreateserial -out kdc.pem \
      -days 30 -extfile kdc.ext 2>/dev/null

    # A CRL that a minimal CA configuration signs, with the nextUpdate given.
    mkdir -p ca
    : > ca/index.txt
    echo 1000 > ca/crlnumber
    printf '%s\n' "[ ca ]" "default_ca = CA_default" "[ CA_default ]" "dir = $work/ca" \
      "database = $work/ca/index.txt" "crlnumber = $work/ca/crlnumber" \
      "default_md = sha256" "default_crl_days = 30" > ca.cnf
    openssl ca -config ca.cnf -gencrl -keyfile root.key -cert root.pem -out crl.pem -batch 2>/dev/null
    openssl ca -config ca.cnf -gencrl -keyfile root.key -cert root.pem -out stale-crl.pem -batch \
      -crl_lastupdate 20200101000000Z -crl_nextupdate 20200201000000Z 2>/dev/null

    # Each case: a label, the exit status it must have, and text its output must contain.
    owner=$(stat -c %U kdc.key)
    run() {
      label=$1
      want=$2
      text=$3
      shift 3
      # The builder runs with errexit, so a refusal (exit 1) is caught here, not left to end the script.
      got=0
      "$check" --owner "$owner" "$@" > out.txt 2>&1 || got=$?
      if [ "$got" -ne "$want" ] || ! grep -qF -- "$text" out.txt; then
        echo "FAIL $label: exit $got, want $want; wanted: $text" >&2
        cat out.txt >&2
        fail=1
      else
        echo "ok $label"
      fi
    }

    run "a good set of files" 0 "" kdc.pem kdc.key root.pem crl.pem
    run "a stale CRL only warns" 0 "nextUpdate has passed" kdc.pem kdc.key root.pem stale-crl.pem
    run "a certificate that expires within 30 days only warns" 0 "expires within 30 days" kdc.pem kdc.key root.pem

    run "a missing key" 1 "kdcKey missing.key: is missing or empty" kdc.pem missing.key root.pem
    run "a missing certificate" 1 "kdcCertificate missing.pem: is missing or empty" missing.pem kdc.key root.pem
    run "a missing CA file" 1 "caFile missing.pem: is missing or empty" kdc.pem kdc.key missing.pem

    cp kdc.key mode.key
    chmod 0644 mode.key
    run "a key with mode 0644" 1 "must be mode 0600 owned by $owner, found 644 $owner" kdc.pem mode.key root.pem
    cp kdc.key rootowned.key
    chmod 0600 rootowned.key
    "$check" --owner root kdc.pem rootowned.key root.pem > out.txt 2>&1 || true
    if grep -qF "owned by root, found 600 $owner" out.txt; then
      echo "ok a key owned by the build user is refused for root"
    else
      echo "FAIL the owner check does not name the root owner" >&2
      cat out.txt >&2
      fail=1
    fi

    openssl pkey -in kdc.key -aes256 -passout pass:encrypted -out encrypted.key 2>/dev/null
    chmod 0600 encrypted.key
    run "an encrypted key" 1 "is not an unencrypted private key" kdc.pem encrypted.key root.pem

    openssl ecparam -name prime256v1 -genkey -noout -out ec.key 2>/dev/null
    chmod 0600 ec.key
    run "an EC key" 1 "is not RSA" kdc.pem ec.key root.pem

    openssl genrsa -out other.key 2048 2>/dev/null
    chmod 0600 other.key
    run "a key that does not match the certificate" 1 "does not match kdcCertificate" kdc.pem other.key root.pem

    openssl genrsa -out small.key 1024 2>/dev/null
    chmod 0600 small.key
    openssl req -new -key small.key -out small.csr -subj "/CN=dc1.ad.example.com" 2>/dev/null
    openssl x509 -req -in small.csr -CA root.pem -CAkey root.key -CAcreateserial -out small.pem \
      -days 30 -extfile kdc.ext 2>/dev/null
    run "a 1024-bit RSA key" 1 "is an RSA key of 1024 bits" small.pem small.key root.pem

    printf '%s\n' "basicConstraints=critical,CA:FALSE" "keyUsage=critical,digitalSignature" \
      "extendedKeyUsage=serverAuth" > noeku.ext
    openssl x509 -req -in kdc.csr -CA root.pem -CAkey root.key -CAcreateserial -out noeku.pem \
      -days 30 -extfile noeku.ext 2>/dev/null
    run "no KPKdc extended key usage" 1 "lacks the id-pkinit-KPKdc extended key usage" noeku.pem kdc.key root.pem

    printf '%s\n' "basicConstraints=critical,CA:FALSE" "extendedKeyUsage=serverAuth,1.3.6.1.5.2.3.5" \
      "keyUsage=keyEncipherment" > noku.ext
    openssl x509 -req -in kdc.csr -CA root.pem -CAkey root.key -CAcreateserial -out noku.pem \
      -days 30 -extfile noku.ext 2>/dev/null
    run "no digitalSignature key usage" 1 "has no digitalSignature key usage" noku.pem kdc.key root.pem

    printf '%s\n' "basicConstraints=critical,CA:TRUE" "keyUsage=critical,keyCertSign" > ca.ext
    openssl x509 -req -in kdc.csr -CA root.pem -CAkey root.key -CAcreateserial -out cacert.pem \
      -days 30 -extfile ca.ext 2>/dev/null
    run "a CA certificate as the KDC leaf" 1 "is a CA certificate" cacert.pem kdc.key root.pem

    openssl req -x509 -newkey rsa:2048 -nodes -keyout other-root.key -out other-root.pem -days 30 \
      -subj "/CN=Other Root" -addext "basicConstraints=critical,CA:TRUE" \
      -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
    openssl x509 -req -in kdc.csr -CA other-root.pem -CAkey other-root.key -CAcreateserial \
      -out foreign.pem -days 30 -extfile kdc.ext 2>/dev/null
    run "a certificate that does not chain to caFile" 1 "does not chain to caFile" foreign.pem kdc.key root.pem

    openssl x509 -req -in kdc.csr -CA root.pem -CAkey root.key -CAcreateserial -out expired.pem \
      -extfile kdc.ext -not_before 20200101000000Z -not_after 20200102000000Z 2>/dev/null
    run "an expired KDC certificate is refused" 1 "is outside its validity period now" expired.pem kdc.key root.pem

    run "a CA file with no CA certificate" 1 "holds no CA certificate" kdc.pem kdc.key kdc.pem
    run "a CRL that does not parse" 1 "is not a certificate revocation list" kdc.pem kdc.key root.pem kdc.pem
    openssl ca -config ca.cnf -gencrl -keyfile other-root.key -cert other-root.pem -out other-crl.pem -batch 2>/dev/null
    run "a CRL signed outside caFile" 1 "is not signed by a certificate in caFile" kdc.pem kdc.key root.pem other-crl.pem

    if [ "$fail" -ne 0 ]; then exit 1; fi
    touch "$out"
  ''
