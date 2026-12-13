# SPDX-License-Identifier: MIT
"""Deterministic unit and loopback tests for the PerformancePilot diagnostics."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
from threading import Event, Thread
import unittest
from unittest.mock import patch

from performancepilot import __main__ as launcher
from performancepilot.diagnostics import findings, parse_gpu_csv


_HEADER = "X-PerformancePilot-Measure"
_SAMPLE = {
    "source": "live",
    "measured_at": "2026-01-15T10:00:00+00:00",
    "cpu_percent": 23.5,
    "logical_cpu": 12,
    "ram_total_mib": 16384,
    "ram_available_mib": 6144,
    "disk_free_mib": 61440,
    "disk_total_mib": 243000,
    "nvidia": [],
    "cuda_driver_api_version": None,
    "nvcc_on_local_path": False,
    "process_memory": [{"name": "Testprogramm", "working_set_bytes": 1048576}],
    "findings": ["Synthetische Messung"],
}


class GpuParsingTests(unittest.TestCase):
    def test_numeric_zero_is_not_missing(self):
        adapters = parse_gpu_csv(
            'NVIDIA Fixture, 600.10, 0, 0, 8192, 42.37\n'
            'Fixture B, N/A, N/A, [N/A], 8192, [Not Supported]\n'
        )
        self.assertEqual(len(adapters), 2)
        first, second = adapters
        self.assertEqual(first["driver"], "600.10")
        self.assertEqual(first["name"], "NVIDIA Fixture")
        self.assertEqual(first["utilization_percent"], 0)
        self.assertEqual(first["memory_used_mib"], 0)
        self.assertEqual(first["memory_total_mib"], 8192)
        self.assertAlmostEqual(first["temperature_c"], 42.37)
        for key in ("driver", "utilization_percent", "memory_used_mib", "temperature_c"):
            self.assertIsNone(second[key], key)

    def test_invalid_rows_and_impossible_measurements_are_not_reported(self):
        adapters = parse_gpu_csv(
            "malformed,row\nAdapter, 600.10, 101, 10000, 8192, 300\n"
        )
        self.assertEqual(len(adapters), 1)
        for key in ("utilization_percent", "memory_used_mib", "temperature_c"):
            self.assertIsNone(adapters[0][key], key)


class FindingsTests(unittest.TestCase):
    def test_cpu_ram_and_vram_warnings_communicate_the_reason(self):
        snapshot = {
            **_SAMPLE, "cpu_percent": 85,
            "ram_available_mib": 2047, "disk_free_mib": 10240,
            "nvidia": [{"memory_used_mib": 7680, "memory_total_mib": 8192}],
        }
        advice = "\n".join(findings(snapshot)).upper()
        for term in ("CPU", "RAM", "VRAM"):
            self.assertIn(term, advice)
        self.assertNotIn("PROJEKTLAUFWERK", advice)

    def test_missing_values_do_not_create_resource_warnings(self):
        snapshot = {
            **_SAMPLE, "cpu_percent": None,
            "ram_available_mib": None, "disk_free_mib": None,
            "nvidia": [],
        }
        advice = "\n".join(findings(snapshot)).upper()
        self.assertNotIn("CPU", advice)
        self.assertNotIn("RAM", advice)
        self.assertNotIn("LAUFWERK", advice)

    def test_low_disk_warning_does_not_imply_disk_activity(self):
        advice = "\n".join(findings({**_SAMPLE, "disk_free_mib": 10239})).lower()
        self.assertIn("projektlaufwerk", advice)
        self.assertNotIn("aktivität", advice)


class DiagnosticsHttpTests(unittest.TestCase):
    def setUp(self):
        server = self.enterContext(launcher.LocalServer(0, 18430))
        runner = Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.02},
            daemon=True,
        )
        runner.start()
        self.addCleanup(runner.join, 2)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def request(self, method="GET", headers=()):
        with closing(HTTPConnection("127.0.0.1", self.port, timeout=5)) as conn:
            conn.putrequest(method, "/api/diagnostics")
            for name, value in headers:
                conn.putheader(name, value)
            conn.endheaders()
            response = conn.getresponse()
            return response.status, response.headers, response.read()

    def test_only_exact_measure_header_is_authorized(self):
        with patch.object(launcher, "collect_snapshot", return_value=_SAMPLE) as measure:
            for headers in ((), ((_HEADER, "0"),), ((_HEADER, "1"), (_HEADER, "1"))):
                with self.subTest(headers=headers):
                    self.assertEqual(self.request(headers=headers)[0], 403)
            self.assertEqual(
                self.request(headers=((_HEADER, "1"), ("Origin", "https://example.test")))[0],
                403,
            )
            measure.assert_not_called()

    def test_head_never_samples_even_with_measure_header(self):
        with patch.object(launcher, "collect_snapshot", return_value=_SAMPLE) as measure:
            status, headers, body = self.request("HEAD", ((_HEADER, "1"),))
            self.assertEqual(status, 405)
            self.assertEqual(headers["Allow"], "GET")
            self.assertEqual(body, b"")
            measure.assert_not_called()

    def test_valid_get_is_local_json_and_no_store(self):
        own_origin = f"http://127.0.0.1:{self.port}"
        with patch.object(launcher, "collect_snapshot", return_value=_SAMPLE) as measure:
            status, headers, body = self.request(headers=((_HEADER, "1"), ("Origin", own_origin)))
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertEqual(json.loads(body), _SAMPLE)
        measure.assert_called_once()

    def test_parallel_requests_do_not_start_multiple_samplers(self):
        entered, release = Event(), Event()

        def sample(*_args):
            entered.set()
            if not release.wait(5):
                raise AssertionError("Test did not release its sampler.")
            return _SAMPLE

        valid = ((_HEADER, "1"),)
        with patch.object(launcher, "collect_snapshot", side_effect=sample) as measure:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(self.request, headers=valid)
                try:
                    self.assertTrue(entered.wait(2), "First sampler did not start.")
                    self.assertEqual(self.request(headers=valid)[0], 429)
                    measure.assert_called_once()
                finally:
                    release.set()
                self.assertEqual(future.result(timeout=3)[0], 200)


if __name__ == "__main__":
    unittest.main()
