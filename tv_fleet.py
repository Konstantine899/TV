#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tv_fleet.py — контроллер парка из 9 Android TV (ADB + VLC).

Два независимых контура (см. план rev 4, раздел 3):

  * УПРАВЛЕНИЕ — этот файл (команды status / once / loop). Работает headless,
    в session 0 (служба NSSM), НЕ запускает scrcpy.
  * ВИТРИНА — viewer.cmd, отдельный процесс в сессии пользователя.

Правила, зафиксированные планом и соблюдённые здесь:
  - любой adb-вызов адресуется через `-s <transport_serial>` (5.3);
  - transport_serial = IP:5555, device_id = tv-01…tv-09 (2.1);
  - секрет НЕ хранится и НЕ логируется; по умолчанию URI без креденшелов
    (2.3a / 7.2 / R17);
  - now_playing = "<device_id>:<путь из плейлиста>" (2.1);
  - состояние unknown, если media_session недоступна (7.4);
  - рестарты ограничены: не более 3 за 5 интервалов, затем flapping (R13);
  - массовый re-auth (>=2 unauthorized) — только тревога и ручное подтверждение
    (5.2 / R2 / N14);
  - state.json пишется атомарно (временный файл + os.replace) под блокировкой (5.4).

Значения, которые можно получить только с ТВ (MAC, IP, firmware, activity VLC,
вариант путей M3U, результаты пилота), здесь НЕ предзаполнены выдумкой: они
читаются из fleet.yaml / inventory.csv / state.json и помечаются как
unconfigured до ввода человеком.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))


def app_path(value: Any) -> str:
    """Resolve a configured path: absolute as-is, relative under ROOT."""
    p = Path(str(value or ""))
    return str(p if p.is_absolute() else ROOT / p)


try:
    import msvcrt  # Windows: межпроцессная блокировка state.json
except ImportError:  # pragma: no cover
    msvcrt = None

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.stderr.write("ERROR: PyYAML is required. Install: pip install -r requirements.txt\n")
    raise

try:
    import psutil
except ImportError:  # pragma: no cover
    sys.stderr.write("ERROR: psutil is required. Install: pip install -r requirements.txt\n")
    raise


CONFIG_PATH = ROOT / "fleet.yaml"
STATE_PATH = ROOT / "state.json"
STATE_LOCK_PATH = ROOT / "state.json.lock"
INVENTORY_PATH = ROOT / "config" / "inventory.csv"
LOG_DIR = ROOT / "logs"

STATE_LOCK = threading.Lock()
LOG_LOCK = threading.Lock()
# Счётчик завершённых циклов в этом процессе: heartbeat не должен срабатывать
# на первом цикле после старта сервиса (в state.json может быть старая метка).
CYCLE_COUNT = 0
HEARTBEAT_ALERT = "HEARTBEAT_STALE"
INVENTORY_ALERT = "INVENTORY_DRIFT"

PLACEHOLDER_TOKENS = ("PENDING", "TODO", "FIXME", "CHANGE_ME", "UNKNOWN")
MISSING_RE = re.compile(r"^[\s<>{}.\-_]*$")
POSITION_RE = re.compile(r"position[=:]\s*(\d+)")
# Практика 2026 (wiki/01-vlc-best-practices-2026.md, п. 9): position у SMB-потока
# может застыть при живой картинке. Дополнительные признаки жизни — state=3
# (PlaybackState.STATE_PLAYING) и смена description (clip-1 -> clip-2).
PLAYBACK_STATE_RE = re.compile(r"state[=:]\s*(\d+)")
MEDIA_DESCRIPTION_RE = re.compile(r"description=([^,\n}]+)")
CREDENTIALS_RE = re.compile(r"(smb://)[^/@\s]+:[^/@\s]+@")

def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        v = value.strip()
        if not v or MISSING_RE.match(v):
            return True
        return v.upper() in PLACEHOLDER_TOKENS
    return False


def mask_uri(uri: str) -> str:
    """Прячем креденшелы в любом диагностическом выводе (R7/R17)."""
    return CREDENTIALS_RE.sub(r"\1***:***@", uri)


@contextmanager
def state_file_lock(path: Optional[Path] = None, timeout: float = 180.0):
    """
    Межпроцессная блокировка единственного writer'а state.json.

    threading.Lock защищает только потоки одного процесса; `once`, `loop` и
    ручные команды могут запускаться параллельно. Блокируем 1 байт в отдельном
    файле на время «прочитал -> изменил -> записал». Читатели (status,
    viewer-spec) блокировку НЕ берут: os.replace даёт им консистентный снимок.

    Таймаут 180 с: при 9 ТВ, из которых несколько недоступны, один цикл
    reconcile может занимать больше минуты из-за ожидания ADB, поэтому
    параллельный `once`/`reset-device` не должен падать по таймауту.
    """
    if msvcrt is None:  # не-Windows: пока no-op (POSIX fcntl при необходимости)
        yield
        return
    path = path or STATE_LOCK_PATH
    deadline = time.time() + timeout
    with path.open("a+b") as fh:
        fh.seek(0, os.SEEK_END)
        if fh.tell() == 0:
            fh.write(b"0")
            fh.flush()
        fh.seek(0)
        while True:
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.time() >= deadline:
                    raise RuntimeError(f"state lock timeout: {path}")
                time.sleep(0.25)
        try:
            yield
        finally:
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass


def _norm_mac(value: Any) -> str:
    return re.sub(r"[^0-9a-f]", "", str(value or "").lower())


def _norm_text(value: Any) -> str:
    if is_missing(value):
        return ""
    return str(value).strip().lower()


