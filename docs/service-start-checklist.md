# Чек-лист регистрации и запуска службы tv-fleet

Статус: **готово к выполнению**. Регистрация службы выполняется отдельно от
подготовки файлов; ниже — проверенный порядок. P0-доработки (блокировка
`state.json`, heartbeat, сверка inventory, `reset-device`) уже в коде.

## 0. Предусловия (обязательно)

| # | Что должно быть готово | Источник |
| --- | --- | --- |
| 1 | `fleet.yaml`: 9 записей, из них 7 активных с реальными `ip`/`transport_serial`, MAC и firmware; tv-03/tv-04 — «отложено» (без MAC) | шаги 0.0–0.2, 1.6 |
| 2 | `vlc.activity` прочитан с устройства, а не угадан; `vlc.package` подтверждён | шаг 2.2 |
| 3 | Формат пути M3U в `playlist.m3u` подтверждён пилотом 2.3a-ter | шаг 2.3 |
| 4 | SMB-шара `tv-fleet` с гостевым доступом read-only (`Everyone: Read`, RX), пароль не задаётся | шаг 1.5 |
| 5 | SMBv1 выключен: пилот 2.3 `PASS` на SMB2, значит условие R8 выполнено | R8 / R16, шаг 1.7 |
| 6 | `TV_MEDIA_PASS` при необходимости задан вне Git (Cred Manager / DPAPI / системная переменная), **не** в `fleet.yaml` и **не** в скриптах | R7 / R21 |
| 7 | У 7 активных по ≥2 файла; у tv-07 — 19 эпизодов Barboskiny S17 E01–E19 | шаг 3 |
| 8 | VLC.apk установлен на ТВ; после sideload выполнены `pm enable` и онбординг | шаг 2.2 / 7.1 |
| 9 | P0-проверки пройдены: 11 тестов, `py_compile`, сверка inventory | `tests\test_core.py`, `docs\STATE-MODEL.md` |

## 1. Проверка инструментов (обычный PowerShell)

```powershell
& "C:\tv-fleet\runtime\python\python.exe" --version
& "C:\tv-fleet\runtime\python\python.exe" -m pip show PyYAML psutil
& "C:\tv-fleet\bin\scrcpy\scrcpy.exe" --version
& "C:\tv-fleet\bin\adb\adb.exe" version
& "C:\tv-fleet\bin\ffmpeg\ffprobe.exe" -version
(Get-Item "C:\tv-fleet\nssm.exe").VersionInfo.FileVersion
Test-Path "C:\tv-fleet\tools\VLC.apk"
```

Ожидаемо: Python 3.12.10, scrcpy 5.0.1, NSSM 2.24-101-g897c7ad, `True`.

## 2. Сухая проверка кода и конфигурации (без ТВ)

```cmd
cd /d C:\tv-fleet
"C:\tv-fleet\runtime\python\python.exe" -m py_compile tv_fleet.py
"C:\tv-fleet\runtime\python\python.exe" tv_fleet.py status
"C:\tv-fleet\runtime\python\python.exe" tv_fleet.py viewer-spec
```

`status` без ТВ выдаст предупреждения о недоступных устройствах — это нормально.
`viewer-spec` печатает 7 строк для активных ТВ вида `tv-01;192.168.1.51:5555`; tv-03/tv-04 — «отложено».

## 3. Регистрация службы — ТОЛЬКО от имени администратора

Открыть **PowerShell/cmd «от имени администратора»** (NSSM не сможет создать
службу без повышенных прав), затем:

```cmd
cd /d C:\tv-fleet
install_service.cmd
```

Что делает скрипт (проверить перед запуском):
- регистрирует `tv-fleet` с исполняемым файлом Python и параметрами
  `C:\tv-fleet\tv_fleet.py loop`;
- `AppDirectory = C:\tv-fleet`;
- `Start = SERVICE_AUTO_START`, `AppRestartDelay = 5000`;
- `AppStdout/AppStderr = C:\tv-fleet\logs\service-*.log`;
- **не** добавляет `TV_MEDIA_PASS` в `AppEnvironmentExtra` (секрет хранится вне Git).

## 4. Проверка регистрации (до запуска)

```cmd
"C:\tv-fleet\nssm.exe" get tv-fleet Application
"C:\tv-fleet\nssm.exe" get tv-fleet AppParameters
"C:\tv-fleet\nssm.exe" get tv-fleet AppDirectory
"C:\tv-fleet\nssm.exe" get tv-fleet Start
C:\Windows\System32\sc.exe query tv-fleet
```

Ожидаемо: `Application` = путь к `python.exe`, `AppParameters` =
`C:\tv-fleet\tv_fleet.py loop`, `Start` = `SERVICE_AUTO_START`, состояние `STOPPED`.

## 5. Запуск и наблюдение

```cmd
net start tv-fleet
C:\Windows\System32\sc.exe query tv-fleet
type C:\tv-fleet\logs\service-stdout.log
type C:\tv-fleet\logs\service-stderr.log
type C:\tv-fleet\logs\fleet.log
type C:\tv-fleet\state.json
```

Признаки нормы: служба `RUNNING`, в `state.json` 9 записей (7 активных), алерты не
растут, `fleet.log` не содержит повторяющихся `ERROR`.
Служба работает в сессии 0 **headless** и никогда не запускает scrcpy (R18).

## 6. Витрина — отдельно, в пользовательской сессии

После того как `state.json` заполнен и сервис работает:

```cmd
cd /d C:\tv-fleet
viewer.cmd
```

Ожидаемо: окна `TV-01…TV-09` только для устройств из `viewer-spec` (сейчас 7), заголовки `TV-XX_IP:5555`,
по одному scrcpy на устройство, без звука. Управление мышью/клавиатурой
**включено** по решению пользователя 2026-11-24 (`--no-control` убран) —
случайные клики попадают на ТВ. Остановка: `taskkill /IM scrcpy.exe /F`.

## 7. Откат / останов

```cmd
net stop tv-fleet
cd /d C:\tv-fleet
uninstall_service.cmd
C:\Windows\System32\sc.exe query tv-fleet
```

`uninstall_service.cmd` останавливает и удаляет службу; медиа и SMB-шару
**не трогает** (полный порядок отката 10.4 — в `docs\runbook.md`).
