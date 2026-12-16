#!/bin/sh
# Run locally only. No password/private key is printed or committed.
set -eu
umask 077
cd "$(dirname "$0")"
mkdir -p secrets
chmod 700 secrets
if [ ! -s secrets/ap_password.txt ]; then
  python3 -c 'import secrets; print(secrets.token_hex(16))' > secrets/ap_password.txt
fi
python3 - <<'PY'
from pathlib import Path
import re, os
p=Path("secrets/ap_password.txt").read_text().strip()
if not re.fullmatch("[0-9a-f]{32}",p): raise SystemExit("Expected a generated 32-character hexadecimal AP password.")
Path("main/ap_secret.h").write_text('#pragma once\n#define NAGI_AP_PASS "'+p+'"\n')
os.chmod("main/ap_secret.h",0o600)
PY
if [ ! -s secrets/tls_key.pem ] || [ ! -s secrets/tls_cert.pem ]; then
  openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 365 -subj "/CN=Nagi local device" \
    -addext "subjectAltName=IP:192.168.4.1" -addext "basicConstraints=critical,CA:FALSE" \
    -keyout secrets/tls_key.pem -out secrets/tls_cert.pem 2>/dev/null
fi
cp secrets/tls_cert.pem main/tls_cert.pem
cp secrets/tls_key.pem main/tls_key.pem
chmod 600 main/tls_key.pem
printf '%s\n' 'Device-local credentials ready. Never share generated firmware or key files.'
openssl x509 -in secrets/tls_cert.pem -noout -fingerprint -sha256