def check_heartbeat(cfg: Dict[str, Any], state: Dict[str, Any],
                    logger: FleetLogger) -> None:
    """last_reconcile старше N интервалов -> алерт (health check контроллера)."""
    last = state.get("last_reconcile")
    if is_missing(last):
        return
    try:
        stamp = datetime.fromisoformat(str(last))
        if stamp.tzinfo is None:
            stamp = stamp.astimezone()
        age = (datetime.now().astimezone() - stamp).total_seconds()
    except (TypeError, ValueError):
        return
    interval = float(cfg.get("reconcile_interval_seconds") or 60)
    limit = interval * float(cfg.get("heartbeat_stale_intervals") or 3)
    if age > limit:
        raise_alert(state, logger, "controller", HEARTBEAT_ALERT,
                    f"last_reconcile старше {limit:.0f} c (возраст {age:.0f} c)")
    else:
        clear_alert(state, "controller", HEARTBEAT_ALERT)


def check_inventory(cfg: Dict[str, Any], state: Dict[str, Any],
                    logger: FleetLogger, path: Optional[Path] = None) -> None:
    """
    inventory.csv — производный отчёт, а не источник решений. Здесь только
    сверка SSOT (fleet.yaml) с отчётом: расхождения -> INVENTORY_DRIFT.
    """
    path = path or INVENTORY_PATH
    if not path.exists():
        return
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = {str(r.get("device_id") or "").strip(): r
                    for r in csv.DictReader(fh)}
    except (OSError, csv.Error) as exc:
        raise_alert(state, logger, "controller", INVENTORY_ALERT,
                    f"не прочитать inventory.csv: {exc}")
        return
    expected = {d["device_id"] for d in cfg.get("devices", [])}
    if set(rows) != expected:
        raise_alert(state, logger, "controller", INVENTORY_ALERT,
                    f"device_id в inventory.csv={sorted(rows)}, ожидается={sorted(expected)}")
        return
    for dev in cfg.get("devices", []):
        did = dev["device_id"]
        row = rows[did]
        checks = (
            ("transport_serial", dev.get("transport_serial"), row.get("transport_serial")),
            ("current_ip", dev.get("ip"), row.get("current_ip")),
            ("mac", dev.get("mac"), row.get("mac")),
            ("content_mode", content_mode(dev), row.get("content_mode")),
        )
        diffs: List[str] = []
        for field, cfg_val, inv_val in checks:
            if field == "mac":
                left, right = _norm_mac(cfg_val), _norm_mac(inv_val)
            else:
                left, right = _norm_text(cfg_val), _norm_text(inv_val)
            if left and right and left != right:
                diffs.append(f"{field}: fleet={cfg_val!r} inventory={inv_val!r}")
        if diffs:
            raise_alert(state, logger, did, INVENTORY_ALERT, "; ".join(diffs))
        else:
            clear_alert(state, did, INVENTORY_ALERT)


# ---------------------------------------------------------------------------
# Логирование с ручной ротацией (10 МБ x 5); alerts.log крутится последним.
# ---------------------------------------------------------------------------
class FleetLogger:
    def __init__(self, directory: Path, max_bytes: int = 10 * 1024 * 1024,
                 backups: int = 5) -> None:
        self.directory = directory
        self.max_bytes = max_bytes
        self.backups = backups
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path:
        return self.directory / name

    def write(self, name: str, level: str, message: str) -> None:
        line = f"{now_iso()} [{level}] {message}\n"
        with LOG_LOCK:
            with self._path(name).open("a", encoding="utf-8") as fh:
                fh.write(line)

    def info(self, message: str, name: str = "fleet.log") -> None:
        self.write(name, "INFO", message)

    def warn(self, message: str) -> None:
        # WARN дублируется в fleet.log и alerts.log (5.5).
        self.write("fleet.log", "WARN", message)
        self.write("alerts.log", "WARN", message)

    def error(self, message: str) -> None:
        self.write("fleet.log", "ERROR", message)

    def device(self, device_id: str, message: str) -> None:
        self.write(f"{device_id}.log", "INFO", message)

    def rotate_all(self, device_ids: Iterable[str]) -> None:
        """Ротация в заданном порядке; alerts.log — последним."""
        names: List[str] = ["fleet.log"]
        names += [f"{did}.log" for did in device_ids]
        names.append("alerts.log")
        for name in names:
            path = self._path(name)
            try:
                if path.exists() and path.stat().st_size >= self.max_bytes:
                    self._rotate(path)
            except OSError as exc:  # ротация не должна ронять цикл
                self.write("fleet.log", "ERROR", f"rotate {name}: {exc}")

    def _rotate(self, path: Path) -> None:
        for idx in range(self.backups - 1, 0, -1):
            src = path.with_suffix(path.suffix + f".{idx}")
            dst = path.with_suffix(path.suffix + f".{idx + 1}")
            if src.exists():
                if dst.exists():
                    dst.unlink()
                src.replace(dst)
        first = path.with_suffix(path.suffix + ".1")
        if first.exists():
            first.unlink()
        path.replace(first)


# ---------------------------------------------------------------------------
# Конфиг / состояние
# ---------------------------------------------------------------------------
def load_config(path: Path = CONFIG_PATH) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}
    if not isinstance(cfg, dict):
        raise ValueError("fleet.yaml: ожидается словарь верхнего уровня")
    if not isinstance(cfg.get("devices"), list):
        raise ValueError("fleet.yaml: отсутствует список devices")
    if len(cfg["devices"]) != 9:
        raise ValueError(
            f"fleet.yaml: ожидается 9 устройств, найдено {len(cfg['devices'])}"
        )
    ids = [d.get("device_id") for d in cfg["devices"]]
    expected = [f"tv-{i:02d}" for i in range(1, 10)]
    if ids != expected:
        raise ValueError(f"fleet.yaml: device_id должны быть {expected}, получено {ids}")
    if not cfg.get("reconcile_interval_seconds"):
        raise ValueError("fleet.yaml: не задан reconcile_interval_seconds")
    return cfg


