#!/usr/bin/env python3
# ASCII-only helper for manual black-screen mode on one active TV.
# Usage:
#   python black_screen.py start tv-01
#   python black_screen.py stop  tv-01
import csv
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(r"C:\tv-fleet")
PY = ROOT / "runtime" / "python" / "python.exe"
CONTROLLER = ROOT / "tv_fleet.py"
FLEET = ROOT / "fleet.yaml"
INVENTORY = ROOT / "config" / "inventory.csv"
ADB = ROOT / "bin" / "adb" / "adb.exe"
BLACK = "black.mp4"
ACTIVE = ["tv-01", "tv-02", "tv-05", "tv-06", "tv-07", "tv-08", "tv-09"]
VLC_ACTIVITY = "org.videolan.vlc/.gui.video.VideoPlayerActivity"


def run(argv, timeout=180):
    p = subprocess.run(
        [str(x) for x in argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if p.returncode != 0:
        raise RuntimeError("CMD FAILED: %s\n%s\n%s" % (" ".join(map(str, argv)), p.stdout, p.stderr))
    return p.stdout.strip()


def dev_dir(dev):
    return ROOT / "content" / dev


def playlist_path(dev):
    return dev_dir(dev) / "playlist.m3u"


def backup_paths(dev):
    d = dev_dir(dev)
    return {
        "playlist": d / ("playlist.m3u.black-%s" % dev),
        "fleet": ROOT / ("fleet.yaml.black-%s" % dev),
        "inventory": ROOT / ("inventory.csv.black-%s" % dev),
    }


def ensure_backups(dev):
    b = backup_paths(dev)
    for key, src in (("playlist", playlist_path(dev)), ("fleet", FLEET), ("inventory", INVENTORY)):
        dst = b[key]
        if not dst.exists():
            shutil.copy2(src, dst)
            print("BACKUP %s -> %s" % (src, dst))


def read_ip(dev):
    text = FLEET.read_text(encoding="utf-8-sig")
    m = re.search(r"^\s*- device_id:\s*%s\s*$.*?^\s*ip:\s*\"([^\"]+)\"" % re.escape(dev), text, re.S | re.M)
    if not m:
        raise RuntimeError("ip not found for %s" % dev)
    return m.group(1)


def set_fleet_mode(dev, mode):
    text = FLEET.read_text(encoding="utf-8-sig")
    pat = re.compile(r"(^  - device_id:\s*%s\s*$.*?)(?=^  - device_id:|\Z)" % re.escape(dev), re.S | re.M)
    m = pat.search(text)
    if not m:
        raise RuntimeError("device block not found: %s" % dev)
    block = m.group(1)
    new_block, n = re.subn(r'mode:\s*"[^"]+"', 'mode: "%s"' % mode, block, count=1)
    if n != 1:
        raise RuntimeError("mode field not found in %s block" % dev)
    FLEET.write_text(text[:m.start(1)] + new_block + text[m.end(1):], encoding="utf-8-sig")


def set_inventory_mode(dev, mode):
    with INVENTORY.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys()) if rows else []
    found = False
    for row in rows:
        if row.get("device_id") == dev:
            row["content_mode"] = mode
            found = True
    if not found:
        raise RuntimeError("device not found in inventory: %s" % dev)
    with INVENTORY.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_black_playlist(dev):
    p = playlist_path(dev)
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        f.write("#EXTM3U\r\n")
        f.write("#EXTINF:10,black-screen\r\n")
        f.write("media\\%s\r\n" % BLACK)


def view_intent(dev, media, mime):
    ip = read_ip(dev)
    uri = "smb://192.168.1.50/tv-fleet/%s/media/%s" % (dev, media)
    argv = [
        ADB, "-s", ip + ":5555", "shell", "am", "start",
        "-a", "android.intent.action.VIEW",
        "-c", "android.intent.category.BROWSABLE",
        "-d", uri,
        "-t", mime,
        "-n", VLC_ACTIVITY,
    ]
    return run(argv, timeout=60)


def controller(argv):
    return run([PY, CONTROLLER] + argv, timeout=180)


def start(dev):
    if dev not in ACTIVE:
        raise RuntimeError("device not active: %s" % dev)
    if not (dev_dir(dev) / "media" / BLACK).exists():
        raise RuntimeError("black file missing: %s" % (dev_dir(dev) / "media" / BLACK))
    ensure_backups(dev)
    write_black_playlist(dev)
    set_fleet_mode(dev, "single")
    set_inventory_mode(dev, "single")
    controller(["reset-device", dev])
    controller(["once"])
    out = view_intent(dev, BLACK, "application/mp4")
    print(out)
    print("BLACK STARTED %s" % dev)
    print(controller(["status"]))


def stop(dev):
    if dev not in ACTIVE:
        raise RuntimeError("device not active: %s" % dev)
    b = backup_paths(dev)
    for key, dst in (("playlist", playlist_path(dev)), ("fleet", FLEET), ("inventory", INVENTORY)):
        src = b[key]
        if not src.exists():
            raise RuntimeError("backup missing: %s" % src)
        shutil.copy2(src, dst)
        print("RESTORED %s -> %s" % (src, dst))
    controller(["reset-device", dev])
    controller(["once"])
    out = view_intent(dev, "playlist.m3u", "video/x-mpegurl")
    print(out)
    print("BLACK STOPPED %s" % dev)
    print(controller(["status"]))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("start", "stop"):
        print("usage: black_screen.py start|stop tv-XX", file=sys.stderr)
        sys.exit(2)
    try:
        (start if sys.argv[1] == "start" else stop)(sys.argv[2])
    except Exception as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        sys.exit(1)
