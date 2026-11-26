# tv-fleet
> 2026-11-25: после переноса в одну директорию старые каталоги `C:\platform-tools`, `C:\scrcpy`, `C:\nssm` удалены. Использовать только пути внутри `C:\tv-fleet`.
 — парк из 9 Android TV

Каркас проекта по плану rev 4
(`D:\Dev\tools\DBObsidian\resume-app\wiki\TV\00-tv-fleet-implementation-plan.md`),
шаг 4. Создано **до** появления доступа к телевизорам: все данные, которые
можно получить только с ТВ, остаются `PENDING`/`null` и не выдуманы.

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

## Что НЕ сделано и почему

| Шаг | Причина |
| --- | --- |
| 0.0–0.2 | нужен физический доступ к 9 ТВ (ADB bootstrap, инвентарь, бэкап роутера) |
| 1.6–1.8 | проверка шары/канала с tv-01 |
| 2 | весь пилот: SMB, сон, кодеки, activity VLC, вариант путей M3U |
| 3 (финал) | зависит от `PASS` 2.3/2.4 и выбора 2.3a-ter; файлы_media нет |
| 9–10 | замер трафика/ресурсов, негативные тесты N1–N15, приёмка, откат |

Ни один `[ПИЛОТ]`, `[СВЕРКА 9 ТВ]` или `[ИЗМЕРЕНИЕ]` показатель не заполнен
заранее.

## Предпосылки на ПК (проверить/установить человеком)

| Компонент | Ожидаемое | Статус (2026-11-23) |
| --- | --- | --- |
| Python 3.12.10 + `pyyaml`, `psutil` | `C:\tv-fleet\runtime\python\python.exe` | **установлен** |
| adb | `C:\tv-fleet\bin\adb\adb.exe` (37.0.1) | найден |
| scrcpy | `C:\tv-fleet\bin\scrcpy\scrcpy.exe` (5.0.1) | **установлен** |
| NSSM | `C:\tv-fleet\nssm.exe` (2.24-101-g897c7ad) | **установлен** |
| VLC.apk | `tools\VLC.apk`, SHA256 в `config\smb-share.md` | **положен** |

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
| `viewer.cmd` | Task Scheduler «At logon» или вручную | сессия пользователя | да, 9 окон |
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