def default_state() -> Dict[str, Any]:
    return {"schema": 1, "last_reconcile": None, "devices": {}, "alerts": []}


def default_device_state() -> Dict[str, Any]:
    return {
        "status": "unknown",
        "content_mode": "single",
        "transport_serial": None,
        "now_playing": None,
        "player_state": "unknown",
        "vlc_pid": None,
        "position": None,
        "position_stale": False,
        "media_description": None,
        "stalled_cycles": 0,
        "restart_times": [],
        "flapping": False,
        "last_applied_action": None,
        "manual_override": False,
        "last_window_active": None,
        "config_issues": [],
    }


def load_state(path: Path = STATE_PATH) -> Dict[str, Any]:
    if not path.exists():
        return default_state()
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return default_state()
    if not isinstance(data, dict):
        return default_state()
    data.setdefault("devices", {})
    data.setdefault("alerts", [])
    return data


def save_state(state: Dict[str, Any], path: Path = STATE_PATH,
               lock: threading.Lock = STATE_LOCK) -> None:
    """Атомарная запись под блокировкой (5.4)."""
    with lock:
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp), str(path))


def raise_alert(state: Dict[str, Any], logger: FleetLogger, device_id: str,
                code: str, message: str) -> None:
    alerts = state.setdefault("alerts", [])
    for alert in alerts:
        if alert.get("device_id") == device_id and alert.get("code") == code:
            alert["time"] = now_iso()
            alert["count"] = int(alert.get("count", 1)) + 1
            alert["message"] = message
            break
    else:
        alerts.append({
            "time": now_iso(),
            "device_id": device_id,
            "code": code,
            "level": "WARN",
            "message": message,
            "count": 1,
        })
    logger.warn(f"{device_id} {code}: {message}")


def clear_alert(state: Dict[str, Any], device_id: str, code: str) -> None:
    state["alerts"] = [
        a for a in state.get("alerts", [])
        if not (a.get("device_id") == device_id and a.get("code") == code)
    ]


# ---------------------------------------------------------------------------
# subprocess / adb helpers
# ---------------------------------------------------------------------------
def run_cmd(argv: List[str], timeout: int = 20) -> Tuple[int, str, str]:
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, shell=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as exc:
        return 127, "", str(exc)


def adb_bin(cfg: Dict[str, Any]) -> str:
    return app_path(cfg.get("paths", {}).get("adb") or "bin\\adb\\adb.exe")


def adb_dev(cfg: Dict[str, Any], serial: str, *args: str,
            timeout: int = 20) -> Tuple[int, str, str]:
    return run_cmd([adb_bin(cfg), "-s", serial, *args], timeout=timeout)


def get_state(cfg: Dict[str, Any], serial: str) -> str:
    rc, out, _ = adb_dev(cfg, serial, "get-state", timeout=15)
    if rc != 0:
        return "no device"
    return out.splitlines()[0].strip() if out else "no device"


def pidof_vlc(cfg: Dict[str, Any], serial: str,
              package: str) -> Optional[int]:
    rc, out, _ = adb_dev(cfg, serial, "shell", "pidof", package, timeout=15)
    if rc != 0 or not out:
        return None
    tokens = out.split()
    try:
        return int(tokens[0])
    except ValueError:
        return None


def media_session_info(cfg: Dict[str, Any], serial: str,
                       package: str) -> Optional[Dict[str, Any]]:
    """Возвращает position/package или None, если media_session недоступна."""
    rc, out, _ = adb_dev(cfg, serial, "shell", "dumpsys", "media_session",
                         timeout=20)
    if rc != 0 or not out:
        return None
    # dumpsys media_session печатает session блоками с 6 пробелами. Старый
    # re.split по "\n  " разбивал блок на отдельные строки, из-за чего
    # description и position терялись. Собираем строки от package=... до
    # первой строки с меньшим отступом.
    lines = out.splitlines()
    start = None
    for i, line in enumerate(lines):
        if f"package={package}" in line:
            start = i
            break
    if start is None:
        return None
    block_lines = []
    for line in lines[start:]:
        if line and not line.startswith("      "):
            if block_lines:
                break
            continue
        block_lines.append(line)
    block = "\n".join(block_lines)
    if not block:
        return None
    position = None
    m = POSITION_RE.search(block)
    if m:
        position = int(m.group(1))
    state_code = None
    m = PLAYBACK_STATE_RE.search(block)
    if m:
        state_code = int(m.group(1))
    description = None
    m = MEDIA_DESCRIPTION_RE.search(block)
    if m:
        description = m.group(1).strip()
    return {
        "package": package,
        "position": position,
        # Android PlaybackState.STATE_PLAYING == 3
        "playing": state_code == 3,
        "active": bool(re.search(r"\bactive=true\b", block)),
        "description": description,
        "raw_found": True,
    }


