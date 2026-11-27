# tools/

Положить сюда `VLC.apk` вручную (одна версия на все 9 ТВ), затем заполнить
`config\smb-share.md`:

| Поле | Значение |
| --- | --- |
| Имя файла | `VLC.apk` |
| Версия | PENDING |
| SHA256 | PENDING (`Get-FileHash -Algorithm SHA256 tools\VLC.apk`) |
| Источник | PENDING |

APK в Git не коммитится (`.gitignore`): в репозитории фиксируются только версия
и хэш. Установка — одноразово через `adb install tools\VLC.apk` (шаг 2.2 / 7.1).
Если VLC уже стоит на ТВ — установку пропустить, но версию сверить (R24).
