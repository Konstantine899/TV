# Приёмка и негативные тесты (шаг 10)

Статус: **частично выполнена на 7 активных ТВ (2026-11-27)**. A1 PASS (30 мин без рестартов). Полная приёмка 9/9 не закрыта; tv-03/tv-04 — «отложено» (без MAC).

### Частичные подтверждения 2026-11-24 (не приёмка)

| ID | Факт | Статус |
| --- | --- | --- |
| A2 | ADB `device`: 7 активных — tv-01/.02/.05/.06/.07/.08/.09; tv-03/tv-04 — «отложено» (unconfigured, без MAC) | PARTIAL (7/9) |
| A4 | 7 scrcpy-окон TV-01/02/05/06/07/08/09, заголовки `TV-XX_IP:5555`, PID в `logs\tv-XX.pid`, сессия пользователя | PARTIAL (7/9) |
| A7 | Шара `tv-fleet` READ/RX, запись через UNC запрещена; SMBv1 выключен (`EnableSMB1Protocol=false`), SMB2 работает, 7 ТВ в `device/playing` | PASS (7/9) |
| A9 | Три CSV 60 с на 7 ТВ есть (`logs\traffic-idle.csv`, `traffic-steady.csv`, `traffic-peak.csv`), peak 94,71 Мбит/с; 9 ТВ и порог канала — PENDING | PARTIAL (7/9) |
| A8/N9/N13 | Секрет: PC grep = 0, 7/7 ТВ `logcat`/`dumpsys` = 0 | PARTIAL (7/9) |
| A12 | Power-cycle tv-01 не выполнялся | PENDING |

### Дополнение 2026-11-25: перенос в одну директорию и замеры 7 ТВ (не приёмка)

- Перенос в `C:\tv-fleet` выполнен в-place; служба `tv-fleet` RUNNING из
  `runtime\python\python.exe`; витрина из `bin\scrcpy\scrcpy.exe`, 7 окон.
- Все 7 онлайн-ТВ в `device/playing`, SMB-URL прежний; tv-03/tv-04 остаются
  `unconfigured` (сеть/отсутствие ТВ), поэтому A2/A4/A9 — PARTIAL, не PASS.
- Три CSV шага 9 получены: `logs\traffic-idle.csv`, `traffic-steady.csv`,
  `traffic-peak.csv` (60 с, 7 ТВ). Пик отправки 94,71 Мбит/с ≈ 9,5 % интерфейса 1 GbE (≈ 19 % порога
  500 Мбит/с); канал ТВ и 9-ТВ прогон не проверены. Подробности — `measurements.md`.
- SMBv1 был `EnableSMB1Protocol=true`, но 2026-11-25 выключен: сейчас
  `EnableSMB1Protocol=false`, SMB2=true, запись через UNC запрещена, 7 ТВ
  продолжают играть по прежним SMB-URL — A7 закрыт для доступных 7 ТВ.
- Реальный rollback не выполнялся: сделана только недеструктивная репетиция;
  backup `C:\tv-fleet-backup-20261125-143236` сохранён.


### Выполненные проверки 2026-11-25 на 7 доступных ТВ (не полная приёмка)

| Проверка | Результат | Доказательство |
| --- | --- | --- |
| A7 | PASS (7/9) | `logs\smb1-disable.log`: SMB1 false / SMB2 true; попытка создать файл через `\\192.168.1.50\tv-fleet\tv-01\__write_test.txt` → ACCESS_DENIED; `status` после выключения SMB1 — все 7 онлайн-ТВ `device/playing` на прежних SMB-URL |
| A8/N9/N13 | PARTIAL (7/9) | `docs\evidence\acceptance-safe.log`: PC вне `secret-storage.md` = 0 совпадений; `logcat`/`dumpsys` на 7 device_id/serial из `viewer-spec` = 0 совпадений. tv-03/tv-04 «отложено», поэтому полный A8/N9 — PENDING |
| N7 | PASS | `docs\evidence\acceptance-safe.log`: два `tv_fleet.py once` → rc=0; `loop_processes=[]` (второго процесса `loop` нет) |
| N12 | PARTIAL (7/9) | После `taskkill /IM scrcpy.exe /F`: `scrcpy_after_stop=0`, служба `STATE : 4 RUNNING`, `now_playing_count=7`. Витрина восстановлена вручную `cmd /c C:\tv-fleet\viewer.cmd` → 7 окон; автоматический рестарт из тестового скрипта не сработал из-за пустого окружения `%TEMP%`, что не является дефектом приложения |
| N5 | PASS (7/9) | Убит PID 19388 (TV-01); повторный `viewer.cmd` создал PID 15192, общее число окон снова 7, остальные PID не изменились |
| N4 | PENDING | Попытка удалить шару прервана: `net share /DELETE` запросил подтверждение из-за открытых файлов; elevated-процесс остановлен, шара `tv-fleet → C:\tv-fleet\content` цела, служба RUNNING |

