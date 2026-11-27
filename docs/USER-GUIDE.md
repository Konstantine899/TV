# Руководство пользователя tv-fleet

Полная инструкция по установке, настройке и ежедневной эксплуатации парка из
9 Android TV. Проект реализован по плану rev 4
(`wiki/TV/00-tv-fleet-implementation-plan.md`).

> **Важно.** Проект создан до появления доступа к телевизорам. По состоянию на
> 2026-11-27 подтверждены 7 активных ТВ; tv-03/tv-04 — «отложено» (unconfigured,
> без MAC). Пилоты 2.3/2.4 PASS для 7 ТВ; приёмка 9/9 не закрыта.

---

## 1. Что делает приложение

Есть **два независимых контура** — их нельзя совмещать в одном процессе (R18):

| Контур | Что делает | Где запускается | scrcpy |
| --- | --- | --- | --- |
| **Управление** (`tv_fleet.py loop`, служба `tv-fleet`) | ADB-цикл + проверка/запуск VLC на каждом ТВ, запись `state.json`, логи, тревоги | Служба NSSM, сессия 0, headless | **никогда** |
| **Витрина** (`viewer.cmd`) | 7 окон scrcpy для активных ТВ | Сессия пользователя / Task Scheduler «At logon» | да, 7 процессов |

`tv_fleet.py` — единственный контроллер. Он не показывает видео, а только
управляет воспроизведением и следит за состоянием устройств.

---

## 2. Установленные компоненты

| Компонент | Версия | Путь | Статус |
| --- | --- | --- | --- |
| Python | 3.12.10 | `C:\tv-fleet\runtime\python\python.exe` | ✅ установлен |
| PyYAML | 6.0.4 | в Python | ✅ |
| psutil | 7.2.2 | в Python | ✅ |
| adb | 37.0.1 | `C:\tv-fleet\bin\adb\adb.exe` | ✅ найден |
| scrcpy | 5.0.1 | `C:\tv-fleet\bin\scrcpy\scrcpy.exe` | ✅ установлен |
| ffmpeg/ffprobe | 9.1 | `C:\tv-fleet\bin\ffmpeg\` | ✅ установлены 2026-11-27 |
| NSSM | 2.24-101-g897c7ad | `C:\tv-fleet\nssm.exe` | ✅ установлен |
| VLC.apk | 3.7.2 (versionCode 13070205) | `C:\tv-fleet\tools\VLC.apk` | ✅ установлен на 7 активных ТВ |

Если нужно переустановить:

```powershell
winget install --id Python.Python.3.12 --source winget
& "C:\tv-fleet\runtime\python\python.exe" -m pip install --target C:\tv-fleet\vendor -r C:\tv-fleet\requirements.txt
winget install --id Genymobile.scrcpy --version 5.0.1 --source winget
winget install --id NSSM.NSSM --source winget
```

> В текущем терминале `python` может по-прежнему указывать на заглушку
> Microsoft Store. Откройте новое окно после установки или используйте полный
> путь к `python.exe`, как во всех командах ниже.

---

## 3. Настройка `fleet.yaml`

Это единственный источник истины (SSOT). Файл: `C:\tv-fleet\fleet.yaml`.

### 3.1 Разделы

| Поле | Что задаёт | Что сделать перед запуском |
| --- | --- | --- |
| `paths.adb` | путь к `adb.exe` | уже `C:\tv-fleet\bin\adb\adb.exe` |
| `paths.scrcpy` | путь к `scrcpy.exe` | уже `C:\tv-fleet\bin\scrcpy\scrcpy.exe` |
| `paths.vlc_apk` | APK для установки | уже `tools\VLC.apk` |
| `paths.content_root` | корень медиа | уже `content` |
| `reconcile_interval_seconds` | период цикла (сек) | 60 |
| `heartbeat_stale_intervals` | порог HEARTBEAT_STALE | 3 |
| `network.tv_subnet` | подсеть для поиска ТВ по ARP | проверить `192.168.1.` |
| `network.pc_ip` | IP ПК | `192.168.1.50` (подтверждено) |
| `smb.host` | хост шары | обычно = `pc_ip` |
| `smb.share` | имя шары | `tv-fleet` (из 1.5) |
| `smb.share_root` | префикс внутри шары | **пусто** для шары `C:\tv-fleet\content`; `content`, если шарите `C:\tv-fleet` целиком |
| `smb.username` | учётка только для чтения | не используется: guest read-only |
| `smb.credentials_mode` | `bookmark` / `guest` / `uri` | `guest`, пароль не задаётся |
| `smb.mime_type` | MIME для M3U | `video/x-mpegurl` (пилот 2.3a: `audio/x-mpegurl` уводил в аудио-режим без видео) |
| `vlc.package` | пакет VLC | `org.videolan.vlc` |
| `vlc.activity` | активность для `am start -n` | `org.videolan.vlc/.StartActivity` (снято с ТВ) |
| `vlc.stall_cycles` | циклы простоя до рестарта | 3 |
| `viewer.*` | параметры окон scrcpy | 854x480 / 12 fps / 6M |

### 3.2 Устройства

В `devices:` 9 записей с ID `tv-01` … `tv-09`. Для 7 активных MAC/IP/serial заполнены, `content.mode: playlist`; tv-03/tv-04 — «отложено» (unconfigured, без MAC), `single`. Расписание 08:00–23:00, `timezone: null`. Изначальный каркас ниже:

- `mac` — MAC (у `tv-01` уже заявлен `90:e4:68:97:90:db`, требует подтверждения);
- `ip` и `transport_serial` — например `192.168.1.51` и `192.168.1.51:5555`
  (план: tv-01 `.51` — пилот, tv-02…tv-09 `.52`…`.59`; `.50` прочий/резерв);
- `content.path` — **индивидуальный** каталог (`tv-01` … `tv-09`), не глобальный;
- `content.mode` — `single` (одно видео, повтор «одного» в VLC) или `playlist`
  (весь `playlist.m3u`, повтор «всего» в VLC). По умолчанию `single`;
- `schedule.start` / `stop` — время работы (поддерживается ночной интервал);
- `schedule.on_conflict: keep_manual` — не перезаписывать ручное управление.

Проверка после правки:

```cmd
cd /d C:\tv-fleet
"C:\tv-fleet\runtime\python\python.exe" -c "import yaml; c=yaml.safe_load(open('fleet.yaml',encoding='utf-8')); print(len(c['devices']))"
```

Должно напечатать `9`.

---

## 4. Подготовка контента

```
C:\tv-fleet\content\
├── tv-01\
│   ├── playlist.m3u
│   └── media\tv-01-01.mp4, tv-01-02.mp4, ...
├── tv-02\
...
└── tv-09\
```

- `playlist.m3u` — шаблон с **относительными** путями `media\tv-XX-01.mp4`;
  рядом в комментариях приведён абсолютный вариант `smb://…`. Контроллер
  поддерживает оба. Финальный формат фиксируется пилотом **2.3a-ter**.

