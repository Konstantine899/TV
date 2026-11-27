# tv-fleet
> 2026-11-25: после переноса в одну директорию старые каталоги `C:\platform-tools`, `C:\scrcpy`, `C:\nssm` удалены. Использовать только пути внутри `C:\tv-fleet`.
 — парк из 9 Android TV

Каркас проекта по плану rev 4
(`D:\Dev\tools\DBObsidian\resume-app\wiki\TV\00-tv-fleet-implementation-plan.md`),
шаг 4. Создано **до** появления доступа к телевизорам; по состоянию на
2026-11-27 подтверждены 7 активных ТВ (`tv-01`, `tv-02`, `tv-05`, `tv-06`,
`tv-07`, `tv-08`, `tv-09`, все `device`/`playing`). `tv-03` и `tv-04` —
«отложено» (`unconfigured`, без MAC), в контур не входят. Приёмка 9/9 не закрыта.

> **Полная инструкция по использованию:** `docs\USER-GUIDE.md`.
> **Модель состояния и правила записи:** `docs\STATE-MODEL.md`.

## Что уже сделано (офлайн, без ТВ)

- Структура каталогов раздела 4 плана.
- `fleet.yaml` — SSOT на 9 устройств, per-device `content.path`, `content.mode`
  (`single` / `playlist`) и расписание.
- `tv_fleet.py` — контроллер: `status`, `once`, `loop`, `viewer-spec`,
  `reset-device`. Реализованы ADB-цикл (5.1–5.5), VLC-цикл (7.1–7.8), тревоги,
  атомарный `state.json` с межпроцессной блокировкой, heartbeat и сверка
  `inventory.csv`, лимит рестартов R13, массовый re-auth R2/N14, `keep_manual`.
- `tests\test_core.py` — 11 офлайн-тестов чистых функций (без ТВ и ADB).
- `viewer.cmd` — витрина scrcpy×9 в сессии пользователя (6.x, R18).
- `view-one.cmd` и `view-tv-01.cmd` … `view-tv-09.cmd` — отдельное окно
  scrcpy для одного ТВ (вынесено из `viewer.cmd` как единый источник правил).
- `install_service.cmd` / `uninstall_service.cmd` — NSSM (8.x), без секретов.
- Шаблоны config/ и docs/ без подставленных фактов.
- Инструменты: `tools\convert_media.py` и `convert.cmd` в семи папках
  `content\tv-XX`; `tools\black_screen.py`, `black-start.cmd`, `black-stop.cmd`
  и `media\black.mp4` в тех же папках; `README.md` в семи папках с полной
  инструкцией. Заголовки окон scrcpy в `view-one.cmd` — `TV-XX_IP:5555`
  (без пробела).

## Что сделано по ТВ и что осталось

| Шаг | Состояние |
| --- | --- |
| 0.0–0.2 | ADB bootstrap и инвентарь выполнены для 7 активных ТВ; `tv-03`/`tv-04` — «отложено» |
| 1.6–1.8 | SMB-шара и канал проверены на 7 активных ТВ |
| 2 | Пилот 2.3/2.4 `PASS` на 7 ТВ; формат путей 2.3a-ter остаётся PENDING (оба варианта работоспособны) |
| 3 | Контент для 7 ТВ готов; A1 `PASS` (30 мин без рестартов), у `tv-07` — 19 серий Barboskiny |
| 9–10 | Замеры и негативные тесты выполнены частично (7 ТВ); шаг 10 — PARTIAL |
| 9/9 | Не закрыта: `tv-03`/`tv-04` учтены как «отложено» |

`[ПИЛОТ]` и `[ИЗМЕРЕНИЕ]` заполнены для 7 активных ТВ; `[СВЕРКА 9 ТВ]` не проводилась.

## Предпосылки на ПК (проверить/установить человеком)

| Компонент | Ожидаемое | Статус (2026-11-27) |
| --- | --- | --- |
| Python 3.12.10 + `pyyaml`, `psutil` | `C:\tv-fleet\runtime\python\python.exe` | **установлен** |
| adb | `C:\tv-fleet\bin\adb\adb.exe` (37.0.1) | найден |
| scrcpy | `C:\tv-fleet\bin\scrcpy\scrcpy.exe` (5.0.1) | **установлен** |
| NSSM | `C:\tv-fleet\nssm.exe` (2.24-101-g897c7ad) | **установлен** |
| VLC.apk | `tools\VLC.apk`, версия 3.7.2 (`versionCode=13070205`), SHA256 в `tools\README.md` | **установлен на 7 активных ТВ** |
| ffmpeg/ffprobe | `C:\tv-fleet\bin\ffmpeg\ffmpeg.exe`, `ffprobe.exe` | **установлены (2026-11-27)** |

Проверка каркаса после установки Python:

```bat
python -m py_compile tv_fleet.py
python -c "import yaml,psutil; yaml.safe_load(open('fleet.yaml',encoding='utf-8'))"
python tv_fleet.py status
```

## Два контура

| Контур | Запуск | Где | scrcpy |
| --- | --- | --- | --- |
| `python tv_fleet.py loop` (служба NSSM) | `install_service.cmd` | session 0, headless | **нет** |
| `viewer.cmd` | Task Scheduler «At logon» или вручную | сессия пользователя | да, 7 окон |
| `view-tv-XX.cmd` / `view-one.cmd tv-XX` | вручную | сессия пользователя | да, 1 окно |

Совмещать их в одном процессе нельзя (R18).

## Порядок дальнейших действий

1. Компоненты таблицы выше уже установлены; проверить их в свежем терминале.
2. Шаг 0: ADB bootstrap, `config\inventory.csv`, бэкап, таблица отката в `smb-share.md`.
3. Per device заполнить `mac`, `ip`, `transport_serial` в `fleet.yaml`.
4. Шаг 1: SMB-шара read-only, DHCP, тестовый плейлист (сейчас один ролик
   `tv-XX-02.mp4`; на шаге 3 нужно вернуть два и более файла).
5. Шаг 2: пилот на tv-01 → записать `vlc.activity`, вариант путей M3U
   (относительный **или** абсолютный `smb://` — поддерживаются оба), режим
   повтора VLC, `docs\pilot-results.md`.
6. Только после `PASS` — контент (шаг 3), тиражирование (9) и приёмка (10).

Секреты в репозиторий не попадают — см. `config\secret-storage.md`.
