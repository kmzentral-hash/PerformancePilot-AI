# SPDX-License-Identifier: MIT
"""Read only working-set process names and amounts; no arguments from the client."""

from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
import subprocess

_MAX_PROCESSES = 8
_MAX_OUTPUT = 16_384
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSModuleAutoLoadingPreference = 'None'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Import-Module -Name "$PSHOME\Modules\Microsoft.PowerShell.Management\Microsoft.PowerShell.Management.psd1"
Import-Module -Name "$PSHOME\Modules\Microsoft.PowerShell.Utility\Microsoft.PowerShell.Utility.psd1"
$rows = @(
    Microsoft.PowerShell.Management\Get-Process | ForEach-Object {
        try {
            $name = $_.ProcessName
            $size = $_.WorkingSet64
            if ($name -and $size -gt 0) {
                [pscustomobject]@{name = $name; working_set_bytes = $size}
            }
        } catch { }
    } | Microsoft.PowerShell.Utility\Sort-Object working_set_bytes -Descending |
        Microsoft.PowerShell.Utility\Select-Object -First 8
)
Microsoft.PowerShell.Utility\ConvertTo-Json -InputObject $rows -Compress
"""


def _system_powershell() -> Path | None:
    try:
        kernel = ct.WinDLL("Kernel32", use_last_error=True)
        query = kernel.GetSystemDirectoryW
        query.argtypes = [wt.LPWSTR, wt.UINT]
        query.restype = wt.UINT
        buffer = ct.create_unicode_buffer(32768)
        count = query(buffer, len(buffer))
        if not 0 < count < len(buffer):
            return None
        binary = Path(buffer.value) / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        return binary if binary.is_absolute() and binary.is_file() else None
    except (AttributeError, OSError):
        return None


def parse_process_memory(raw: bytes) -> list[dict] | None:
    if not raw or len(raw) > _MAX_OUTPUT:
        return None
    try:
        rows = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(rows, list) or len(rows) > _MAX_PROCESSES:
        return None
    processes = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name, amount = row.get("name"), row.get("working_set_bytes")
        if (not isinstance(name, str) or not name.strip() or len(name) > 160
                or not name.isprintable() or any(char in name for char in "\\/:")
                or type(amount) is not int or not 0 < amount <= 2**53 - 1):
            continue
        processes.append({"name": name.strip(), "working_set_bytes": amount})
    return sorted(processes, key=lambda row: row["working_set_bytes"], reverse=True)


def collect_process_memory() -> list[dict] | None:
    if os.name != "nt":
        return None
    executable = _system_powershell()
    if executable is None:
        return None
    try:
        result = subprocess.run(
            [str(executable), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
            cwd=executable.parent, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=3.0, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return parse_process_memory(result.stdout)
    except (OSError, subprocess.SubprocessError):
        return None