### 4.1 Повтор воспроизведения (решение пользователя)

VLC for Android не принимает повтор через `am start`, поэтому режим повтора
**настраивается вручную в UI VLC на каждом ТВ один раз**:

| `content.mode` | Что открывает контроллер | Повтор в UI VLC |
|---|---|---|
| `single` | первый медиафайл из M3U | «повтор одного» — видео крутится целый день |
| `playlist` | сам `playlist.m3u` | «повтор всего плейлиста» — крутится весь список |

Настройка сохраняется в preferences VLC и не сбрасывается при `am force-stop`
(проверить на пилоте 2.3). Смена контента делается правкой `playlist.m3u` —
контроллер применит её в течение `reconcile_interval_seconds`.
- Видео: H.264 8-bit, 720p, битрейт 1–1.5 Мбит/с (R5/R6). HEVC и >1280×720
  перекодировать.
- В плейлисте должно быть **минимум два файла** (для проверки повтора).
- Секретов в контенте и плейлистах нет.

---

## 5. Ежедневная работа

### 5.1 Запуск (один раз после настройки)

**Шаг А. Служба управления** (уже выполнена 2026-11-24: служба зарегистрирована
и запущена, `Start = SERVICE_AUTO_START`). Повторная регистрация не нужна:

```cmd
net start tv-fleet
C:\Windows\System32\sc.exe query tv-fleet
```

Если службу нужно перерегистрировать, из PowerShell/cmd **от имени
администратора** выполни `install_service.cmd`. Подробный чек-лист —
`docs\service-start-checklist.md`.

**Шаг Б. Витрина** — в обычной пользовательской сессии:

```cmd
cd /d C:\tv-fleet
viewer.cmd
```

Откроются окна только для доступных ТВ (сейчас 7: TV-01/02/05/06/07/08/09).
Для автозапуска — Task Scheduler,
триггер «At logon», действие `C:\tv-fleet\viewer.cmd`.

**Один телевизор.** Чтобы открыть только одно окно, используйте обёртку
`view-tv-XX.cmd` (например, `view-tv-01.cmd`) или универсальный скрипт:

```cmd
cd /d C:\tv-fleet
view-one.cmd tv-01
view-one.cmd tv-05 192.168.1.55:5555
```