# ---------------------------------------------------------------------------
# 5.1 / 5.2 — discover_ip и ensure_adb
# ---------------------------------------------------------------------------
def discover_ip(cfg: Dict[str, Any], dev: Dict[str, Any],
                logger: FleetLogger) -> Optional[str]:
    """IP из YAML, иначе ARP по MAC с выбором подсети ТВ (5.1)."""
    ip = dev.get("ip")
    if not is_missing(ip):
        return str(ip).strip()
    mac = dev.get("mac")
    if is_missing(mac):
        return None
    net = str(cfg.get("network", {}).get("tv_subnet") or "192.168.1.")
    rc, out, _ = run_cmd(["arp", "-a"], timeout=15)
    if rc != 0:
        return None
    mac_norm = str(mac).lower().replace("-", ":")
    for line in out.splitlines():
        if mac_norm not in line.lower():
            continue
        m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
        if m and m.group(1).startswith(net):
            logger.device(dev["device_id"], f"discover_ip via ARP: {m.group(1)}")
            return m.group(1)
    return None


def ensure_adb(cfg: Dict[str, Any], dev: Dict[str, Any], serial: str,
               state: Dict[str, Any], dstate: Dict[str, Any],
               logger: FleetLogger) -> bool:
    """5.2: connect -> get-state, обработка offline/unauthorized/no device."""
    did = dev["device_id"]
    host = serial.rsplit(":", 1)[0]
    port = serial.rsplit(":", 1)[-1] or "5555"
    rc, out, _ = run_cmd([adb_bin(cfg), "connect", f"{host}:{port}"], timeout=20)
    if rc != 0:
        logger.device(did, f"adb connect rc={rc}: {out}")
    st = get_state(cfg, serial)

    if st == "device":
        dstate["status"] = "device"
        clear_alert(state, did, "ADB_OFFLINE")
        clear_alert(state, did, "ADB_UNAUTHORIZED")
        clear_alert(state, did, "NO_IP")
        clear_alert(state, did, "UNCONFIGURED")
        return True

    if st == "unauthorized":
        # R2/N14: только тревога, авто-обхода нет.
        dstate["status"] = "unauthorized"
        raise_alert(state, logger, did, "ADB_UNAUTHORIZED",
                    "get-state=unauthorized; подтвердите диалог на ТВ вручную")
        return False

    if st == "offline":
        rc, out, _ = adb_dev(cfg, serial, "reconnect", timeout=15)  # адресно!
        logger.device(did, f"adb reconnect: rc={rc} {out}")
        st = get_state(cfg, serial)
        if st == "device":
            dstate["status"] = "device"
            clear_alert(state, did, "ADB_OFFLINE")
            return True
        dstate["status"] = "offline"
        raise_alert(state, logger, did, "ADB_OFFLINE",
                    f"get-state={st} после адресного reconnect")
        return False

    # no device / прочее — повтор connect в следующем цикле.
    dstate["status"] = "no device"
    raise_alert(state, logger, did, "ADB_OFFLINE",
                f"get-state={st}; connect будет повторён в следующем цикле")
    return False


def check_mass_reauth(state: Dict[str, Any], logger: FleetLogger) -> bool:
    """5.2: >=2 unauthorized одновременно -> остановка тиражирования."""
    count = sum(
        1 for d in state.get("devices", {}).values()
        if d.get("status") == "unauthorized"
    )
    if count >= 2:
        raise_alert(state, logger, "fleet", "MASS_REAUTH",
                    f"{count} ТВ в unauthorized; тиражирование шага 9 остановлено, "
                    "подтверждение вручную по 5.2")
        return True
    clear_alert(state, "fleet", "MASS_REAUTH")
    return False


# ---------------------------------------------------------------------------
# 7.1 / 7.2 / 7.3 — VLC цикл
# ---------------------------------------------------------------------------
def ensure_player(cfg: Dict[str, Any], dev: Dict[str, Any], serial: str,
                  logger: FleetLogger) -> bool:
    did = dev["device_id"]
    package = str(cfg.get("vlc", {}).get("package") or "org.videolan.vlc")
    rc, out, _ = adb_dev(cfg, serial, "shell", "pm", "list", "packages",
                         timeout=20)
    if rc == 0 and package in out:
        return True
    apk = app_path(cfg.get("paths", {}).get("vlc_apk") or "tools\\VLC.apk")
    if is_missing(apk):
        logger.device(did, "VLC не установлен и paths.vlc_apk не задан")
        return False
    rc, out, _ = run_cmd([adb_bin(cfg), "-s", serial, "install", str(apk)],
                         timeout=120)
    logger.device(did, f"adb install VLC: rc={rc} {out}")
    return rc == 0


def content_root(cfg: Dict[str, Any]) -> Path:
    return ROOT / str(cfg.get("paths", {}).get("content_root") or "content")


def playlist_path(cfg: Dict[str, Any], dev: Dict[str, Any]) -> Optional[Path]:
    cp = dev.get("content", {}) if isinstance(dev.get("content"), dict) else {}
    rel = cp.get("path")
    if is_missing(rel):
        return None
    base = content_root(cfg).resolve()
    candidate = (base / str(rel) / "playlist.m3u").resolve()
    # Защита от выхода за content root.
    if base not in candidate.parents and candidate != base:
        return None
    return candidate


def first_playlist_entry(cfg: Dict[str, Any], dev: Dict[str, Any],
                         logger: FleetLogger) -> Optional[str]:
    path = playlist_path(cfg, dev)
    if path is None:
        return None
    if not path.exists():
        logger.device(dev["device_id"], f"плейлист отсутствует: {path}")
        return None
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
    except OSError as exc:
        logger.device(dev["device_id"], f"чтение плейлиста: {exc}")
    return None


