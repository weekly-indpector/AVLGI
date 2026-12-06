"""Local HTTP server routing API requests directly to AVLGI Lambda handlers."""

import importlib
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict
from urllib.parse import parse_qs, urlparse

from backend.config import settings
from backend.services.logger import log_event
from backend.services.storage_service import storage_service

# Load Lambda handlers dynamically (because 'lambda' is a Python keyword)
_auth_handler = importlib.import_module("backend.lambda.auth.handler").lambda_handler
_members_handler = importlib.import_module("backend.lambda.members.handler").lambda_handler
_wings_handler = importlib.import_module("backend.lambda.wings.handler").lambda_handler
_events_handler = importlib.import_module("backend.lambda.events.handler").lambda_handler
_notifications_handler = importlib.import_module(
    "backend.lambda.notifications.handler"
).lambda_handler


def dispatch_lambda_route(method: str, full_path: str, headers: Dict[str, str], body_str: str) -> Dict[str, Any]:
    parsed = urlparse(full_path)
    path = parsed.path
    raw_qs = parse_qs(parsed.query, keep_blank_values=True)
    query_params = {k: v[0] if v else "" for k, v in raw_qs.items()}

    if path == "/api/health":
        return {
            "statusCode": 200,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps(
                {
                    "status": "ok",
                    "app": "AVLGI",
                    "mode": settings.APP_MODE,
                    "tables": [
                        settings.DYNAMODB_USERS_TABLE,
                        settings.DYNAMODB_WINGS_TABLE,
                        settings.DYNAMODB_EVENTS_TABLE,
                    ],
                }
            ),
        }

    event: Dict[str, Any] = {
        "version": "2.0",
        "rawPath": path,
        "rawQueryString": parsed.query,
        "headers": headers,
        "queryStringParameters": query_params,
        "requestContext": {
            "http": {
                "method": method.upper(),
                "path": path,
            }
        },
        "body": body_str,
        "isBase64Encoded": False,
    }

    handler: Callable[[Dict[str, Any], Any], Dict[str, Any]] | None = None
    if path.startswith("/api/auth"):
        handler = _auth_handler
    elif path.startswith("/api/members"):
        handler = _members_handler
    elif path.startswith("/api/wings"):
        handler = _wings_handler
    elif path.startswith("/api/events"):
        handler = _events_handler
    elif path.startswith("/api/notifications") or path.startswith("/api/announcements"):
        handler = _notifications_handler

    if handler is None:
        return {
            "statusCode": 404,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps({"error": f"Unknown API endpoint: {path}"}),
        }

    return handler(event, None)


class AvlgiRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress noisy default stderr logging; structured logger handles logs
        pass

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type,Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,PATCH,DELETE,OPTIONS")

    def _handle_api(self, method: str) -> None:
        parsed = urlparse(self.path)

        # Serve local uploaded event posters: GET /uploads/<key>
        if method == "GET" and parsed.path.startswith("/uploads/"):
            rel_key = parsed.path[len("/uploads/") :]
            norm = Path(rel_key)
            if norm.is_absolute() or ".." in norm.parts:
                self.send_response(400)
                self.end_headers()
                return
            file_path = (settings.UPLOADS_DIR / norm).resolve()
            if not str(file_path).startswith(str(settings.UPLOADS_DIR.resolve())) or not file_path.is_file():
                self.send_response(404)
                self.end_headers()
                return
            mime_type, _ = mimetypes.guess_type(str(file_path))
            raw = file_path.read_bytes()
            self.send_response(200)
            self._send_cors_headers()
            self.send_header("Content-Type", mime_type or "application/octet-stream")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        # Handle local presigned PUT/POST upload simulation: /api/events/poster/upload-local?key=...
        if method in {"PUT", "POST"} and parsed.path == "/api/events/poster/upload-local":
            qs = parse_qs(parsed.query)
            key = (qs.get("key") or [""])[0]
            length = int(self.headers.get("Content-Length") or "0")
            raw_bytes = self.rfile.read(length) if length > 0 else b""
            try:
                public_url = storage_service.save_local_file(key, raw_bytes)
                resp_body = json.dumps({"key": key, "poster_url": public_url}).encode("utf-8")
                self.send_response(200)
                self._send_cors_headers()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp_body)))
                self.end_headers()
                self.wfile.write(resp_body)
            except Exception as exc:
                err_body = json.dumps({"error": str(exc)}).encode("utf-8")
                self.send_response(400)
                self._send_cors_headers()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(err_body)))
                self.end_headers()
                self.wfile.write(err_body)
            return

        content_length = int(self.headers.get("Content-Length") or "0")
        body_bytes = self.rfile.read(content_length) if content_length > 0 else b""
        body_str = body_bytes.decode("utf-8", errors="replace")
        headers_dict = {k: v for k, v in self.headers.items()}

        resp = dispatch_lambda_route(method, self.path, headers_dict, body_str)
        status_code = int(resp.get("statusCode", 200))
        resp_body = (resp.get("body") or "{}").encode("utf-8")

        self.send_response(status_code)
        for k, v in (resp.get("headers") or {}).items():
            self.send_header(k, str(v))
        if "Access-Control-Allow-Origin" not in (resp.get("headers") or {}):
            self._send_cors_headers()
        self.send_header("Content-Length", str(len(resp_body)))
        self.end_headers()
        self.wfile.write(resp_body)

    def do_OPTIONS(self) -> None:
        self.send_response(200)
        self._send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        self._handle_api("GET")

    def do_POST(self) -> None:
        self._handle_api("POST")

    def do_PUT(self) -> None:
        self._handle_api("PUT")

    def do_PATCH(self) -> None:
        self._handle_api("PATCH")

    def do_DELETE(self) -> None:
        self._handle_api("DELETE")


def run_server() -> None:
    server = ThreadingHTTPServer((settings.API_HOST, settings.API_PORT), AvlgiRequestHandler)
    log_event(
        "INFO",
        "local_server",
        "STARTUP",
        f"AVLGI API server listening on http://{settings.API_HOST}:{settings.API_PORT} (mode={settings.APP_MODE})",
    )
    print(f"AVLGI Backend running at http://{settings.API_HOST}:{settings.API_PORT} [{settings.APP_MODE} mode]")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down AVLGI server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