Serial можно передать вторым аргументом; если его нет, скрипт берёт его из
`tv_fleet.py viewer-spec`. Флаги те же, что у витрины: `--no-audio`,
`854x480@12`, 6 Мбит/с, без `--no-control` и без `--stay-awake`. Повторный
запуск не создаёт второе окно: PID хранится в `logs\tv-XX.pid`.

### 5.1.1 Сон ТВ только вручную

Все таймеры автовыключения сняты скриптом `tools\disable-standby.ps1`:
`no_action_standby=0`, `screen_off_timeout=2147483647`,
`screensaver_enabled=0`, `sleep_timeout=2147483647`,
`stay_on_while_plugged_in=7`, `cvte_tv_timer_power_off_timer_values=0`.

**ВНИМАНИЕ (2026-11-25):** `Alt+P` в scrcpy — это **POWER**, а не только
гашение экрана. На tv-01 он переключил `mScreenState` ON→OFF→ON без потери
сети, но на tv-02 тот же жест увёл ТВ в полный standby: Ethernet и ADB
пропали, окно scrcpy закрылось. Дистанционно вывести ТВ из такого standby
нельзя — нужна физическая кнопка/пульт. `Alt+O` («screen off, keep
mirroring») на прошивке CVTE при проверке на tv-01 не сработал.

Поэтому **не используйте `Alt+P` для сна**, если нужно сохранить удалённый
доступ. Таймеры автовыключения сняты, ТВ будет работать постоянно. Если
экран всё же выключен физически и окно scrcpy пропало:

1. Физически включите ТВ пультом/кнопкой, дождитесь сети (~20–30 с).
2. `adb connect 192.168.1.XX:5555` и проверьте `adb devices` → `device`.
3. Перезапустите окно: `C:\tv-fleet\view-tv-XX.cmd` (устаревший PID-файл
   не мешает — скрипт проверяет, жив ли процесс).
4. Если VLC остановился: `python tv_fleet.py reset-device tv-XX`, затем
   `python tv_fleet.py once`.

Автоматического ухода в сон больше нет: ни `loop`, ни scrcpy не отправляют
POWER сами, а флаги `--stay-awake` / `--keep-active` планом запрещены.

### 5.2 Проверка состояния в любой момент

```cmd
cd /d C:\tv-fleet
"C:\tv-fleet\runtime\python\python.exe" tv_fleet.py status
```

`status` печатает сводку по 9 устройствам: состояние ADB, PID VLC, текущий
`now_playing`, тревоги и время последнего цикла.

### 5.3 Остановка

```cmd
net stop tv-fleet
taskkill /IM scrcpy.exe /F
```

Полное удаление службы:

```cmd
cd /d C:\tv-fleet
uninstall_service.cmd
```

Медиа и SMB-шара при этом не трогаются.

---

## 6. Команды контроллера

```
python tv_fleet.py [--config FILE] [--state FILE] <команда>
```

| Команда | Назначение |
| --- | --- |
| `status` | Вывести текущее состояние парка (только чтение) |
| `once` | Выполнить один полный цикл согласования и выйти |
| `loop` | Непрерывный цикл — используется службой NSSM |
| `viewer-spec` | Напечатать `device_id;serial` для всех ТВ; используется `viewer.cmd` |
| `reset-device <tv-XX>` | Обнулить состояние одного устройства в `state.json` (под блокировкой) |

Типичное использование `once` — ручная проверка после изменения конфига,
не дожидаясь очередного цикла.

`state.json` запрещено редактировать руками: во время работы сервиса это
приводит к потере правок. Для восстановления используй `reset-device`, затем
`once`. Подробнее — `docs/STATE-MODEL.md`.

---

## 7. Логи и состояние

| Файл | Содержимое |
| --- | --- |
| `C:\tv-fleet\fleet.log` | Основной лог; WARN-события дублируются в алерты |
| `C:\tv-fleet\alerts.log` | Только тревоги, ротируется последним |
| `C:\tv-fleet\state.json` | Атомарно перезаписываемое состояние; содержит `alerts[]` |
| `C:\tv-fleet\logs\service-stdout.log` | Вывод службы NSSM |
| `C:\tv-fleet\logs\service-stderr.log` | Ошибки службы NSSM |
| `C:\tv-fleet\logs\tv-XX.pid` | PID процесса scrcpy для каждой витрины |

Ротация: 10 МБ × 5 файлов. `content/`, `logs/`, `state.json` и `*.apk`
исключены из Git через `.gitignore`.

### Тревоги

Тревога пишется **и** в `fleet.log` как WARN, **и** в `state.json:alerts[]`.
Основные причины: `unauthorized` (особенно ≥2 ТВ → `MASS_REAUTH`), `offline`,
`flapping` (более 3 рестартов за 5 интервалов), простой VLC, расхождение IP/MAC.

