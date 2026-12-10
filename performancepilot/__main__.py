# SPDX-License-Identifier: MIT
"""Read-only local UI foundation. No files outside bundled assets are served."""
from __future__ import annotations

import argparse
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import webbrowser

from . import APP, VERSION
from .diagnostics import collect_snapshot
from .startup_log import (
    StartupLog, installation_profile_verified, last_successful_port,
    record_installation_profile, remember_successful_port,
)
from .system_baseline import collect_baseline

_HOST = "127.0.0.1"
_DEFAULT_PORT = 18430
_PORT_ATTEMPTS = 8
_WEB = Path(__file__).resolve().with_name("web")
_ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def _identity() -> dict:
    return {"status": "ok", "app": APP, "version": VERSION}


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    allow_reuse_port = False
    daemon_threads = True

    def __init__(self, port: int, preferred_port: int):
        self.preferred_port = preferred_port
        self._request_slots = threading.BoundedSemaphore(16)
        self._diagnostic_lock = threading.Lock()
        self._last_measurement = None
        self._measured_at = float("-inf")
        super().__init__((_HOST, port), LocalHandler, bind_and_activate=False)
        try:
            if sys.platform == "win32":
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self.server_bind()
            self.server_activate()
        except BaseException:
            self.server_close()
            raise

    def measure(self):
        if not self._diagnostic_lock.acquire(blocking=False):
            return 429, {"detail": "Eine Messung läuft bereits. Bitte kurz warten."}
        try:
            if time.monotonic() - self._measured_at >= 1:
                self._last_measurement = collect_snapshot(_WEB.parent)
                self._measured_at = time.monotonic()
            return 200, self._last_measurement
        except (OSError, ValueError):
            return 503, {"detail": "Die Messung ist momentan nicht verfügbar."}
        finally:
            self._diagnostic_lock.release()

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(3)
        return client, address

    def process_request(self, request, client_address):
        if not self._request_slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._request_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._request_slots.release()


