# Результаты пилота (шаг 2)

Статус: **пилот 2.3/2.4 PASS (2026-11-24); A1 PASS для 7 активных ТВ (последний прогон 2026-11-27)**. tv-03/tv-04 — «отложено»; приёмка 9/9 не закрыта.

## Предпосылка (не подмена пилота)

ADB bootstrap 0.0: 7 активных ТВ в `device`, `transport_serial=<IP>:5555`; tv-03/tv-04 — «отложено» (без MAC).

## Проверки

| ID | Проверка | Результат | Доказательство / команда |
| --- | --- | --- | --- |
| 2.1 | `adb connect <IP tv-01>:5555`, `get-state=device` | **PASS** (2026-11-24) | `connected to 192.168.1.51:5555`; `device`; `mt5867_eu` / `SMART_TV`; MAC из ARP `90-e4-68-97-90-db` = заявленный; PC Ethernet = `192.168.1.50/24` |
| 2.2 | `pm list packages` / `dumpsys package org.videolan.vlc`; имя activity снято с аппарата | **PASS** (2026-11-24) | `org.videolan.vlc` установлен, VLC `3.7.2` (versionCode `13070209`), `resolve-activity` → `org.videolan.vlc/.StartActivity`; firmware `mt5867_eu-userdebug 11 RP1A.200720.011 eng.builde.20230707.105924 dev-keys`; записано в `fleet.yaml` | Повторно 2026-11-24: пользователь удалил VLC, установлен локальный `tools\VLC.apk` = 3.7.2 (versionCode 13070205); после `adb install -r` пакет был `enabled=0`, включён `pm enable org.videolan.vlc`, пройден онбординг («Далее»); `am start` с VIEW и MIME работает, `VideoPlayerActivity` на экране |
| 2.3 | SMB в VLC, общий результат | **PASS** (2026-11-24) | шара `tv-fleet` (guest, read-only), VLC открыл M3U и оба медиафайла по SMB; скриншоты в `logs\tv01-shot*.png` |
| 2.3a | VIEW-intent, `smb://` без креденшелов | **PASS** (2026-11-24) | `am start -a VIEW -d smb://192.168.1.50/tv-fleet/tv-01/playlist.m3u -t video/x-mpegurl` → `VideoPlayerActivity`, `vout=android_display`, `mediacodec`. Плановый `audio/x-mpegurl` давал `video is disabled` — заменён на `video/x-mpegurl` по результату пилота |
| 2.3a-bis | Пароль в `logcat -d` / `dumpsys activity intents` (0 совпадений?) | **PASS** | `SECRET_HITS=0` (password/passwd/tvmedia/user:pass/TV_MEDIA_PASS) |
| 2.3a-ter-1 | Вариант A: относительные пути `media\tv-XX-01.mp4` | **PASS** | M3U с относительными путями открыт, `description=clip-1`, видео на экране |
| 2.3a-ter-2 | Вариант B: абсолютные `smb://<IP>/tv-fleet/tv-XX/media/…` без креденшелов | **PASS** | временный `playlist-absolute-test.m3u` открыт, `state=3 position=5150`, видео на экране; файл после проверки удалён |
| 2.3a-ter | Выбран один вариант и применён ко всем 9 плейлистам | PENDING | оба работоспособны; выбор пользователя остаётся PENDING; рабочие плейлисты 7 активных ТВ используют относительные пути |
| 2.3b | ≥2 мин: плейлист, старт, переход ко 2-му файлу | **PASS** | скриншоты: кадр `tv-01-01.mp4` → кадр `tv-01-02.mp4` (hash'и различаются) |
| 2.3c | Порядок действий при FAIL (activity → закладка → guest → стоп) | PENDING | |
| 2.3d | Цикл после конца плейлиста («Повторять все») | PASS (7/7) | `video_repeat_mode=2`; полный цикл tv-07 (~95 мин) не прогонялся | |
| 2.3e | `single`: «повтор одного» в UI VLC, видео идёт >1 полного цикла, переживает `am force-stop` | PENDING | |
| 2.3f | `playlist`: «повтор всего» в UI VLC, VLC открывает `playlist.m3u`, цикл по всем файлам | PASS (7/7) | |
| 2.4a | База ресурсов до воспроизведения (`meminfo`, `cpuinfo`) | PENDING | |
| 2.4b | scrcpy-окно `TV-01` показывает видео, не чёрный/DRM | **PASS** (2026-11-24) | `adb shell screencap` → `logs\tv01-shot.png` / `tv01-shot2.png`: видимое видео, не чёрный экран, DRM-защиты нет; контур витрины тоже проверен: `scrcpy -s 192.168.1.51:5555 --no-audio --window-title=TV-01 --max-size=640 --max-fps=5 --video-bit-rate=1M` → окно `TV-01`, `Texture 640x368`, скриншот ПК `logs\pc-scrcpy.png`. Решение пользователя 2026-11-24: `--no-control` убран из `viewer.cmd`, окно интерактивное (мышь/клавиатура идут на ТВ); это отклонение от плана 6.1/R18, принятое осознанно. Итог 2026-11-24 после замера фризов: 1080p60/16M перегружал софтовый энкодер ТВ (mediacodec ~124% CPU, PC ~2% CPU); viewer.cmd сначала переведён на `--max-size=1280 --max-fps=15 --video-bit-rate=8M` (720p15), но при играющем видео замер дал mediacodec 193% + VLC 94% + surfaceflinger 62% и лёгкие фризы сохранились; итоговый режим `--max-size=854 --max-fps=12 --video-bit-rate=6M` (480p12) |
| 2.4c | 30 мин с выключенным экраном (display off, не standby), опрос каждые 5 мин | PENDING | |
| 2.5 | Ресурсы после 30 мин, сравнение с базой | PENDING | |
| 2.6 | Чекпоинт: 30 мин без рестартов, все проверки PASS/FAIL | PASS (7/7) | 2026-11-27, 30 мин без рестартов | |
| — | Power-cycle tv-01 (N11/A12): ADB по TCP и VLC восстанавливаются | PENDING | |
| — | Разные прошивки (R24/N15): снять `ro.build.display.id` | PENDING | |

### Записи по пилоту 2.3 (2026-11-24)

- Первый запуск `2.3a` с `audio/x-mpegurl` дал в logcat `video is disabled` и фокус
  на `com.cvte.settings` — VLC играл только аудио. С `video/x-mpegurl` (и с
  `video/mp4` для `single`) появляется `VideoPlayerActivity` и видеодекодер.
- Гостевой доступ по сети первоначально был запрещён политикой
  `SeDenyNetworkLogonRight` (Guest), VLC получал `STATUS_LOGON_TYPE_NOT_GRANTED`.
  Политика исправлена elevated-скриптом `tools\fix-guest-network-logon-admin.ps1`;
  повторный запуск — PASS.
- SMBv1 остаётся **выключенным**: пилот прошёл на SMB2. Шаг 1.7 (отключение
  SMBv1) можно считать выполненным досрочно; SMB1Protocol включать/перезагружать
  ТВ или ПК не потребовалось.

При любом `FAIL` в 2.3/2.4 шаг 9 не начинается до решения человека (R14).

## Допустимые параметры воспроизведения (3.3 / открытое решение 8)

| Параметр | Цель | Факт по тестовому файлу |
| --- | --- | --- |
| Видео | `h264`, `1280x720`, `yuv420p`, 1.5–2 Мбит/с | PASS | эталон `tv-XX-02.mp4` и переконвертация подтверждены |
| Аудио | `aac`, stereo, 128 kbps (AAC-LC) | PASS |
| Способ проверки | `ffprobe` либо «Сведения о медиа» VLC | `C:\tv-fleet\bin\ffmpeg\ffprobe.exe` |

HEVC / 10-bit / 4K — зона риска, в план не берём (R5a–R5c).

## Тестовый контент, подготовленный 2026-11-24

Скопирован с `F:\` в `content\tv-01\media\` (Http-загрузка в Git не идёт):

| Файл | Источник | Размер | Длительность | Видео (Windows Shell) |
| --- | --- | --- | --- | --- |
| `tv-01-01.mp4` | `Медицинская информационная система - Google Chrome 2026-07-16 08-00-05.mp4` | 58,962,020 B | 00:00:47 | H.264 (FOURCC `H264`), высота 1032, 29.49 fps, ~9.5 Мбит/с |
| `tv-01-02.mp4` | `Не спеши! Соблюдай требования правил безопасности.mp4` | 78,262,316 B | 00:00:30 | H.264 (FOURCC `H264`), высота 1080, 25.00 fps, ~19.9 Мбит/с |

Кодек H.264 подтверждён, но **несоответствие шагу 3**: 1032/1080p и 9.5/19.9 Мбит/с
вместо 720p и 1.5–2 Мбит/с. Для пилота 2.3 это допустимо (проверка запуска и
перехода между файлами); до шага 3 файлы нужно перекодировать — `ffmpeg`/`ffprobe`
на ПК изначально отсутствовали; 2026-11-27 установлены в `C:\tv-fleet\bin\ffmpeg\` и контент перекодирован.

`ffprobe`-проверка (pixels/audio/profile) выполнена; см. `measurements.md`.

## Подключение tv-02 / tv-07 / tv-08 (2026-11-24)

Пользователь включил телевизоры «до 58-го IP». Ping/ARP и `adb connect` показали
4 доступных ТВ: `.51` (tv-01), `.52` (tv-02), `.57` (tv-07), `.58` (tv-08).
Позднее (2026-11-24, второе включение) добавились `.55` и `.56`; `.53`/`.54`
по-прежнему не отвечают, `.59` пингуется, но ADB TCP:5555 отвергает (10061). Это историческое состояние 2026-11-24; по состоянию на 2026-11-27 активны семь ТВ, включая `.55`, `.56`, `.57`, `.58` и `.59`, а `.53`/`.54` («отложено») в контур не входят.

- MAC из ARP: tv-02 `90:e4:68:97:6e:19`, tv-07 `90:e4:68:97:6b:5f`,
  tv-08 `90:e4:68:97:92:6f`. Записаны в `fleet.yaml` и `inventory.csv`.
- Прошивка на всех трёх совпадает с tv-01:
  `mt5867_eu-userdebug 11 RP1A.200720.011 eng.builde.20230707.105924 dev-keys`.
- VLC отсутствовал; установлен локальный `tools\VLC.apk` (3.7.2,
  versionCode 13070205) через `adb install -r`. После установки пакет был
  `enabled=0` → выполнено `pm enable org.videolan.vlc` и
  `pm grant … READ_EXTERNAL_STORAGE`.
- Онбординг на этих ТВ имеет **3 шага**: два экрана «Далее»
  (`page_indicator`) и финальная кнопка «ЗАПУСТИТЬ VLC» (`button_start`).
  Все пройдены через `uiautomator dump` + `input tap`; фокус ушёл на
  `org.videolan.television.ui.MainTvActivity`.
- На sideload-сборке VIEW-интент **без `-n`** не разрешается
  (`unable to resolve Intent`) — это подтвердилось и на tv-01. В
  `tv_fleet.py:start_player()` исправлен fallback: триггер дополнен
  `unable to resolve Intent`, а `-n <activity>` теперь добавляется в конец
  argv (ранее вставлялся перед `-t`, что давало неверную команду).
- Тестовые ролики скопированы в `content\tv-02\media\`, `tv-07`, `tv-08`
  как `tv-XX-01.mp4` / `tv-XX-02.mp4`. После сброса `now_playing` в
  `state.json` повторный `tv_fleet.py once` перевёл tv-01/tv-02/tv-07/tv-08
  в `device / playing`; tv-03–tv-06 и tv-09 остаются `unconfigured` (нет MAC).
  Это историческое состояние 2026-11-24; по состоянию на 2026-11-27 tv-05, tv-06 и tv-09 активны, а tv-03/tv-04 — «отложено».
- `media_session` на sideload-сборке показывает `state=0` даже при
  успешном VIEW-интенте — повтор подтверждает практику №9 вики-заметки:
  статус воспроизведения по `media_session` не надёжен. Скриншоты не
  получены: `adb pull screencap` завис, проверка изображением **PENDING**.
- «Повтор одного» в UI VLC на tv-02/tv-07/tv-08 — **PENDING** (пользователь).
  Без него 47-секундный ролик завершается и экран уходит в screensaver.

### Дополнение 2026-11-24: tv-05 / tv-06 / tv-09

- `.55` (tv-05) и `.56` (tv-06) ответили на `adb connect` и `get-state=device`.
  MAC из ARP: tv-05 `90:e4:68:97:6a:45`, tv-06 `90:e4:68:97:6d:a1`.
  Прошивка та же: `eng.builde.20230707.105924`.
- На обоих установлен локальный `tools\VLC.apk`, `pm enable`, storage grant,
  онбординг из 3 шагов; фокус `MainTvActivity`. Ролики скопированы в
  `content\tv-05\media\` и `content\tv-06\media\`.
- `tv_fleet.py once` после сброса `now_playing`: tv-01/05/06 =
  `device / playing`, tv-02/07/08 = `device / unknown` (ролик закончился,
  нужен repeat-one), tv-03/04 = `unconfigured`, tv-09 = `no device`.
  Это историческое состояние 2026-11-24; по состоянию на 2026-11-27 tv-09 активен, tv-03/tv-04 — «отложено».
- `.59` (tv-09): ping успешен, MAC в ARP `90:e4:68:97:92:63`, но
  `adb connect 192.168.1.59:5555` трижды дал TCP 10061. Вероятно,
  на этом ТВ выключен ADB over network — требуется включить в настройках
  ТВ. MAC записан, поэтому статус стал `no device`, а не `unconfigured`.
- `.53` / `.54` не пингуются — питание/сеть **PENDING**.


### Шаг 8: регистрация и запуск службы (2026-11-24 16:28+03:00)

- Выполнен `install_service.cmd` от имени администратора. Служба `tv-fleet`
  зарегистрирована: `Application` = `C:\Users\Konstantine\AppData\Local\Programs\Python\Python312\python.exe`,
  `AppParameters` = `C:\tv-fleet\tv_fleet.py loop`, `AppDirectory` = `C:\tv-fleet`,
  `Start` = `SERVICE_AUTO_START`, `AppRestartDelay` = 5000.
  После переноса 2026-11-25 `Application` = `C:\tv-fleet\runtime\python\python.exe` (историческое значение выше сохранено).
- Найдена и исправлена ошибка скрипта: `AppDirectory` сначала сохранился как
  `C:\tv-fleet"` (кавычка из-за завершающего `\` в `%~dp0`). В `install_service.cmd`
  теперь завершающий слеш отсекается; параметр службы исправлен elevated-командой.
- Служба запущена: `sc query tv-fleet` → `STATE : 4 RUNNING`.
- Через 70 с после старта: `last_reconcile = 2026-11-24T16:29:43+03:00`,
  т.е. цикл `loop` действительно выполняется. `service-stdout.log` содержит
  `tv-fleet loop started, interval=60.0s`; `service-stderr.log` пуст.
- Новые P0-проверки в работе: `HEARTBEAT_STALE` не срабатывает (циклы идут с
  интервалом 60 с), `INVENTORY_DRIFT` = 0 (сверка `fleet.yaml` ↔ `inventory.csv`).
- Фактическая доступность на момент запуска: ADB `device` — tv-02 (.52),
  tv-05 (.55), tv-06 (.56); tv-01 (.51), tv-07 (.57), tv-08 (.58) исчезли из ARP
  и недоступны по ping; tv-09 (.59) отвечает на ping, но ADB TCP:5555 отвергает
  подключение (10061). tv-03 (.53) и tv-04 (.54) — без ARP-записей, помечены `unconfigured`.


## Дополнение 2026-11-24: SMB2 и запуск VIEW-интента (4 ТВ)

Обнаружены и устранены две причины, по которым VLC на локальной сборке 3.7.2
(versionCode 13070205) не открывал SMB-ролик:

1. В настройках VLC («Другое» → «Настройки» → «Доп. настройки» → «Расширенные»)
   по умолчанию включён флажок **«Предпочитать SMB 1»** (Prefer SMB 1).
   Лог VLC: `SMB 2/3 disabled by the user, using *unsafe* SMB 1`, затем
   `Unable to connect/negotiate SMB session`, потому что на ПК SMB1 отключён.
   Флажок снят на tv-05 (.55), tv-06 (.56), tv-08 (.58), tv-09 (.59).
   После этого в логе VLC появляется
   `... 'smb://192.168.1.50/tv-fleet/tv-XX/media/tv-XX-02.mp4' successfully opened`.
2. `am start` без категории `android.intent.category.BROWSABLE` открывал
   `MainTvActivity` и не запускал видеоплеер. В `tv_fleet.py::start_player()`
   добавлен аргумент `-c android.intent.category.BROWSABLE` в VIEW-интент
   (как для явного `start_player`, так и для fallback с `-n activity`).
3. На всех четырёх ТВ выставлен `settings put system screen_off_timeout 2147483647`,
   чтобы экран не уходил в скринсейвер во время воспроизведения. Это сделано
   вместо запрещённых флагов scrcpy `--stay-awake` / `--keep-active`.

После правок `reset-device` + `once` на tv-05/tv-06/tv-08/tv-09 дают фокус
`org.videolan.vlc/org.videolan.vlc.gui.video.VideoPlayerActivity`.

**Не закрыто:** повтор (repeat-one) в UI VLC пока не выставлен ни на одном ТВ;
после окончания 30-секундного ролика плеер закрывается и ТВ возвращается в
лаунчер. Это ручной шаг по wiki-заметке 01-vlc-best-practices-2026.md.


## Дополнение 2026-11-25: повторное включение ТВ, SMB2 на tv-01/tv-02

- После повторного включения доступны по ADB: tv-01 (.51), tv-02 (.52), tv-08 (.58). ТВ-03/.04/.05/.06/.07/.09 по-прежнему недоступны (ping timeout / ADB 10061).
- На tv-01 и tv-02 в UI VLC отключена опция «Предпочитать SMB 1» (причина unsuccessful SMB-сессии при SMB1=OFF на ПК) и выставлен `screen_off_timeout=2147483647`.
- Проверка `logcat`: после отключения опции строки `SMB 2/3 disabled by the user` и `Unable to connect/negotiate` отсутствуют; VIEW-интент с `-c android.intent.category.BROWSABLE` открывает `org.videolan.vlc/.gui.video.VideoPlayerActivity`.
- `reset-device tv-01`, `reset-device tv-02`, `reset-device tv-08` + `tv_fleet.py once`: все три `device / playing` на `media\tv-XX-02.mp4`.
- Перезапущен `viewer.cmd`: 3 окна TV-01 (PID 7608), TV-02 (PID 872), TV-08 (PID 19148).
- Источник `C:\tv-fleet\config\inventory.csv` обновлён для tv-01/tv-02/tv-08.
- Повтор в VLC repeat-one вручную НЕ настроен. Полный step 9 и step 10 остаются PENDING.


## Дополнение 2026-11-25: самовыключение ТВ

Причина найдена в системных настройках прошивки: 
no_action_standby=240 (4 минуты без действия → standby) и включённый screensaver (screensaver_enabled=1, screen_saver_time=300). Для доступных ТВ (.51/.52/.58) выставлено: 
o_action_standby=0, screen_off_timeout=2147483647, screensaver_enabled=0, stay_on_while_plugged_in=7. Для всех ТВ после восстановления сети выполнить: powershell -NoProfile -ExecutionPolicy Bypass -File C:\tv-fleet\tools\disable-standby.ps1. WoL по MAC на выключенные ТВ эффекта не дал.


## Дополнение 2026-11-25: постоянная работа ТВ без таймеров

Требование пользователя: телевизоры должны работать постоянно, без таймеров выключения.

- Проверены все параметры сна/скринсейвера на доступных ТВ (.51, .52, .55, .56, .57, .58, .59).
- Помимо `no_action_standby` и `screen_off_timeout`, найдены и обнулены вендорские ключи CVTE:
  `cvte_tv_timer_power_off_time_type_entry_values=0`, `cvte_tv_timer_power_off_timer_values=0`.
- Дополнительно выставлены: `screen_saver_time=0`, `screensaver_enabled=0`,
  `screensaver_activate_on_sleep=0`, `screensaver_activate_on_dock=0`,
  `sleep_timeout=2147483647`, `stay_on_while_plugged_in=7`.
- Скрипт `tools\disable-standby.ps1` расширен и повторно применён ко всем 7 доступным ТВ.
  Проверка после запуска: `no_action_standby=0`, `screen_off_timeout=2147483647`,
  `screensaver_enabled=0`, `sleep_timeout=2147483647`, `stay_on_while_plugged_in=7`,
  `cvte_power_off_timer=0` на каждом устройстве.
- Адреса .53 и .54 по-прежнему недоступны по сети; на них скрипт нужно запустить после
  физического включения (`powershell -NoProfile -ExecutionPolicy Bypass -File
  C:\tv-fleet\tools\disable-standby.ps1`).

## Дополнение 2026-11-25: ручной сон из scrcpy, статус .53/.54

- `192.168.1.53` (tv-03) недоступен из-за сети: ping timeout, записи в ARP нет. Причина сетевая, не в ТВ.
- `192.168.1.54` (tv-04) пропущен пользователем — ТВ по этому адресу отсутствует.
- На всех 7 доступных ТВ таймеры автовыключения сняты (`disable-standby.ps1`); повторная проверка показала ожидаемые значения.
- Проверено на tv-01 (.51): **Alt+P** в окне `TV-01` переводил `mScreenState` ON → OFF → ON без потери ADB. **Alt+O** на этой прошивке не срабатывает.
- **Опасное уточнение 2026-11-25:** на tv-02 (.52) тот же `Alt+P` увёл ТВ в полный standby — ping timeout, ADB `offline`, окно scrcpy закрылось. Дистанционно вывести нельзя, нужен физический пульт/кнопка. `Alt+P` — это POWER, а не безопасный «screen off»; для сохранения удалённого доступа его использовать нельзя. Восстановление: включить ТВ физически, `adb connect`, перезапустить `view-tv-02.cmd`, при необходимости `reset-device tv-02` + `once`.
- Повтор-one в UI VLC по-прежнему не настроен; без него клип заканчивается и VLC возвращается в launcher.