При массовом re-auth автоматического обхода **нет** — нужно физически
подтвердить диалог на каждом ТВ (tv-01 → остальные), затем снять тревогу.

---

## 8. Типовые проблемы

| Признак | Что делать |
| --- | --- |
| Нет окон витрины при работающей службе | Это нормально: служба работает в сессии 0 headless. Запустите `viewer.cmd` |
| `unauthorized` | Подтвердить ADB-диалог на ТВ вручную; ≥2 ТВ — тревога `MASS_REAUTH` |
| VLC PID жив, но картинка стоит | Проверить шару с ПК, 1 рестарт; повтор — тревога |
| Плейлист не открывается | Проверить MIME `video/x-mpegurl`, абсолютный `smb://` без учётных данных,activity `org.videolan.vlc/.StartActivity` |
| scrcpy падает | Убедиться, что флаги не включают `--stay-awake` / `--keep-active` |
| ТВ ушёл в сон сам | Повторить `tools\disable-standby.ps1`: после сброса/прошивки вендорские таймеры возвращаются |
| Служба не Running | Проверить `nssm get tv-fleet Start` и `logs\service-stderr.log` |

Полный реестр R1–R24 — `docs\runbook.md`.

---

## 9. Безопасность

- **Никаких секретов** в `fleet.yaml`, логах, `state.json`, скриптах и Git.
- Если выбран `credentials_mode: uri`, пароль читается **только** из переменной
  окружения `TV_MEDIA_PASS` и маскируется в логах. Хранить её следует в
  Credential Manager / DPAPI или вручную заданной системной переменной — но не
  в `install_service.cmd` (`AppEnvironmentExtra`).
- SMBv1 держать **включённым** до `PASS` пилота 2.3; отключать только шагом 1.7.
- TCP 445 и 5555 — только в IoT-VLAN / отдельном SSID.
- При обнаружении секрета в логах или Git — немедленно ротировать
  (R7/R17/R21), см. `config\secret-storage.md`.

---

## 10. Откат

Строго в обратном порядке (10.4):

1. остановить и удалить службу (`uninstall_service.cmd`);
2. остановить витрину (`taskkill /IM scrcpy.exe /F`);
3. снять SMB-шару;
4. вернуть DHCP;
5. убрать закладку/повтор VLC;
6. вернуть timeout экрана;
7. выключить ADB-флаг на ТВ;
8. вернуть питание/autologon ПК;
9. удалить VLC.apk, если ставили;
10. медиа **оставить** на ПК.

Исходные значения до изменений — таблица отката в `config\smb-share.md`.

---

## 11. Куда смотреть дальше

| Документ | Содержание |
| --- | --- |
| `README.md` | Краткий статус проекта и структура |
| `docs\service-start-checklist.md` | Пошаговая регистрация и запуск службы |
| `docs\runbook.md` | Реестр рисков R1–R24 и действия при сбое |
| `docs\pilot-results.md` | Результаты пилотов 2.3 / 2.4 (пока PENDING) |
| `docs\measurements.md` | Замеры трафика и ресурсов (пока PENDING) |
| `docs\acceptance.md` | Критерии приёмки A1–A12, N1–N15 |
| `config\smb-share.md` | Шара, VLC.apk, таблица отката |
| `config\secret-storage.md` | Правила работы с секретом |
| `content\README.md` | Формат медиа и плейлистов |
| `tools\README.md` | Вспомогательные файлы |


### Если VLC не открывает ролик по SMB

Проверьте на ТВ: `Другое → Настройки → Доп. настройки → Расширенные` — флажок
**«Предпочитать SMB 1»** должен быть **снят** (на ПК SMB1 отключён). После
изменения перезапустите VLC и выполните `tv_fleet.py once`.

## Постоянная работа телевизоров

Если телевизоры уходят в standby или показывают заставку, запустите:

```
powershell -NoProfile -ExecutionPolicy Bypass -File C:\tv-fleet\tools\disable-standby.ps1
```

Скрипт применяется ко всем доступным ТВ из `viewer-spec` и выставляет:
`no_action_standby=0`, `screen_off_timeout=2147483647`, `screen_saver_time=0`,
`screensaver_enabled=0`, `screensaver_activate_on_sleep=0`,
`screensaver_activate_on_dock=0`, `sleep_timeout=2147483647`,
`stay_on_while_plugged_in=7`, `cvte_tv_timer_power_off_time_type_entry_values=0`,
`cvte_tv_timer_power_off_timer_values=0`.

Для одного ТВ: `... -File C:\tv-fleet\tools\disable-standby.ps1 -DeviceId tv-01`.

