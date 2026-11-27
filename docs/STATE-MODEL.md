# Модель состояния tv-fleet (P0, 2026-11-24)

Документ фиксирует, кто является источником истины для каждой категории данных.
Цель — исключить рассинхрон, который уже случался с IP `.50`/`.51`, и запретить
errno-правки `state.json` во время работы сервиса.

## Источники истины

| Файл | Роль | Кто пишет | Правило |
|---|---|---|---|
| `fleet.yaml` | **Desired state + статическая идентификация**: `device_id`, IP/MAC/serial, расписание, `content.mode`, параметры SMB/VLC | Человек, вручную | Единственный файл, который решает «что должно быть». |
| `content/tv-XX/playlist.m3u` | **Desired контент** устройства | Человек, через атомарную запись (`*.new` → `os.replace`) | Контроллер читает только первую непустую не-# строку. |
| `state.json` | **Observed state + last applied action**: статусы, PID, `now_playing`, position, алерты, счётчики рестартов | **Только контроллер** | Ни в коем случае не редактировать руками. Восстановление — через `reset-device`. |
| `config/inventory.csv` | **Производный отчёт** для аудита: прошивка, версия VLC, MAC, результаты пилота | Человек/админ по данным ТВ | Не используется в логике управления; сверяется контроллером. |
| `config/pc-network-baseline.txt`, `docs/pilot-results.md` | История измерений и пилота | Человек | Не являются конфигурацией. |

## Запись state.json

- `save_state()` — temp + `fsync` + `os.replace`, под `threading.Lock`.
- `reconcile_cycle()` дополнительно держит **межпроцессную блокировку**
  `state.json.lock` (Windows `msvcrt.locking`, 1 байт) на весь цикл.
- `status` и `viewer-spec` не берут блокировку: `os.replace` даёт им
  консистентный снимок файла.
- Попытка запустить второй `once`/`loop` ждёт до 60 с (`state lock timeout`).

## Восстановление после ручного вмешательства

Прямая правка `state.json` запрещена. Используй:

```
C:\tv-fleet\runtime\python\python.exe C:\tv-fleet\tv_fleet.py reset-device tv-01
```

Команда под той же блокировкой обнуляет запись устройства до значений
`default_device_state()`. Затем выполни `once` — состояние будет пересчитано
с ТВ.

## Новые тревоги

| Код | Условие | Где видно |
|---|---|---|
| `HEARTBEAT_STALE` | `last_reconcile` старше `heartbeat_stale_intervals` × `reconcile_interval_seconds` (проверяется со 2-го цикла процесса) | `fleet.log`, `alerts.log`, `state.json:alerts[]` |
| `INVENTORY_DRIFT` | Расхождение `transport_serial`, `current_ip`, `mac` или `content_mode` между `fleet.yaml` и `inventory.csv` | там же |
| `CHECK_ERROR` | Ошибка самой проверки heartbeat/inventory | там же |

## Правила для оператора

1. Изменил IP/режим контента → правишь `fleet.yaml`, затем обновляешь
   `inventory.csv` (или оставляешь расхождение до ближайшего цикла, где оно
   станет видимым как `INVENTORY_DRIFT`).
2. Заменил видео → правишь `playlist.m3u` и записываешь файл целиком.
3. Увидел `HEARTBEAT_STALE` → проверь, жив ли NSSM-сервис и не висит ли ADB.
4. Увидел `INVENTORY_DRIFT` → сверь `fleet.yaml` и `inventory.csv`, устрани
   причину, а не алерт.