def expected_media_name(entry: str) -> Optional[str]:
    """
    Ожидаемое имя медиа из media_session.description для проверки конца ролика.

    VLC публикует description без расширения (`tv-05-02`), а плейлист содержит
    путь (`media\\tv-05-02.mp4`). Возвращаем stem последнего сегмента.
    """
    if not entry:
        return None
    name = str(entry).replace("\\", "/").rsplit("/", 1)[-1]
    name = name.rsplit(".", 1)[0] if "." in name else name
    return name or None


def content_mode(dev: Dict[str, Any]) -> str:
    """
    Режим контента устройства (решение пользователя 2026-11-23):
      single   — передать VLC URI первого медиафайла; повтор «одного» задаётся
                 вручную в UI VLC на ТВ (интент-экстра повтора не поддерживает).
      playlist — передать VLC URI самого playlist.m3u; повтор «всего» задаётся
                 вручную в UI VLC на ТВ.
    По умолчанию single — обратная совместимость с конфигами без поля mode.
    """
    cp = dev.get("content") if isinstance(dev.get("content"), dict) else {}
    mode = str(cp.get("mode") or "single").strip().lower()
    return mode if mode in ("single", "playlist") else "single"


def build_smb_uri(cfg: Dict[str, Any], dev: Dict[str, Any],
                  entry: str, logger: FleetLogger) -> Optional[str]:
    """
    7.2: URI без креденшелов по умолчанию (закладка VLC / 2.3a).
    Режим 'uri' допустим только после 2.3a-bis с 0 совпадений и с
    TV_MEDIA_PASS в окружении; секрет никогда не логируется.
    """
    smb = cfg.get("smb", {})
    host = smb.get("host") or cfg.get("network", {}).get("pc_ip")
    share = smb.get("share") or "tv-fleet"
    share_root = smb.get("share_root") or ""
    if is_missing(host):
        return None
    cp = dev.get("content", {}) if isinstance(dev.get("content"), dict) else {}
    rel = cp.get("path")
    if is_missing(rel):
        return None

    parts = [str(host), str(share)]
    if not is_missing(share_root):
        parts.append(str(share_root).strip("/\\"))
    parts.append(str(rel).replace("\\", "/").strip("/"))

    mode = str(smb.get("credentials_mode") or "bookmark").lower()
    authority = parts[0]
    if mode == "uri":
        password = os.environ.get("TV_MEDIA_PASS")
        user = smb.get("username") or "tvmedia"
        if is_missing(password):
            logger.warn(f"{dev['device_id']} credentials_mode=uri, "
                        "но TV_MEDIA_PASS не задан; используем bookmark")
        else:
            from urllib.parse import quote
            authority = (
                f"{quote(str(user))}:{quote(str(password))}@{parts[0]}"
            )
    path = "/".join(parts[1:])
    # entry может быть абсолютным smb:// (вариант 2.3a-ter) — тогда используем его.
    if entry.lower().startswith("smb://"):
        return entry
    uri = f"smb://{authority}/{path}/{entry.replace(chr(92), '/')}"
    return uri


def start_player(cfg: Dict[str, Any], dev: Dict[str, Any], serial: str,
                 uri: str, state: Dict[str, Any], dstate: Dict[str, Any],
                 logger: FleetLogger, desired: str,
                 force: bool = True) -> bool:
    pkg = str(cfg.get("vlc", {}).get("package") or "org.videolan.vlc")
    # Мягкий перезапуск после естественного конца ролика: не force-stop,
    # чтобы не гасить VideoPlayerActivity и не показывать лаунчер.
    if force:
        adb_dev(cfg, serial, "shell", "am", "force-stop", pkg, timeout=20)
    smb = cfg.get("smb", {})
    # Режим playlist и явный .m3u в URI => MIME плейлиста; иначе MIME медиафайла.
    is_playlist_uri = (content_mode(dev) == "playlist"
                       or uri.lower().split("?", 1)[0].endswith((".m3u", ".m3u8")))
    if is_playlist_uri:
        mime = str(smb.get("mime_type") or "video/x-mpegurl")
    else:
        mime = str(smb.get("mime_type_single") or "application/mp4")
    # Категория BROWSABLE обязательна: без неё VLC 3.7.2 на локальной сборке
    # открывает MainTvActivity и не запускает videopleer по SMB URI.
    argv = [
        adb_bin(cfg), "-s", serial, "shell", "am", "start",
        "-a", "android.intent.action.VIEW",
        "-c", "android.intent.category.BROWSABLE",
        "-d", uri,
        "-t", mime,
    ]
    activity = cfg.get("vlc", {}).get("activity")
    rc, out, err = run_cmd(argv, timeout=30)
    # На локальной (sideload) сборке VLC 3.7.2 без явного -n
    # resolve-activity возвращает "unable to resolve Intent" — повторяем
    # с компонентой из 2.2.
    intent_error = ("Activity not found" in (out + err)
                    or "unable to resolve Intent" in (out + err))
    if rc != 0 and intent_error:
        if is_missing(activity):
            logger.warn(f"{dev['device_id']} VIEW-интент не решён; "
                        "vlc.activity не задан (снять по 2.2)")
            return False
        argv.extend(["-n", str(activity)])
        rc, out, err = run_cmd(argv, timeout=30)
    logger.device(dev["device_id"],
                  f"am start rc={rc} uri={mask_uri(uri)}")
    if rc != 0:
        logger.device(dev["device_id"], f"am start stderr: {err}")
        return False
    dstate["now_playing"] = desired
    dstate["player_state"] = "playing"
    dstate["stalled_cycles"] = 0
    dstate["last_applied_action"] = "play"
    return True


