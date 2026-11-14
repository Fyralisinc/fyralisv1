"""Local-only HTTPS split between authenticated onboarding and signed webhook ingress."""

import http.client
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TLS = Path("/home/sarthak/.local/share/fyralis-qualification/tls")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # type: ignore[no-untyped-def]
        pass

    def do_GET(self) -> None:
        self.proxy()

    def do_POST(self) -> None:
        self.proxy()

    def proxy(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > 8 * 1024 * 1024:
            self.send_error(413)
            return
        if self.path.partition("?")[0] == "/webhooks/github":
            connection = http.client.HTTPConnection("127.0.0.1", 18788, timeout=30)
        else:
            connection = http.client.HTTPSConnection(
                "127.0.0.1",
                18444,
                timeout=30,
                context=ssl.create_default_context(cafile=str(TLS / "tls.crt")),
            )
        try:
            connection.request(
                self.command,
                self.path,
                body=self.rfile.read(length),
                headers={k: v for k, v in self.headers.items() if k.lower() != "connection"},
            )
            response = connection.getresponse()
            body = response.read()
            self.send_response(response.status)
            for key, value in response.getheaders():
                if key.lower() not in {"transfer-encoding", "connection", "content-length"}:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (OSError, http.client.HTTPException):
            self.send_error(502, "Local qualification upstream unavailable")
        finally:
            connection.close()


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 18443), Handler)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(TLS / "tls.crt", TLS / "tls.key")
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    server.serve_forever()