class LocalHandler(BaseHTTPRequestHandler):
    server_version = "PerformancePilot"
    sys_version = ""

    def log_message(self, _format, *args):
        return  # Do not log requested paths, queries, or local identifiers.

    def end_headers(self):
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Connection", "close")
        super().end_headers()

    def _send(self, code, body: bytes, mime: str, *, allow=None):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        if allow:
            self.send_header("Allow", allow)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except OSError:
                pass

    def _json(self, code, payload):
        self._send(code, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def _local(self):
        authority = f"{_HOST}:{self.server.server_port}"
        if self.headers.get_all("Host") != [authority]:
            self._json(400, {"detail": "PerformancePilot akzeptiert nur die angezeigte lokale Adresse."})
            return False
        origin = self.headers.get_all("Origin")
        if origin is not None and origin != ["http://" + authority]:
            self._json(403, {"detail": "Fremder Ursprung nicht erlaubt."})
            return False
        return True

    def do_GET(self):
        if not self._local():
            return
        if self.path == "/api/health":
            self._json(200, {**_identity(), "pid": os.getpid(),
                             "port": self.server.server_port, "preferred_port": self.server.preferred_port})
            return
        if self.path == "/api/diagnostics":
            if self.command != "GET":
                self._send(405, b"Method not allowed.", "text/plain; charset=utf-8", allow="GET")
                return
            if (self.headers.get_all("X-PerformancePilot-Measure") != ["1"]
                    or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin")):
                self._json(403, {"detail": "Messung nur aus dem lokalen Dashboard."})
                return
            code, payload = self.server.measure()
            self._json(code, payload)
            return
        if self.path not in _ASSETS:
            self._json(404, {"detail": "Nicht gefunden."})
            return
        name, mime = _ASSETS[self.path]
        try:
            body = (_WEB / name).read_bytes()
        except OSError:
            self._json(503, {"detail": "Die lokale Oberflaeche fehlt. Bitte Projektdateien pruefen."})
            return
        self._send(200, body, mime)

    do_HEAD = do_GET

    def do_POST(self):
        if self._local():
            self._send(405, b"Method not allowed.", "text/plain; charset=utf-8", allow="GET, HEAD")

    do_OPTIONS = do_POST
    do_PUT = do_POST
    do_DELETE = do_POST
    do_PATCH = do_POST


def _matching_service(port: int, preferred_port: int, *, expected_pid: int | None = None) -> bool:
    # Fixed local endpoint and bounded response, with no redirects or proxy.
    for attempt in range(4):
        conn = http.client.HTTPConnection(_HOST, port, timeout=0.25)
        try:
            conn.request("GET", "/api/health")
            response = conn.getresponse()
            body = response.read(2049) if response.status == 200 else b""
            if response.status == 200 and 0 < len(body) <= 2048:
                data = json.loads(body)
                return (isinstance(data, dict) and all(data.get(k) == v for k, v in _identity().items())
                        and type(data.get("pid")) is int and data["pid"] > 0 and (expected_pid is None or data["pid"] == expected_pid)
                        and data.get("preferred_port") == preferred_port and data.get("port") == port)
            return False
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            pass
        finally:
            conn.close()
        if attempt < 3:
            time.sleep(0.10)
    return False


def _open(url, enabled):
    if enabled:
        try:
            if not webbrowser.open(url):
                print("Browser bitte mit der angezeigten Adresse oeffnen.", file=sys.stderr)
        except (OSError, webbrowser.Error):
            print("Browser bitte mit der angezeigten Adresse oeffnen.", file=sys.stderr)


def _candidate_ports(preferred: int):
    for offset in range(_PORT_ATTEMPTS):
        # Wrap only at the end of the user port range; never probe privileged ports.
        yield 1024 + (preferred - 1024 + offset) % (65536 - 1024)


def _port(raw):
    try:
        port = int(raw)
    except ValueError:
        port = -1
    if not 1024 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port muss zwischen 1024 und 65535 liegen.")
    return port


def main(argv=None):
    parser = argparse.ArgumentParser(description="PerformancePilot AI: lokale Windows-Diagnose")
    parser.add_argument("--port", type=_port, default=_DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="Browser nicht automatisch oeffnen")
    parser.add_argument("--check-only", action="store_true", help="Dateien pruefen; keinen Server starten")
    args = parser.parse_args(argv)
    assets_missing = any(not (_WEB / name).is_file() for name, _ in _ASSETS.values())
    if args.check_only:
        if assets_missing:
            print("PerformancePilot: Oberflaechen-Dateien fehlen im Projektordner.", file=sys.stderr)
            return 1
        print(json.dumps({**_identity(), "mode": "check-only"}))
        return 0

    log = StartupLog()
    log.event("preflight", preferred_port=args.port, check_only=False)
    if assets_missing:
        log.event("assets_missing")
        print("PerformancePilot: Oberflaechen-Dateien fehlen im Projektordner.", file=sys.stderr)
        return 1
    baseline = None
    if not installation_profile_verified(VERSION):
        baseline = collect_baseline(_WEB.parent)
        # Store only resource totals and presence flags in the app profile, no full paths or model list.
        log.event("first_start_scan", os=baseline["os"], arch=baseline["arch"],
                  logical_cpu=baseline["logical_cpu"],
                  cpu_sample_available=baseline["cpu_percent_sample"] is not None,
                  tools=baseline["tools_on_local_path"])
    else:
        log.event("existing_installation_checked")

    remembered = last_successful_port(args.port)
    if remembered is not None and remembered[0] in _candidate_ports(args.port):
        port, pid = remembered
        if _matching_service(port, args.port, expected_pid=pid):
            url = f"http://{_HOST}:{port}/"
            log.event("verified_last_instance_reused", port=port)
            print(f"PerformancePilot AI laeuft bereits: {url}", flush=True)
            _open(url, not args.no_browser)
            return 0
    for port in _candidate_ports(args.port):
        url = f"http://{_HOST}:{port}/"
        try:
            # The successful bind is retained; there is no probe/release race.
            server = LocalServer(port, args.port)
            break
        except OSError:
            log.event("port_busy_or_unavailable", port=port)
            if _matching_service(port, args.port):
                log.event("instance_reused", port=port)
                print(f"PerformancePilot AI laeuft bereits: {url}", flush=True)
                _open(url, not args.no_browser)
                return 0
    else:
        log.event("no_free_port")
        print(f"Kein freier lokaler Port ab {args.port} gefunden ({_PORT_ATTEMPTS} Versuche). "
              "Andere Dienste wurden nicht veraendert.", file=sys.stderr)
        return 3
    if port != args.port:
        log.event("fallback_bound", port=port)
        print(f"Standardport {args.port} nicht verfuegbar; weiche auf {port} aus.", flush=True)
    with server:
        running = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1},
                                   name="performancepilot-http", daemon=True)
        running.start()
        try:
            if not _matching_service(port, args.port, expected_pid=os.getpid()):
                log.event("healthcheck_failed", port=port)
                print("Der lokale Starttest ist fehlgeschlagen. Kein Browser wurde geoeffnet.", file=sys.stderr)
                return 4
            log.event("healthcheck_ok", port=port)
            remember_successful_port(args.port, port, os.getpid())
            if baseline is not None:
                record_installation_profile(VERSION, baseline)
            print(f"PerformancePilot AI: {url}", flush=True)
            _open(url, not args.no_browser)
            while running.is_alive():
                running.join(timeout=0.25)
        except KeyboardInterrupt:
            pass
        finally:
            if running.is_alive():
                server.shutdown()
                running.join(timeout=2)
            log.event("server_stopped", port=port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
