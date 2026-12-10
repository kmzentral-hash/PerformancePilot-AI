# SPDX-License-Identifier: MIT
"""Deterministic tests for the Windows process-memory reader."""

from pathlib import Path
import json
import subprocess
import unittest
from unittest.mock import patch

from performancepilot import process_memory as reader


class ProcessMemoryTests(unittest.TestCase):
    def test_sanitized_output_contains_only_name_and_sorted_working_set(self):
        rows = [
            {"name": "Kalkül", "working_set_bytes": 4096, "pid": 17},
            {"name": "Editor", "working_set_bytes": 8192, "path": "/test/editor"},
            {"name": "/some/path", "working_set_bytes": 4096},
            {"name": "Bad\\nName", "working_set_bytes": 4096},
            {"name": "False RAM", "working_set_bytes": True},
            {"name": "Zero RAM", "working_set_bytes": 0},
            {"name": "Oversized value", "working_set_bytes": 2**53},
        ]
        data = json.dumps(rows, ensure_ascii=False).encode("utf-8")
        self.assertEqual(reader.parse_process_memory(data), [
            {"name": "Editor", "working_set_bytes": 8192},
            {"name": "Kalkül", "working_set_bytes": 4096},
        ])

    def test_absence_is_not_fabricated_data(self):
        for raw in (b"", b"not-json", b"{}", b"\\xff", b" " * 16385, b"[" + b"{}," * 8 + b"{}]"):
            with self.subTest(length=len(raw)):
                self.assertIsNone(reader.parse_process_memory(raw))
        self.assertEqual(reader.parse_process_memory(b"[]"), [])

    def test_powershell_uses_fixed_binary_and_no_profile(self):
        exe = Path("WindowsPowerShell.exe")
        fake = subprocess.CompletedProcess([], 0, stdout=b"[]")
        with (
            patch.object(reader.os, "name", "nt"),
            patch.object(reader, "_system_powershell", return_value=exe),
            patch.object(reader.subprocess, "run", return_value=fake) as run,
        ):
            self.assertEqual(reader.collect_process_memory(), [])
        args, kwargs = run.call_args
        self.assertEqual(args[0][:5], [str(exe), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command"])
        self.assertIn("WorkingSet64", args[0][5])
        self.assertNotIn("-ExecutionPolicy", args[0])
        self.assertEqual(kwargs["timeout"], 3.0)
        self.assertEqual(kwargs["cwd"], exe.parent)
        self.assertNotIn("shell", kwargs)

    def test_powershell_failure_stays_unavailable(self):
        exe = Path("WindowsPowerShell.exe")
        error = subprocess.TimeoutExpired(cmd=[], timeout=3.0)
        with (
            patch.object(reader.os, "name", "nt"),
            patch.object(reader, "_system_powershell", return_value=exe),
            patch.object(reader.subprocess, "run", side_effect=error),
        ):
            self.assertIsNone(reader.collect_process_memory())