def stop_player(cfg: Dict[str, Any], dev: Dict[str, Any], serial: str,
                dstate: Dict[str, Any], logger: FleetLogger) -> None:
    pkg = str(cfg.get("vlc", {}).get("package") or "org.videolan.vlc")
    adb_dev(cfg, serial, "shell", "am", "force-stop", pkg, timeout=20)
    dstate["player_state"] = "stopped"
    dstate["now_playing"] = None
    dstate["position"] = None
    dstate["stalled_cycles"] = 0
    dstate["last_applied_action"] = "stop"
    logger.device(dev["device_id"], "VLC остановлен по расписанию")


def can_restart(dstate: Dict[str, Any], cfg: Dict[str, Any]) -> bool:
    """R13: не более 3 рестартов за 5 интервалов reconcile."""
    interval = float(cfg["reconcile_interval_seconds"])
    window = 5 * interval
    now = time.time()
    dstate["restart_times"] = [
        t for t in dstate.get("restart_times", []) if now - float(t) <= window
    ]
    if len(dstate["restart_times"]) >= 3:
        dstate["flapping"] = True
        return False
    dstate["flapping"] = False
    return True


def record_restart(dstate: Dict[str, Any]) -> None:
    dstate.setdefault("restart_times", []).append(time.time())


# ---------------------------------------------------------------------------
# 7.6 — расписание
# ---------------------------------------------------------------------------
def parse_hhmm(value: Any) -> Optional[Tuple[int, int]]:
    if is_missing(value):
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(value).strip())
    if not m:
        return None
    h, minute = int(m.group(1)), int(m.group(2))
    if 0 <= h <= 23 and 0 <= minute <= 59:
        return h, minute
    return None


def schedule_active(schedule: Any, now: Optional[datetime] = None) -> bool:
    """Возвращает True внутри окна start..stop (поддерживает ночное окно)."""
    now = now or datetime.now()
    if not isinstance(schedule, dict):
        return True
    start = parse_hhmm(schedule.get("start"))
    stop = parse_hhmm(schedule.get("stop"))
    if start is None and stop is None:
        return True
    if start is None or stop is None:
        return True
    cur = now.hour * 60 + now.minute
    s = start[0] * 60 + start[1]
    e = stop[0] * 60 + stop[1]
    if s <= e:
        return s <= cur < e
    return cur >= s or cur < e  # окно через полночь


# ---------------------------------------------------------------------------
# reconcile
# ---------------------------------------------------------------------------
def config_issues(dev: Dict[str, Any]) -> List[str]:
    issues: List[str] = []
    if is_missing(dev.get("mac")):
        issues.append("mac")
    cp = dev.get("content")
    if not isinstance(cp, dict) or is_missing(cp.get("path")):
        issues.append("content.path")
    elif not is_missing(cp.get("mode")) and str(cp["mode"]).strip().lower() not in (
            "single", "playlist"):
        issues.append("content.mode (single|playlist)")
    return issues


