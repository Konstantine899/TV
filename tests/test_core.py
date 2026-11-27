#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
P0-тесты контроллера tv-fleet. Не требуют телевизоров, ADB или сети.

Запуск:
  python -m unittest discover -s C:\tv-fleet\tests -v
"""

from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tv_fleet  # noqa: E402


class CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        patches = [
            mock.patch.object(tv_fleet, "ROOT", self.tmp),
            mock.patch.object(tv_fleet, "STATE_LOCK_PATH", self.tmp / "state.lock"),
            mock.patch.object(tv_fleet, "INVENTORY_PATH", self.tmp / "inventory.csv"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.logger = tv_fleet.FleetLogger(self.tmp / "logs")

    def _cfg(self) -> dict:
        devices = []
        for i in range(1, 10):
            did = f"tv-{i:02d}"
            ip = f"192.168.1.{50 + i}"
            devices.append({
                "device_id": did,
                "ip": ip,
                "transport_serial": f"{ip}:5555",
                "mac": f"90:e4:68:97:90:{i:02x}",
                "content": {"path": did, "mode": "single"},
            })
        return {"reconcile_interval_seconds": 60, "devices": devices}

    # --- базовые утилиты -------------------------------------------------
    def test_is_missing_and_mask_uri(self) -> None:
        self.assertTrue(tv_fleet.is_missing(None))
        self.assertTrue(tv_fleet.is_missing("  "))
        self.assertTrue(tv_fleet.is_missing("PENDING"))
        self.assertFalse(tv_fleet.is_missing("tv-01"))
        self.assertEqual(
            tv_fleet.mask_uri("smb://user:pass@host/share"),
            "smb://***:***@host/share",
        )

    # --- расписание ------------------------------------------------------
    def test_schedule_active_day_and_overnight(self) -> None:
        self.assertEqual(tv_fleet.parse_hhmm("08:00"), (8, 0))
        self.assertIsNone(tv_fleet.parse_hhmm("25:00"))
        day = {"start": "08:00", "stop": "23:00"}
        self.assertTrue(tv_fleet.schedule_active(day, datetime(2026, 11, 24, 10, 0)))
        self.assertFalse(tv_fleet.schedule_active(day, datetime(2026, 11, 24, 23, 30)))
        night = {"start": "22:00", "stop": "06:00"}
        self.assertTrue(tv_fleet.schedule_active(night, datetime(2026, 11, 24, 23, 0)))
        self.assertTrue(tv_fleet.schedule_active(night, datetime(2026, 11, 25, 3, 0)))
        self.assertFalse(tv_fleet.schedule_active(night, datetime(2026, 11, 24, 12, 0)))

    # --- пути и плейлист -------------------------------------------------
    def test_playlist_path_traversal_guard(self) -> None:
        cfg = {"paths": {"content_root": "content"}}
        good = tv_fleet.playlist_path(cfg, {"content": {"path": "tv-01"}})
        expected = (self.tmp / "content" / "tv-01" / "playlist.m3u").resolve()
        self.assertEqual(good, expected)
        self.assertIsNone(
            tv_fleet.playlist_path(cfg, {"content": {"path": "../outside"}})
        )
        self.assertIsNone(
            tv_fleet.playlist_path(cfg, {"content": {"path": str(self.tmp / "evil")}})
        )

    def test_first_playlist_entry_skips_bom_comments_and_blanks(self) -> None:
        cfg = {"paths": {"content_root": "content"}}
        folder = self.tmp / "content" / "tv-01"
        folder.mkdir(parents=True)
        (folder / "playlist.m3u").write_text(
            "\ufeff#EXTM3U\n\n#EXTINF:30,clip-1\nmedia\\tv-01-02.mp4\n",
            encoding="utf-8",
        )
        self.assertEqual(
            tv_fleet.first_playlist_entry(cfg, {"content": {"path": "tv-01"}}, self.logger),
            "media\\tv-01-02.mp4",
        )

    # --- SMB URI ---------------------------------------------------------
    def test_build_smb_uri_guest_uri_mode_and_absolute(self) -> None:
        cfg = {
            "smb": {
                "host": "192.168.1.50",
                "share": "tv-fleet",
                "share_root": "",
                "credentials_mode": "guest",
                "username": None,
            }
        }
        dev = {"device_id": "tv-01", "content": {"path": "tv-01"}}
        uri = tv_fleet.build_smb_uri(cfg, dev, "media\\tv-01-02.mp4", self.logger)
        self.assertEqual(uri, "smb://192.168.1.50/tv-fleet/tv-01/media/tv-01-02.mp4")
        self.assertEqual(
            tv_fleet.build_smb_uri(cfg, dev, "smb://other/x", self.logger),
            "smb://other/x",
        )
        with mock.patch.dict(os.environ, {"TV_MEDIA_PASS": "p@ss"}):
            cfg["smb"]["credentials_mode"] = "uri"
            cfg["smb"]["username"] = "user"
            secret_uri = tv_fleet.build_smb_uri(
                cfg, dev, "playlist.m3u", self.logger
            )
        self.assertIn("user:p%40ss@192.168.1.50", secret_uri)
        self.assertNotIn("p@ss", secret_uri)

    # --- алерты и рестарты -----------------------------------------------
    def test_alert_dedup_and_clear(self) -> None:
        state = tv_fleet.default_state()
        tv_fleet.raise_alert(state, self.logger, "tv-01", "X", "первое")
        tv_fleet.raise_alert(state, self.logger, "tv-01", "X", "второе")
        self.assertEqual(len(state["alerts"]), 1)
        self.assertEqual(state["alerts"][0]["count"], 2)
        self.assertEqual(state["alerts"][0]["message"], "второе")
        tv_fleet.clear_alert(state, "tv-01", "X")
        self.assertEqual(state["alerts"], [])

    def test_restart_guard_and_expiry(self) -> None:
        cfg = {"reconcile_interval_seconds": 10}  # окно 50 с
        dstate = tv_fleet.default_device_state()
        self.assertTrue(tv_fleet.can_restart(dstate, cfg))
        for _ in range(3):
            tv_fleet.record_restart(dstate)
        self.assertFalse(tv_fleet.can_restart(dstate, cfg))
        self.assertTrue(dstate["flapping"])
        dstate["restart_times"] = [time.time() - 100]
        self.assertTrue(tv_fleet.can_restart(dstate, cfg))
        self.assertFalse(dstate["flapping"])

    def test_media_session_regex_constants(self) -> None:
        raw = "state=3\nposition=5150\ndescription=tv-01-02\nactive=true"
        self.assertEqual(tv_fleet.POSITION_RE.search(raw).group(1), "5150")
        self.assertEqual(tv_fleet.PLAYBACK_STATE_RE.search(raw).group(1), "3")
        self.assertEqual(
            tv_fleet.MEDIA_DESCRIPTION_RE.search(raw).group(1).strip(), "tv-01-02"
        )

    # --- новые P0-проверки -----------------------------------------------
    def test_heartbeat_alert_and_clear(self) -> None:
        cfg = {"reconcile_interval_seconds": 1, "heartbeat_stale_intervals": 2}
        state = tv_fleet.default_state()
        old = datetime.now().astimezone() - timedelta(seconds=5)
        state["last_reconcile"] = old.isoformat()
        tv_fleet.check_heartbeat(cfg, state, self.logger)
        codes = [a["code"] for a in state["alerts"]]
        self.assertIn(tv_fleet.HEARTBEAT_ALERT, codes)
        state["last_reconcile"] = datetime.now().astimezone().isoformat()
        tv_fleet.check_heartbeat(cfg, state, self.logger)
        self.assertEqual(state["alerts"], [])

    def test_inventory_drift(self) -> None:
        cfg = self._cfg()
        header = ["device_id", "transport_serial", "current_ip", "mac", "content_mode"]
        with tv_fleet.INVENTORY_PATH.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=header)
            writer.writeheader()
            for dev in cfg["devices"]:
                writer.writerow({
                    "device_id": dev["device_id"],
                    "transport_serial": dev["transport_serial"],
                    "current_ip": dev["ip"],
                    "mac": dev["mac"],
                    "content_mode": "single",
                })
        state = tv_fleet.default_state()
        tv_fleet.check_inventory(cfg, state, self.logger)
        self.assertEqual(state["alerts"], [])

        raw = tv_fleet.INVENTORY_PATH.read_text(encoding="utf-8")
        raw = raw.replace("90:e4:68:97:90:01", "00:00:00:00:00:00")
        tv_fleet.INVENTORY_PATH.write_text(raw, encoding="utf-8")
        tv_fleet.check_inventory(cfg, state, self.logger)
        self.assertEqual(len(state["alerts"]), 1)
        self.assertEqual(state["alerts"][0]["device_id"], "tv-01")
        self.assertEqual(state["alerts"][0]["code"], tv_fleet.INVENTORY_ALERT)

    def test_state_file_lock_and_reset_device(self) -> None:
        with tv_fleet.state_file_lock():
            self.assertTrue(tv_fleet.STATE_LOCK_PATH.exists())
            self.assertGreater(tv_fleet.STATE_LOCK_PATH.stat().st_size, 0)
        state_path = self.tmp / "state.json"
        state = tv_fleet.default_state()
        state["devices"]["tv-01"] = tv_fleet.default_device_state()
        state["devices"]["tv-01"]["status"] = "playing"
        state_path.write_text(json.dumps(state), encoding="utf-8")
        tv_fleet.cmd_reset_device(state_path, "tv-01")
        loaded = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(loaded["devices"]["tv-01"]["status"], "unknown")
        with self.assertRaises(ValueError):
            tv_fleet.cmd_reset_device(state_path, "tv-99")


if __name__ == "__main__":
    unittest.main()
