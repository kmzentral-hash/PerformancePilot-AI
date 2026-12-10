# SPDX-License-Identifier: MIT
"""Small, best-effort JSONL log for app-owned startup diagnostics."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import tempfile


def _folder():
    value = os.environ.get("LOCALAPPDATA")
    if not value:
        return None
    root = Path(value)
    if not root.is_absolute() or str(root).startswith("\\\\"):
        return None
    return root / "STUDIO-M360" / "PerformancePilot-AI" / "logs"


def last_successful_port(preferred):
    folder = _folder()
    if folder is None:
        return None
    state = folder.parent / f"last-port-{preferred}.json"
    try:
        with state.open("rb") as file:
            raw = file.read(513)
        if len(raw) > 512:
            return None
        record = json.loads(raw)
        if not isinstance(record, dict) or set(record) != {"port", "pid"}:
            return None
        port, pid = record["port"], record["pid"]
        if type(port) is int and 1024 <= port <= 65535 and type(pid) is int and pid > 0:
            return port, pid
    except (OSError, ValueError, RecursionError):
        pass
    return None


def remember_successful_port(preferred, port, pid):
    folder = _folder()
    if folder is None:
        return
    state = folder.parent / f"last-port-{preferred}.json"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=state.parent, prefix=".last-port-", delete=False,
                                         mode="w", encoding="utf-8") as file:
            temporary = Path(file.name)
            json.dump({"port": port, "pid": pid}, file)
        temporary.replace(state)
    except OSError:
        pass
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def installation_profile_verified(version):
    folder = _folder()
    if folder is not None:
        try:
            with (folder.parent / "installation-profile.json").open("rb") as file:
                record = json.loads(file.read(1025))
            return isinstance(record, dict) and record.get("profile_schema") == 1 and record.get("version") == version
        except (OSError, ValueError, RecursionError):
            pass
    return False


def record_installation_profile(version, baseline):
    folder = _folder()
    if folder is None:
        return
    target = folder.parent / "installation-profile.json"
    temporary = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".installation-profile-", delete=False,
                                         mode="w", encoding="utf-8") as file:
            temporary = Path(file.name)
            json.dump({"profile_schema": 1, "version": version, "baseline": baseline}, file)
        temporary.replace(target)
    except OSError:
        pass
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


class StartupLog:
    def __init__(self):
        folder = _folder()
        self.path = None
        if folder is not None:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            candidate = folder / f"start-{timestamp}-{secrets.token_hex(4)}.jsonl"
            try:
                folder.mkdir(parents=True, exist_ok=True)
                with candidate.open("x", encoding="utf-8"):
                    pass
                self.path = candidate
            except OSError:
                pass

    def event(self, event, **fields):
        if self.path is None:
            return
        entry = {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **fields}
        try:
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(entry, ensure_ascii=True) + "\n")
        except OSError:
            self.path = None
