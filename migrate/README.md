# migrate/

Scripts for moving tv-fleet to another Windows PC. They are for the new PC and were not run on the current PC.

User decisions (2026-11-27):
- new PC IP: `192.168.1.49`;
- media is copied separately from an external carrier;
- FFmpeg archive, FFprobe and `VLC.apk` are stored in `C:\tv-fleet\tools`;
- logs are not migrated;
- network equipment is not touched;
- TCP 5555 restriction remains not applied, with risk accepted in the documentation.

Order:
1. Clone the repository with git, then run `01-check.ps1`.
2. Run `02-install-deps.ps1` to verify hashes and install FFmpeg/FFprobe locally under `bin\ffmpeg`.
3. Run `03-content.ps1 -SourceRoot <path>` to copy the seven active TV content directories from the external carrier.
4. Run `04-service.ps1` as Administrator to register the NSSM service in session 0 with the portable runtime Python.
5. Run `05-configure.ps1` to replace `network.pc_ip` with `192.168.1.49`.
6. Run `06-verify.ps1` to compile, run 11 tests, check the service, status, viewer-spec, firewall and content.
7. Use `rollback.ps1` as Administrator only if the service/configuration migration must be undone.

Do not copy `state.json`, `state.json.lock`, `*.pid`, `logs\`, or `bin\ffmpeg\`. State is created fresh by the controller; apply changes only through `reset-device` and `once`.

Invariants: `reconcile_interval_seconds=60`, `heartbeat_stale_intervals=3`, `content.mode=playlist` for seven active TVs, profile 720p / 1.5-2 Mbit/s / AAC-LC 128 kbit/s, window 08:00-23:00, `timezone: null`, backup retained until signed acceptance. `tv-03`/`tv-04` remain deferred; 9/9 acceptance is not closed; no deadlines are assigned.