Ограничения: tv-03 (`.53`) и tv-04 (`.54`) — «отложено», без MAC, в контур не входят. Проверки N1/N2/N3/N6/N8/N10/N11/N14/N15, A1/A5/A6/A11/A12 и полный 9-ТВ прогон остаются PENDING по причинам, указанным ниже. Реальный rollback не выполнялся: сделана только недеструктивная репетиция.

## Критерии A1–A12

| ID | Критерий (сокр.) | Подтверждение | Результат |
| --- | --- | --- | --- |
| A1 | Пилот 30 мин: 2.3/2.4 PASS, ≥2 файла, цикл, без рестартов | `pilot-results.md`, `fleet.log` | PASS (7/7 активных, последний прогон 2026-11-27, 30 мин без рестартов; полный цикл tv-07 ~95 мин не прогонялся) |
| A2 | 9 устройств `device`, `transport_serial=<IP>:5555` | `python tv_fleet.py status` | PARTIAL (7/9) |
| A3 | 9 уникальных хэшей M3U и 9 разных `now_playing` | `Get-FileHash`, `state.json` | PARTIAL (9 хэшей уникальны, 7 `now_playing`) |
| A4 | 7 scrcpy-окон, 7 живых PID, заголовки `TV-XX_IP:5555`, сессия пользователя | `Get-Process scrcpy` | PARTIAL (7/9) |
| A5 | Переживание reboot ПК, служба без scrcpy, витрина отдельно | `Get-Service`, `state.json` | PENDING (reboot не выполнялся) |
| A6 | N1–N15 PASS | настоящий файл | PENDING (PASS: N5/N7; PARTIAL: N9/N12; остальные PENDING) |
| A7 | Шара READ/RX, запись запрещена, SMBv1 выключен после 1.7 | `net share`, `icacls`, `Get-SmbServerConfiguration` | PASS (SMB1=false, SMB2=true, WRITE_DENIED) |
| A8 | Секрет не утек (ПК и все 9 ТВ) | grep + `logcat`/`dumpsys` | PARTIAL (7/9; PC=0, 7 ТВ=0) |
| A9 | Три CSV + `measurements.md`, пик ≤ порога | файлы измерений | PARTIAL (7/9; peak 94.71 Мбит/с ≈9,5 % 1 GbE, ≈19 % порога 500 Мбит/с) |
| A10 | Откат в отдельный каталог, медиа осталось | таблица 0.4 | PARTIAL (репетиция backup-based rollback PASS, реальный откат не выполнялся) |
| A11 | 9×`device` до инвентаря, SMBv1 только после 2.3, таблица отката заполнена | `pilot-results.md`, `smb-share.md` | PARTIAL (7/9; SMB1 выключен после PASS SMB2) |
| A12 | Power-cycle tv-01 без ручных команд (или зафиксировано в runbook) | `state.json` | PENDING (физическое действие не выполнялось) |

## Негативные тесты N1–N15

| Тест | Действие | Ожидаемый признак PASS | Результат |
| --- | --- | --- | --- |
| N1 | Выключить один ТВ | 8×`device`, 1×`offline` | PENDING |
| N2 | Сменить IP вручную | `transport_serial` обновлён по MAC | PENDING |
| N3 | `unauthorized` | тревога, без авто-рестарта | PENDING (состояние unauthorized не воспроизведено) |
| N4 | Удалить SMB-шару | 8×`now_playing` без изм., 1 тревога | PENDING (тест прерван из-за интерактивного подтверждения, шара цела) |
| N5 | Убить один scrcpy | счётчик снова 9, изменился 1 PID | PASS (7/9: 19388 → 15192, всего 7 окон) |
| N6 | Поменять `content.path` у активного ТВ, например tv-05 | изменился только его `now_playing` | PENDING (tv-04 — «отложено») |
| N7 | Двойной reconcile | вторых процессов нет | PASS (`loop_processes=[]`) |
| N8 | Reboot ПК | сервис Running, `last_reconcile` свежий | PENDING |
| N9 | Утечка секрета на ТВ | 0 совпадений на 9 ТВ | PARTIAL (7/7 доступных ТВ = 0) |
| N10 | Ресурсы 9 ТВ | без прогрессирующего роста, R15 не сработал | PENDING |
| N11 | Power-cycle одного ТВ | `device`, `now_playing` восстановлен | PENDING |
| N12 | Остановить витрину | сервис Running, scrcpy=0, 9 `now_playing` | PARTIAL (7/9: scrcpy=0, service RUNNING, now_playing=7, витрина восстановлена вручную) |
| N13 | Хранилище секрета | 0 совпадений вне `secret-storage.md` | PASS (PC grep = 0) |
| N14 | Массовый `unauthorized` | тревога, остановка тиражирования, ручное подтверждение | PENDING |
| N15 | Разные прошивки | пилот повторён по группам, шаг 9 не раньше PASS | PENDING (все доступные ТВ — одна прошивка) |