def reconcile_device(cfg: Dict[str, Any], dev: Dict[str, Any],
                     state: Dict[str, Any], logger: FleetLogger) -> None:
    did = dev["device_id"]
    dstate = state["devices"].setdefault(did, default_device_state())
    mode = content_mode(dev)
    dstate["content_mode"] = mode
    issues = config_issues(dev)
    dstate["config_issues"] = issues
    if issues:
        dstate["status"] = "unconfigured"
        raise_alert(state, logger, did, "UNCONFIGURED",
                    "не заполнены: " + ", ".join(issues))
        return
    clear_alert(state, did, "UNCONFIGURED")

    ip = discover_ip(cfg, dev, logger)
    if is_missing(ip):
        dstate["status"] = "no_ip"
        raise_alert(state, logger, did, "NO_IP",
                    "IP из YAML недоступен и ARP-записи по MAC нет")
        return
    serial = f"{ip}:5555"
    dstate["transport_serial"] = serial

    if not ensure_adb(cfg, dev, serial, state, dstate, logger):
        return

    # Граница окна расписания сбрасывает ручную блокировку (keep_manual, 7.6).
    active = schedule_active(dev.get("schedule"))
    if dstate.get("last_window_active") != active:
        dstate["last_window_active"] = active
        dstate["manual_override"] = False
        dstate["last_applied_action"] = None

    if not active:
        pkg = str(cfg.get("vlc", {}).get("package") or "org.videolan.vlc")
        if pidof_vlc(cfg, serial, pkg) is not None:
            stop_player(cfg, dev, serial, dstate, logger)
        dstate["player_state"] = "stopped"
        dstate["now_playing"] = None
        return

    pkg = str(cfg.get("vlc", {}).get("package") or "org.videolan.vlc")
    observed_pid = pidof_vlc(cfg, serial, pkg)
    dstate["vlc_pid"] = observed_pid

    if dstate.get("manual_override"):
        _observe(cfg, dev, serial, dstate, logger)
        return

    # 7.6 keep_manual: сохраняем только ручной ЗАПУСК VLC, сделанный пользователем,
    # когда контроллер считал, что плеер остановлен. Естественный конец ролика
    # (pid исчез после нашего play) больше не считается ручной остановкой —
    # иначе ТВ навсегда застревает в лаунчере до границы расписания.
    last = dstate.get("last_applied_action")
    if last == "stop" and observed_pid is not None:
        dstate["manual_override"] = True
        logger.device(did, "VLC запущен вручную внутри окна — keep_manual до границы")
        _observe(cfg, dev, serial, dstate, logger)
        return

    if not ensure_player(cfg, dev, serial, logger):
        dstate["status"] = "vlc_missing"
        raise_alert(state, logger, did, "VLC_MISSING",
                    "VLC не установлен и paths.vlc_apk не задан")
        return
    clear_alert(state, did, "VLC_MISSING")

    entry = first_playlist_entry(cfg, dev, logger)
    if is_missing(entry):
        dstate["status"] = "no_playlist"
        raise_alert(state, logger, did, "NO_PLAYLIST",
                    "плейлист устройства пуст или отсутствует")
        return
    clear_alert(state, did, "NO_PLAYLIST")

    # single:_URI первого медиафайла (relative ИЛИ абсолютный smb:// — 2.3a-ter).
    # playlist: URI самого playlist.m3u; повтор «всего» задаётся в UI VLC на ТВ.
    uri_entry = "playlist.m3u" if mode == "playlist" else str(entry).strip()
    desired = f"{did}:{uri_entry}"
    uri = build_smb_uri(cfg, dev, uri_entry, logger)
    if is_missing(uri):
        dstate["status"] = "bad_uri"
        raise_alert(state, logger, did, "BAD_URI",
                    "не собрать smb:// URI (проверить smb.host/share)")
        return
    clear_alert(state, did, "BAD_URI")

    pid = observed_pid
    expected = expected_media_name(uri_entry)
    if pid is None:
        _observe(cfg, dev, serial, dstate, logger)
        desc = dstate.get("media_description")
        # media_session описание сохраняется после EOF => это конец ролика,
        # а не сбой VLC. Такие рестарты не учитываются в R13.
        natural_end = bool(expected and desc and expected.lower() in desc.lower())
        if not natural_end and not can_restart(dstate, cfg):
            dstate["status"] = "flapping"
            raise_alert(state, logger, did, "FLAPPING",
                        "превышен лимит рестартов (3 за 5 интервалов)")
            return
        logger.device(did, "клип завершился — перезапуск" if natural_end
                      else "VLC не запущен — перезапуск")
        start_player(cfg, dev, serial, str(uri), state, dstate, logger,
                     desired, force=not natural_end)
        if natural_end:
            dstate["restart_times"] = []
        else:
            record_restart(dstate)
        return

    if dstate.get("now_playing") == desired:
        info = _observe(cfg, dev, serial, dstate, logger)
        desc = dstate.get("media_description")
        # VLC держит VideoPlayerActivity после EOF, но media_session уже
        # сообщает state=1. Перезапускаем сразу, не дожидаясь следующего
        # цикла и не показывая лаунчер.
        if (dstate.get("player_state") != "playing" and expected and desc
                and expected.lower() in desc.lower()):
            logger.device(did, "клип завершился — мягкий перезапуск без лаунчера")
            start_player(cfg, dev, serial, str(uri), state, dstate, logger,
                         desired, force=False)
            dstate["restart_times"] = []
            return
        stalled_for = int(cfg.get("vlc", {}).get("stall_cycles") or 3)
        if (dstate.get("stalled_cycles", 0) >= stalled_for
                and dstate.get("player_state") == "playing"):
            if can_restart(dstate, cfg):
                logger.device(did, "media_session не двигается — рестарт VLC")
                start_player(cfg, dev, serial, str(uri), state, dstate,
                             logger, desired)
                record_restart(dstate)
            else:
                dstate["status"] = "flapping"
                raise_alert(state, logger, did, "FLAPPING",
                            "превышен лимит рестартов (3 за 5 интервалов)")
        return

    # Играет не тот плейлист (например, после N6) — применить desired.
    start_player(cfg, dev, serial, str(uri), state, dstate, logger, desired)
    record_restart(dstate)


def _observe(cfg: Dict[str, Any], dev: Dict[str, Any], serial: str,
             dstate: Dict[str, Any], logger: FleetLogger) -> Optional[Dict[str, Any]]:
    """7.4: источник now_playing — media_session; иначе unknown."""
    pkg = str(cfg.get("vlc", {}).get("package") or "org.videolan.vlc")
    info = media_session_info(cfg, serial, pkg)
    desc = (info or {}).get("description")
    prev_desc = dstate.get("media_description")
    desc_changed = bool(desc and prev_desc and desc != prev_desc)
    if desc:
        dstate["media_description"] = desc

    playing = bool((info or {}).get("playing"))
    pos = (info or {}).get("position")
    if pos is None or int(pos) <= 0:
        # SMB-сессия VLC часто публикует position=0 всё время (п. 9 практик).
        # Это не признак зависания: считаем позицию недоступной.
        dstate["position_stale"] = True
        dstate["player_state"] = "playing" if playing else "unknown"
        if not playing:
            dstate["stalled_cycles"] = int(dstate.get("stalled_cycles", 0)) + 1
        return info

    pos = int(pos)
    prev = dstate.get("position")
    dstate["position_stale"] = False
    if prev is None or pos > prev or pos < prev or desc_changed:
        # Рост/сброс позиции или смена трека — нормальный прогресс (п. 9 практик).
        dstate["position"] = pos
        dstate["stalled_cycles"] = 0
        dstate["player_state"] = "playing"
    else:
        dstate["stalled_cycles"] = int(dstate.get("stalled_cycles", 0)) + 1
        dstate["player_state"] = "playing" if playing else "unknown"
    return info


