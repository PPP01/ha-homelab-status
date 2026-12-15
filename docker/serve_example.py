"""Deliver the example file over HTTPS, always with the current time.

Only for the throwaway Home Assistant: the token is public.
Create the file /tmp/stop-the-clock to let the data grow old.
"""

import http.server
import json
import ssl
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

TOKEN = "example-token"
STOP = Path("/tmp/stop-the-clock")
PEM = Path("/tmp/tls.pem")

example = json.loads(Path(sys.argv[1]).read_text("utf-8"))


class Handler(http.server.BaseHTTPRequestHandler):
    """GET /status.json with the token, nothing else."""

    def do_GET(self) -> None:
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self.send_error(401)
        if self.path != "/status.json":
            return self.send_error(404)
        if not STOP.exists():
            example["time"] = datetime.now(UTC).isoformat(timespec="seconds")
        body = json.dumps(example).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


key = ec.generate_private_key(ec.SECP256R1())
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "example")])
now = datetime.now(UTC)
certificate = (
    x509.CertificateBuilder()
    .subject_name(name)
    .issuer_name(name)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - timedelta(days=1))
    .not_valid_after(now + timedelta(days=30))
    .sign(key, hashes.SHA256())
)
PEM.write_bytes(
    certificate.public_bytes(serialization.Encoding.PEM)
    + key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
)
print("address:     https://status:8443/status.json")
print("fingerprint:", certificate.fingerprint(hashes.SHA256()).hex())
print("token:      ", TOKEN)

context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(PEM)
server = http.server.ThreadingHTTPServer(("", 8443), Handler)
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
