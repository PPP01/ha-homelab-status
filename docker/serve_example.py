"""Deliver the example file over HTTPS, always with the current time.

Only for the throwaway Home Assistant: the token is public.
Create the file /tmp/stop-the-clock to let the data grow old.
"""

import http.server
import json
import ssl
import sys
from datetime import UTC, datetime
from pathlib import Path

from certificate import make_certificate

TOKEN = "example-token"
STOP = Path("/tmp/stop-the-clock")

example = json.loads(Path(sys.argv[1]).read_text("utf-8"))


class Handler(http.server.BaseHTTPRequestHandler):
    """GET /status.json and PUT /acknowledge/<name>, only with the token."""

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

    def do_PUT(self) -> None:
        order = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self.send_error(401)
        if not self.path.startswith("/acknowledge/"):
            return self.send_error(404)
        print(self.path, order)
        done = order["action"] == "acknowledge"
        for issue in example["servers"][order["server"]]["issues"]:
            if issue["id"] in order["issues"]:
                now = datetime.now(UTC).isoformat(timespec="seconds")
                issue |= {
                    "acknowledged": done,
                    "acknowledged_at": now if done else None,
                }
        self.send_response(201)
        self.send_header("Content-Length", "0")
        self.end_headers()


crt, key, fingerprint = make_certificate(Path("/tmp"))
print("address:     https://status:8443/status.json")
print("fingerprint:", fingerprint)
print("token:      ", TOKEN)

context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(crt, key)
server = http.server.ThreadingHTTPServer(("", 8443), Handler)
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