def reconcile_once(cfg: Dict[str, Any], state: Dict[str, Any],
                   logger: FleetLogger) -> None:
    """Один полный цикл. Вызывается только под state_file_lock()."""
    global CYCLE_COUNT
    # Проверки инфраструктуры сами не должны ронять цикл.
    try:
        if CYCLE_COUNT > 0:
            check_heartbeat(cfg, state, logger)
    except Exception as exc:
        raise_alert(state, logger, "controller", "CHECK_ERROR",
                    f"heartbeat: {type(exc).__name__}: {exc}")
    try:
        check_inventory(cfg, state, logger)
    except Exception as exc:
        raise_alert(state, logger, "controller", "CHECK_ERROR",
                    f"inventory: {type(exc).__name__}: {exc}")

    for dev in cfg["devices"]:
        try:
            reconcile_device(cfg, dev, state, logger)
        except Exception as exc:  # отказ одного узла не роняет остальные
            did = dev.get("device_id", "?")
            state["devices"].setdefault(did, default_device_state())["status"] = "error"
            raise_alert(state, logger, did, "RECONCILE_ERROR",
                        f"{type(exc).__name__}: {exc}")
            logger.error(traceback.format_exc())
    check_mass_reauth(state, logger)
    state["last_reconcile"] = now_iso()
    CYCLE_COUNT += 1
    save_state(state)


def reconcile_cycle(cfg: Dict[str, Any], logger: FleetLogger,
                    state_path: Path = STATE_PATH) -> Dict[str, Any]:
    """Единственная точка входа для once/loop: один writer под блокировкой файла."""
    with state_file_lock():
        state = load_state(state_path)
        reconcile_once(cfg, state, logger)
        return state


def cmd_reset_device(state_path: Path, device_id: str) -> None:
    """Безопасная замена ручной правки state.json (под той же блокировкой)."""
    expected = {f"tv-{i:02d}" for i in range(1, 10)}
    if device_id not in expected:
        raise ValueError(f"неизвестный device_id: {device_id}; ожидается {sorted(expected)}")
    with state_file_lock():
        state = load_state(state_path)
        state.setdefault("devices", {})[device_id] = default_device_state()
        save_state(state, state_path)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def print_status(cfg: Dict[str, Any], state: Dict[str, Any]) -> None:
    print(f"last_reconcile: {state.get('last_reconcile') or '-'}")
    print(f"{'device':<8} {'status':<14} {'mode':<9} {'transport_serial':<22} "
          f"{'player':<10} now_playing")
    print("-" * 99)
    for dev in cfg["devices"]:
        did = dev["device_id"]
        d = state.get("devices", {}).get(did, default_device_state())
        print(
            f"{did:<8} {d.get('status','-'):<14} "
            f"{str(d.get('content_mode') or content_mode(dev)):<9} "
            f"{str(d.get('transport_serial') or '-'):<22} "
            f"{d.get('player_state','-'):<10} {d.get('now_playing') or '-'}"
        )
    alerts = state.get("alerts", [])
    print("-" * 99)
    if alerts:
        print(f"Активные тревоги ({len(alerts)}):")
        for a in alerts:
            print(f"  {a.get('time')} {a.get('device_id')} {a.get('code')}: "
                  f"{a.get('message')} (x{a.get('count',1)})")
    else:
        print("Активных тревог нет.")


def cmd_viewer_spec(cfg: Dict[str, Any], state: Dict[str, Any]) -> None:
    """Для viewer.cmd: 'device_id;serial' по state.json (fallback — fleet.yaml)."""
    for dev in cfg["devices"]:
        did = dev["device_id"]
        d = state.get("devices", {}).get(did, {})
        serial = d.get("transport_serial") or dev.get("transport_serial")
        if is_missing(serial):
            continue
        if d.get("status") not in (None, "device", "unknown") and d:
            continue
        print(f"{did};{serial}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Контроллер парка Android TV")
    p.add_argument("command", choices=[
        "status", "once", "loop", "viewer-spec", "reset-device",
    ])
    p.add_argument("device_id", nargs="?", help="только для reset-device")
    p.add_argument("--config", default=str(CONFIG_PATH))
    p.add_argument("--state", default=str(STATE_PATH))
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    cfg_path = Path(args.config)
    state_path = Path(args.state)

    if args.command == "reset-device":
        if not args.device_id:
            sys.stderr.write("ERROR: reset-device требует device_id (tv-01..tv-09)\n")
            return 2
        try:
            cmd_reset_device(state_path, args.device_id)
        except Exception as exc:
            sys.stderr.write(f"RESET ERROR: {exc}\n")
            return 2
        print(f"{args.device_id}: состояние сброшено")
        return 0

    logger = FleetLogger(LOG_DIR)
    try:
        cfg = load_config(cfg_path)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        sys.stderr.write(f"CONFIG ERROR: {exc}\n")
        return 2
    state = load_state(state_path)  # читатели без файловой блокировки (os.replace)

    if args.command == "status":
        print_status(cfg, state)
        return 0
    if args.command == "viewer-spec":
        cmd_viewer_spec(cfg, state)
        return 0

    if args.command == "once":
        fresh_state = reconcile_cycle(cfg, logger, state_path)
        logger.rotate_all(d["device_id"] for d in cfg["devices"])
        print_status(cfg, fresh_state)
        return 0

    # loop — для NSSM; бесконечно, с интервалом из fleet.yaml.
    interval = float(cfg["reconcile_interval_seconds"])
    logger.info("tv-fleet loop started, interval=%ss" % interval)
    while True:
        started = time.time()
        try:
            fresh = load_config(cfg_path)
            reconcile_cycle(fresh, logger, state_path)
            logger.rotate_all(d["device_id"] for d in fresh["devices"])
        except Exception:
            logger.error("loop iteration failed:\n" + traceback.format_exc())
        time.sleep(max(1.0, interval - (time.time() - started)))


if __name__ == "__main__":
    sys.exit(main())
