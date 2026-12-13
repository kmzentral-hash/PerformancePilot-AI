# SPDX-License-Identifier: MIT
"""Bounded local snapshots. No commands or paths are accepted from the client."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import re
import shutil
import subprocess

from .process_memory import collect_process_memory
from .system_baseline import _known_tools, _windows_counters

MIB = 1024**2
_GPU_FIELDS = "name,driver_version,utilization.gpu,memory.used,memory.total,temperature.gpu"


def _number(value: str, high: int) -> float | None:
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,3})?", value):
        return None
    number = float(value)
    return number if 0 <= number <= high else None


def parse_gpu_csv(raw: str) -> list[dict]:
    result = []
    for row in csv.reader(io.StringIO(raw)):
        if len(result) >= 16:
            break
        if len(row) != 6:
            continue
        name, driver, utilization, used, total, temperature = (item.strip() for item in row)
        if not name or len(name) > 160 or not name.isprintable():
            continue
        memory_used, memory_total = _number(used, 10**8), _number(total, 10**8)
        if memory_used is not None and memory_total is not None and memory_used > memory_total:
            memory_used = None
        result.append({
            "name": name,
            "driver": driver if re.fullmatch(r"[0-9.]{1,24}", driver) else None,
            "utilization_percent": _number(utilization, 100),
            "memory_used_mib": memory_used,
            "memory_total_mib": memory_total,
            "temperature_c": _number(temperature, 200),
        })
    return result


def _query_nvidia(executable: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            [str(executable), *args], stdin=subprocess.DEVNULL,
            capture_output=True, timeout=1.5, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.stdout.decode("utf-8", errors="replace") if len(result.stdout) <= 16_384 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _nvidia_status() -> tuple[list[dict] | None, str | None]:
    root = os.environ.get("SystemRoot")
    if os.name != "nt" or not root:
        return None, None
    executable = Path(root) / "System32" / "nvidia-smi.exe"
    if not executable.is_absolute() or not executable.is_file():
        return None, None
    devices = parse_gpu_csv(_query_nvidia(
        executable, "--query-gpu=" + _GPU_FIELDS, "--format=csv,noheader,nounits",
    ))
    if not devices:
        return None, None
    versions = _query_nvidia(executable, "--version")
    compat = re.search(
        r"^CUDA (?:UMD )?version\s*:\s*([0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,3})?)\s*$",
        versions, re.MULTILINE | re.IGNORECASE,
    )
    return devices, compat[1] if compat else None


def findings(data: dict) -> list[str]:
    advice = []
    cpu = data["cpu_percent"]
    free = data["ram_available_mib"]
    disk = data["disk_free_mib"]
    if cpu is not None and cpu >= 85:
        advice.append("Hohe CPU-Last in der Stichprobe. Während derselben Aufgabe erneut messen und im Task-Manager nach CPU sortieren.")
    if free is not None and free < 2048:
        advice.append("Weniger als 2 GiB RAM verfügbar. Nicht benötigte Programme manuell schließen und erneut messen.")
    if disk is not None and disk < 10240:
        advice.append("Weniger als 10 GiB auf dem Projektlaufwerk frei. Vor großen Installationen den Speicherbedarf prüfen.")
    for gpu in (data["nvidia"] or []):
        used, total = gpu["memory_used_mib"], gpu["memory_total_mib"]
        if used is not None and total and used / total >= 0.9:
            advice.append("NVIDIA-VRAM fast voll. Für lokale KI ein kleineres oder stärker quantisiertes Modell oder kürzeren Kontext testen. Danach dieselbe Aufgabe erneut messen.")
            break
    if not advice:
        gpu_vram_available = any(
            device["memory_used_mib"] is not None and device["memory_total_mib"]
            for device in (data["nvidia"] or [])
        )
        available = cpu is not None or free is not None or disk is not None or gpu_vram_available
        advice.append("Keine Warnschwelle in den erfassten Werten erreicht." if available else "Keine Messdaten verfügbar; kein Befund möglich.")
    return advice


def collect_snapshot(project: Path) -> dict:
    ram_total, ram_available, cpu = _windows_counters() if os.name == "nt" else (None, None, None)
    if ram_total is not None and ram_available is not None and not 0 <= ram_available <= ram_total:
        ram_available = None
    try:
        storage = shutil.disk_usage(project)
        free, total = storage.free // MIB, storage.total // MIB
    except OSError:
        free, total = None, None
    gpu, compatibility = _nvidia_status()
    processes = collect_process_memory()
    data = {
        "source": "live",
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "cpu_percent": cpu, "logical_cpu": os.cpu_count(),
        "ram_total_mib": ram_total, "ram_available_mib": ram_available,
        "disk_free_mib": free, "disk_total_mib": total,
        "nvidia": gpu, "cuda_driver_api_version": compatibility,
        "process_memory": processes,
        "nvcc_on_local_path": _known_tools()["nvcc"],
    }
    return {**data, "findings": findings(data)}
