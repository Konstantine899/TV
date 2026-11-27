#!/usr/bin/env python3
# ASCII-only helper: convert media in one TV content folder to the local reference profile.
import os
import sys
import json
import shutil
import subprocess

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PY = r"C:\tv-fleet\runtime\python\python.exe"
FFMPEG = r"C:\tv-fleet\bin\ffmpeg\ffmpeg.exe"
FFPROBE = r"C:\tv-fleet\bin\ffmpeg\ffprobe.exe"
ROOT = r"C:\tv-fleet\content"
ACTIVE = {"tv-01", "tv-02", "tv-05", "tv-06", "tv-07", "tv-08", "tv-09"}
VIDEO_EXT = {".mp4", ".mkv", ".avi", ".mov", ".ts", ".webm", ".m4v"}


def run(cmd, raw=False):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    data = p.stdout
    if raw:
        return p.returncode, data
    return p.returncode, data.decode("utf-8", errors="replace")


def probe(path):
    rc, out = run([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    if rc != 0:
        return None
    try:
        return json.loads(out)
    except Exception:
        return None


def stream_info(info, kind):
    for s in info.get("streams", []):
        if s.get("codec_type") == kind:
            return s
    return None


def to_int(value):
    try:
        return int(value)
    except Exception:
        return 0


def profile_ok(info):
    if not info:
        return False
    v = stream_info(info, "video")
    a = stream_info(info, "audio")
    if not v or not a:
        return False
    vb = to_int(v.get("bit_rate"))
    ab = to_int(a.get("bit_rate"))
    return (
        v.get("codec_name") == "h264"
        and v.get("profile") == "High"
        and to_int(v.get("width")) == 1280
        and to_int(v.get("height")) == 720
        and 1500000 <= vb <= 2000000
        and a.get("codec_name") == "aac"
        and a.get("profile") == "LC"
        and ab >= 120000
    )


def unique_path(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while True:
        cand = "%s-%d%s" % (base, i, ext)
        if not os.path.exists(cand):
            return cand
        i += 1


def main():
    if len(sys.argv) != 2:
        print("USAGE: convert_media.py <tv-content-directory>")
        return 2
    folder = os.path.abspath(sys.argv[1])
    did = os.path.basename(folder.rstrip("\\/"))
    if did not in ACTIVE or os.path.normcase(os.path.dirname(folder)) != os.path.normcase(ROOT):
        print("REFUSE: folder must be one active TV content directory under %s" % ROOT)
        return 2
    media = os.path.join(folder, "media")
    if not os.path.isdir(media):
        print("REFUSE: no media directory")
        return 2

    ref = None
    for name in ("%s-02.mp4" % did, "%s-01.mp4" % did):
        path = os.path.join(media, name)
        if os.path.isfile(path) and profile_ok(probe(path)):
            ref = name
            break
    if not ref:
        print("REFUSE: no compliant reference video in media")
        return 2

    playlist = os.path.join(folder, "playlist.m3u")
    changes = []
    converted = 0
    skipped = 0
    failed = 0

    names = sorted(
        n for n in os.listdir(media)
        if os.path.isfile(os.path.join(media, n))
        and os.path.splitext(n)[1].lower() in VIDEO_EXT
        and n.lower() != "black.mp4"
        and n != ref
    )

    print("REFERENCE", ref)
    print("FOUND", len(names))

    for name in names:
        src = os.path.join(media, name)
        info = probe(src)
        if profile_ok(info):
            print("SKIP", name)
            skipped += 1
            continue
        stem = os.path.splitext(name)[0]
        tmp = os.path.join(media, "%s.convert.tmp.mp4" % stem)
        cmd = [
            FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
            "-i", src,
            "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn",
            "-vf", "scale=1280:720:flags=lanczos",
            "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high",
            "-b:v", "1800k", "-maxrate", "2000k", "-bufsize", "3600k",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "128k",
            "-ac", "2", "-ar", "48000", "-movflags", "+faststart",
            tmp,
        ]
        rc, out = run(cmd)
        if rc != 0 or not profile_ok(probe(tmp)):
            print("FAILED", name, out.strip()[-300:])
            if os.path.exists(tmp):
                os.remove(tmp)
            failed += 1
            continue
        source_dir = os.path.join(media, "_source")
        os.makedirs(source_dir, exist_ok=True)
        backup = unique_path(os.path.join(source_dir, name))
        shutil.move(src, backup)
        dst_name = "%s.mp4" % stem
        dst = os.path.join(media, dst_name)
        if os.path.exists(dst):
            os.remove(dst)
        shutil.move(tmp, dst)
        changes.append((name, dst_name))
        converted += 1
        print("CONVERTED", name, "->", dst_name)

    if changes and os.path.isfile(playlist):
        with open(playlist, "r", encoding="utf-8-sig", newline="") as f:
            text = f.read()
        for old, new in changes:
            text = text.replace("media\\%s" % old, "media\\%s" % new)
        with open(playlist, "w", encoding="utf-8-sig", newline="") as f:
            f.write(text)
        print("PLAYLIST_UPDATED", playlist)

    if changes:
        rc1, out1 = run([PY, r"C:\tv-fleet\tv_fleet.py", "reset-device", did])
        rc2, out2 = run([PY, r"C:\tv-fleet\tv_fleet.py", "once"])
        print("RESET_DEVICE_RC", rc1)
        print(out1.strip())
        print("ONCE_RC", rc2)
        print(out2.strip())

    print("DONE converted=%d skipped=%d failed=%d" % (converted, skipped, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
