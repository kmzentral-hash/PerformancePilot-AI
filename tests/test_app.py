"""Loopback-only CLI and HTTP integration checks for PerformancePilot AI."""

from contextlib import ExitStack, contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import tempfile
import re
from queue import Empty, Queue
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

from performancepilot import __main__ as launcher


ROOT = Path(__file__).resolve().parents[1]
APP = "performancepilot-ai"
HOST = "127.0.0.1"
CLI_LIMIT = 12
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def cli(port, *options):
    return [
        sys.executable, "-B", "-m", "performancepilot",
        "--no-browser", "--port", str(port), *options,
    ]


def call_cli(port, *options):
    return subprocess.run(
        cli(port, *options), cwd=ROOT, timeout=CLI_LIMIT, capture_output=True,
        encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW,
    )


def available_port():
    # Keep the selection loopback-only; release it immediately before the child starts.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


def request(port, path, *, method="GET", headers=None, body=None):
    connection = http.client.HTTPConnection(HOST, port, timeout=1.5)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, {key.lower(): value for key, value in response.getheaders()}, response.read()
    finally:
        connection.close()


@contextmanager
def run_app(port):
    process = subprocess.Popen(
        cli(port), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            process.communicate(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=4)


def wait_for_health(port, process):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if process.poll() is not None:
            out, err = process.communicate(timeout=1)
            raise AssertionError(f"Child exited with {process.returncode}:\n{out}\n{err}")
        try:
            return request(port, "/api/health")
        except (OSError, http.client.HTTPException):
            time.sleep(0.08)
    raise AssertionError("PerformancePilot did not become ready on loopback within 8 seconds.")


class ForeignAppHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        message = b'{"status":"ok","app":"other-local-app","version":"0.0.0"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(message)))
        self.end_headers()
        self.wfile.write(message)

    def log_message(self, _format, *_args):
        pass


@contextmanager
def foreign_app():
    with ThreadingHTTPServer((HOST, 0), ForeignAppHandler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(timeout=3)


class AppIntegrationTests(unittest.TestCase):
    def setUp(self):
        isolated = self.enterContext(tempfile.TemporaryDirectory(prefix="performancepilot-tests-"))
        self.local_appdata = Path(isolated)
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": isolated}))
    def assert_no_store(self, headers):
        self.assertIn("no-store", headers.get("cache-control", "").lower())

    def assert_health(self, status, headers, body, pid):
        self.assertEqual(status, 200, body)
        self.assert_no_store(headers)
        self.assertIn("application/json", headers.get("content-type", ""))
        health = json.loads(body)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["app"], APP)
        self.assertIsInstance(health["version"], str)
        self.assertTrue(health["version"].strip())
        self.assertIs(type(health["pid"]), int)
        self.assertEqual(health["pid"], pid)
        return health

    def test_windows_cli_serves_dashboard_and_reuses_same_instance(self):
        port = available_port()
        with run_app(port) as process:
            self.assert_health(*wait_for_health(port, process), process.pid)
            for path, mime in (("/", "text/html"), ("/style.css", "text/css"), ("/app.js", "javascript")):
                with self.subTest(path=path):
                    status, headers, body = request(port, path)
                    self.assertEqual(status, 200, body)
                    self.assertIn(mime, headers.get("content-type", ""))
                    self.assertTrue(body.strip())
                    self.assert_no_store(headers)
                    self.assertEqual(headers.get("x-content-type-options"), "nosniff")
                    if path == "/":
                        self.assertIn(b"PerformancePilot", body)
                        self.assertIn("frame-ancestors 'none'", headers.get("content-security-policy", ""))

            # An explicitly same-origin request is accepted; the negative cases below
            # never contact the domain used in an HTTP header.
            self.assert_health(
                *request(port, "/api/health", headers={"Origin": f"http://{HOST}:{port}"}), process.pid,
            )
            rejected = (
                ("/api/health", {"headers": {"Host": f"example.invalid:{port}"}}, 400),
                ("/api/health", {"headers": {"Origin": "https://example.invalid"}}, 403),
                ("/not-present", {}, 404),
                ("/api/health", {"method": "POST", "body": b"{}"}, 405),
            )
            for path, options, expected in rejected:
                with self.subTest(path=path, expected=expected):
                    status, headers, body = request(port, path, **options)
                    self.assertEqual(status, expected, body)
                    self.assert_no_store(headers)

            profile_file = next(self.local_appdata.rglob("installation-profile.json"))
            first_profile = json.loads(profile_file.read_text(encoding="utf-8"))
            self.assertEqual(first_profile["profile_schema"], 1)
            baseline = first_profile["baseline"]
            self.assertGreater(baseline["logical_cpu"], 0)
            self.assertGreater(baseline["free_on_app_drive_mib"], 0)
            self.assertEqual(set(baseline["tools_on_local_path"]), {"ollama", "nvidia-smi", "nvcc"})
            if os.name == "nt":
                self.assertGreater(baseline["total_ram_mib"], 0)
                self.assertLessEqual(baseline["available_ram_mib"], baseline["total_ram_mib"])
                self.assertTrue(0 <= baseline["cpu_percent_sample"] <= 100)
            duplicate = call_cli(port)
            profiles = json.loads(profile_file.read_text(encoding="utf-8"))
            self.assertEqual(profiles, first_profile)
            entries = [json.loads(line)["event"] for file in self.local_appdata.rglob("start-*.jsonl")
                       for line in file.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(entries.count("first_start_scan"), 1)
            self.assertIn("existing_installation_checked", entries)
            self.assertEqual(duplicate.returncode, 0, (duplicate.stdout, duplicate.stderr))
            self.assertIsNone(process.poll())
            self.assert_health(*request(port, "/api/health"), process.pid)

    def test_reuses_verified_fallback_after_preferred_port_becomes_free(self):
        with ExitStack() as cleanup:
            with foreign_app() as preferred:
                process = cleanup.enter_context(run_app(preferred))
                result = Queue()

                def read_port():
                    for line in process.stdout:
                        match = re.search(r"PerformancePilot AI: http://127\.0\.0\.1:(\d+)/", line)
                        if match:
                            result.put(int(match[1]))
                            return
                    result.put(None)

                reader = threading.Thread(target=read_port, daemon=True)
                reader.start()
                actual = result.get(timeout=8)
                reader.join(timeout=3)
                self.assertIsNotNone(actual)
                self.assertNotEqual(actual, preferred)
                self.assert_health(*request(actual, "/api/health"), process.pid)
                # The verified state overrides a remembered but unrelated address only
                # while the correct current app and PID still answer on it.
                state_file = next(self.local_appdata.rglob("last-port-*.json"))
                self.assertEqual(json.loads(state_file.read_text(encoding="utf-8")),
                                 {"port": actual, "pid": process.pid})
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as freed:
                freed.bind((HOST, preferred))
            duplicate = call_cli(preferred)
            self.assertEqual(duplicate.returncode, 0, (duplicate.stdout, duplicate.stderr))
            self.assertIn(f"http://{HOST}:{actual}/", duplicate.stdout)
            self.assert_health(*request(actual, "/api/health"), process.pid)
            logs = [entry for file in self.local_appdata.rglob("start-*.jsonl")
                    for entry in file.read_text(encoding="utf-8").splitlines()]
            self.assertIn("verified_last_instance_reused", {json.loads(entry)["event"] for entry in logs})

    def test_failed_healthcheck_does_not_open_browser(self):
        port = available_port()
        with patch.object(launcher, "_matching_service", return_value=False), patch.object(launcher, "_open") as opener:
            self.assertEqual(launcher.main(["--port", str(port)]), 4)
            opener.assert_not_called()
        records = [json.loads(line)["event"] for file in self.local_appdata.rglob("start-*.jsonl")
                   for line in file.read_text(encoding="utf-8").splitlines()]
        self.assertIn("healthcheck_failed", records)
        self.assertNotIn("healthcheck_ok", records)

    def test_check_only_on_occupied_port_returns_json_without_start(self):
        with foreign_app() as port:
            diagnostic = call_cli(port, "--check-only")
            self.assertEqual(diagnostic.returncode, 0, (diagnostic.stdout, diagnostic.stderr))
            check = json.loads(diagnostic.stdout)
            self.assertEqual(check["status"], "ok")
            self.assertEqual(check["app"], APP)
            self.assertEqual(check["mode"], "check-only")
            self.assertIsInstance(check["version"], str)
            self.assertTrue(check["version"].strip())
            self.assertNotIn("pid", check)
            self.assertEqual(list(self.local_appdata.iterdir()), [])
            status, _, body = request(port, "/api/health")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["app"], "other-local-app")

    @unittest.skipUnless(os.name == "nt", "Windows batch launcher")
    def test_batch_launcher_accepts_options_from_another_working_directory(self):
        cmd = Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe"
        with tempfile.TemporaryDirectory(prefix="PP foreign cwd ! ") as cwd:
            staged = Path(cwd) / "Portable PP !"
            staged.mkdir()
            shutil.copy2(ROOT / "start.bat", staged / "start.bat")
            shutil.copytree(
                ROOT / "performancepilot", staged / "performancepilot",
                ignore=shutil.ignore_patterns("__pycache__"),
            )
            env = {**os.environ, "PP_TEST_LAUNCHER": str(staged / "start.bat"), "ERRORLEVEL": "91"}
            for option, expected in (("--check-only", 0), ("--help", 0), ("--unknown", 2)):
                with self.subTest(option=option):
                    command = f'"{cmd}" /d /v:off /s /c ""%PP_TEST_LAUNCHER%" {option}"'
                    result = subprocess.run(
                        command, cwd=cwd, env=env, timeout=CLI_LIMIT, capture_output=True,
                        text=True, errors="replace", creationflags=CREATE_NO_WINDOW,
                    )
                    self.assertEqual(result.returncode, expected, (result.stdout, result.stderr))
                    if option == "--check-only":
                        self.assertEqual(json.loads(result.stdout)["app"], APP)
            self.assertEqual(list(self.local_appdata.iterdir()), [])

    def test_occupied_port_uses_and_reuses_fallback_without_touching_other_app(self):
        with foreign_app() as port, run_app(port) as process:
            events = Queue()

            def read_launch_url():
                for line in process.stdout:
                    match = re.search(r"PerformancePilot AI: http://127\.0\.0\.1:(\d+)/", line)
                    if match:
                        events.put(int(match[1]))
                        return
                events.put(None)

            reader = threading.Thread(target=read_launch_url, daemon=True)
            reader.start()
            try:
                try:
                    actual = events.get(timeout=8)
                except Empty:
                    self.fail("Kein aktiver Port gemeldet.")
                self.assertIsNotNone(actual)
                self.assertNotEqual(actual, port)
                health = self.assert_health(*wait_for_health(actual, process), process.pid)
                self.assertEqual((health["preferred_port"], health["port"]), (port, actual))
                log_files = list(self.local_appdata.rglob("start-*.jsonl"))
                self.assertEqual(len(log_files), 1)
                entries = [json.loads(line) for line in log_files[0].read_text(encoding="utf-8").splitlines()]
                self.assertIn({"event": "fallback_bound", "port": actual},
                              [{k: v for k, v in entry.items() if k != "timestamp"} for entry in entries])
                self.assertIn("healthcheck_ok", {entry["event"] for entry in entries})
                result = call_cli(port)
                self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
                self.assertIn(f"http://{HOST}:{actual}/", result.stdout)
                self.assert_health(*request(actual, "/api/health"), process.pid)
                status, _, body = request(port, "/api/health")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["app"], "other-local-app")
            finally:
                if process.poll() is None and events.empty() and reader.is_alive():
                    process.terminate()
                reader.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
