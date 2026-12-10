# SPDX-License-Identifier: MIT
"""Bounded read-only Windows baseline for a new app version."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import platform
import shutil
import sys
import time


class _Memory(ct.Structure):
    _fields_ = [
        ("length", wt.DWORD), ("load", wt.DWORD),
        ("total", ct.c_uint64), ("available", ct.c_uint64),
        ("total_page", ct.c_uint64), ("available_page", ct.c_uint64),
        ("virtual_total", ct.c_uint64), ("virtual_available", ct.c_uint64),
        ("extended_available", ct.c_uint64),
    ]


def _memory_mib(kernel):
    query = kernel.GlobalMemoryStatusEx
    query.argtypes = [ct.POINTER(_Memory)]
    query.restype = wt.BOOL
    values = _Memory(length=ct.sizeof(_Memory))
    if not query(ct.byref(values)):
        return None, None
    return values.total // 1048576, values.available // 1048576


def _cpu_times(kernel):
    query = kernel.GetSystemTimes
    query.argtypes = [ct.POINTER(wt.FILETIME)] * 3
    query.restype = wt.BOOL
    times = (wt.FILETIME(), wt.FILETIME(), wt.FILETIME())
    if not query(*(ct.byref(item) for item in times)):
        return None
    return tuple((item.dwHighDateTime << 32) + item.dwLowDateTime for item in times)


def _windows_counters():
    try:
        kernel = ct.WinDLL("Kernel32", use_last_error=True)
        total, available = _memory_mib(kernel)
        first = _cpu_times(kernel)
        if first is None:
            return total, available, None
        time.sleep(0.25)
        last = _cpu_times(kernel)
        if last is None:
            return total, available, None
        idle, system, user = (end - start for start, end in zip(first, last, strict=True))
        elapsed = system + user
        if not 0 <= idle <= elapsed or elapsed <= 0:
            return total, available, None
        return total, available, round(100 * (elapsed - idle) / elapsed, 1)
    except (AttributeError, OSError):
        return None, None, None


def _known_tools():
    names = ("ollama", "nvidia-smi", "nvcc")
    if os.name != "nt":
        return {name: False for name in names}
    # Search only a bounded set of absolute local fixed-drive PATH directories.
    try:
        kernel = ct.WinDLL("Kernel32", use_last_error=True)
        drive_type = kernel.GetDriveTypeW
        drive_type.argtypes = [wt.LPCWSTR]
        drive_type.restype = wt.UINT
    except (AttributeError, OSError):
        return {name: None for name in names}
    found = {name: False for name in names}
    for entry in os.get_exec_path()[:96]:
        folder = Path(entry.strip('"'))
        if not folder.is_absolute() or not folder.anchor or drive_type(folder.anchor) != 3:
            continue
        for name in names:
            if not found[name]:
                try:
                    found[name] = (folder / f"{name}.exe").is_file()
                except OSError:
                    pass
    return found


def collect_baseline(project: Path) -> dict:
    try:
        free_mib = shutil.disk_usage(project).free // 1048576
    except OSError:
        free_mib = None
    memory, free_memory, cpu = _windows_counters() if os.name == "nt" else (None, None, None)
    return {
        "os": platform.system(),
        "arch": platform.machine(),
        "python": list(sys.version_info[:3]),
        "logical_cpu": os.cpu_count(),
        "cpu_percent_sample": cpu,
        "total_ram_mib": memory,
        "available_ram_mib": free_memory,
        "free_on_app_drive_mib": free_mib,
        "tools_on_local_path": _known_tools(),
    }
