# Модель данных и обновление дайджеста

## Разделение ответственности

### `sources/`

Содержит неизменяемые в рамках выпуска снимки внешних источников. Для CNCF Landscape
хранится shallow clone репозитория. Редакционные правки в него не вносятся.

### `scripts/import_*.py`

Преобразуют специфичную структуру источника в общую модель. Импортёр CNCF читает
`landscape.yml`, фиксирует commit, объединяет только повторные записи с тем же именем и
адресом, обрабатывает `second_path` и отдельно учитывает исключённые записи. Для DeepFlow
явно задано единственное исключение: две исходные записи объединяются, поскольку старый
репозиторий перенаправляет в новый, а имя, логотип и организация совпадают.

### `data/inventory.json`

Машинно читаемый нормализованный инвентарь. Это факты источника, а не место для русских
редакционных текстов. Импортёр пересоздаёт файл.

### `data/enrichment.json`

Кеш метаданных официальных сайтов и репозиториев для записей, у которых в Landscape нет
описания. Сохраняются только краткие сведения, адрес и ошибки получения; HTML-страницы не
складываются в проект.

### `data/translations.ru.json`

Кеш русских черновых описаний. Источником служит `landscape.yml` либо извлечённые
метаданные. При повторном запуске переводятся только новые или изменившиеся тексты.

### `content/`

Основные редакционные данные:

- `introduction.md` и `conclusion.md` — постоянные части статьи;
- `taxonomy.ru.json` — русские названия, объяснения и типы для всех категорий;
- `overrides.ru.json` — ручные описания, включая записи без доступных метаданных;
- `quality-overrides.ru.json` — дополнительный слой исправлений машинных черновиков;
- `shortlist.json` — редакционный отбор до пяти технологий в каждой подкатегории для
  краткого выпуска; порядок идентификаторов задаёт порядок карточек;
- `narration-introduction.txt` и `narration-conclusion.txt` — вступление и заключение
  аудиолекции без ссылок и указаний, предназначенных только для чтения;
- `pronunciation.ru.json` — словарь произношения названий и аббревиатур для TTS.

Исправления вносятся в эти файлы, а не в сгенерированные данные или статью. При
совпадении идентификатора quality override имеет приоритет над обычным override и
машинным переводом.

### `data/editorial.ru.json`

Генерируемое объединение переводов и ручных правок. Используется для проверки и как
промежуточный источник последующих форматов. Ручные изменения этого файла будут потеряны
при следующей сборке. Для краткого выпуска создаётся отдельный `editorial-short.ru.json`.

### `article.md` и `article-short.md`

Генерируемые итоговые документы. Полное описание технологии появляется один раз;
дополнительные размещения содержат ссылку на основную карточку и, где задано редакционное
пояснение, одну фразу о локальной роли технологии. Краткий выпуск сохраняет все разделы и
подкатегории, но включает только размещения из `shortlist.json`.

### Аудиотексты и TTS-подготовка

`narration-short.txt` — генерируемый связный текст краткой аудиолекции. Он содержит все
размещения краткого выпуска: полную карточку при первом появлении технологии и локальную
роль при повторе, но не содержит URL и Markdown-ссылок. `narration-pilot.txt` — введение и
одна подкатегория `runtime/container-runtime` для проверки TTS, темпа и словаря.
`reports/narration-short.json` фиксирует покрытие, объём и расчётную длительность обоих
текстов. Эти файлы являются входом для внешних скриптов озвучки; само аудио сборщик не
создаёт.

`content/narration-voice-test.txt` — короткий исходный текст для сравнения голосов.
`narration-voice-test-tts.txt` — его производная с фонетическими подстановками. Полученные
из него записи сохраняются в `audio/pilot-silero-v5_6-*.mp3`. Для полного пилота аналогично
создаётся `narration-pilot-tts.txt`; выбранный голос Xenia сохранён в
`audio/pilot-runtime-silero-v5_6-xenia.mp3`. Для любого аудиотекста подготовка TTS-копии
выполняется командой:

```bash
python3 scripts/prepare_tts_text.py narration-short.txt narration-short-tts.txt
```

Скрипт применяет `pronunciation.ru.json` с учётом границ слов и восстанавливает заглавную
букву в начале предложений. Исходный текст статьи при этом не изменяется.

### Видеопилот

`content/video-pilot-scenes.json` задаёт 25 визуальных сцен в том же порядке, в котором
`narration-pilot-tts.txt` разбивается на аудиофрагменты. Для каждой сцены сохраняются WAV,
Full HD PNG и таймкод. Общий manifest находится в `video/pilot/scenes.json`, готовый ролик —
в `video/pilot/technology-digest-pilot-xenia.mp4`.

Перед командами Silero задаётся каталог локальной установки (его можно переопределить):

```bash
export SILERO_HOME="${SILERO_HOME:-$HOME/.local/share/silero-tts}"
```

Повторная сборка из корня проекта:

```bash
${SILERO_HOME}/.venv/bin/python \
  scripts/generate_silero_scenes.py narration-pilot-tts.txt \
  --output-dir audio/pilot-scenes \
  --master-output audio/pilot-runtime-silero-v5_6-xenia.wav \
  --manifest-output video/pilot/audio-manifest.json \
  --model ${SILERO_HOME}/v5_6_ru.pt \
  --saytxt ${SILERO_HOME}/saytxt.py \
  --voice xenia
python3 scripts/render_video_pilot.py
python3 scripts/assemble_video.py \
  video/pilot/scenes.json video/pilot/technology-digest-pilot-xenia.mp4
```

Логотипы берутся из `sources/cncf-landscape/hosted_logos`. Визуальный шаблон использует
тёмный фон, крупный логотип, тип технологии, до трёх тезисов и строку прогресса. Для
последующих выпусков сцены можно заменять независимо от аудио, сохраняя совпадение числа
фрагментов и их порядка.

### Полный короткий выпуск

`content/video-short-scenes.json` описывает полный короткий выпуск: 14 разделов, 73
подкатегории, 338 озвучиваемых размещений и 312 уникальных технологий. После основных
карточек подкатегории добавляются алфавитные списки остальных размещений: до 21 названия
на слайд, ровно 6 секунд без озвучки. Такие списки занимают 90 сцен и содержат оставшиеся
1256 размещений; вместе с карточками они сохраняют все 1594 размещения снимка.

Готовые файлы:

- `audio/technology-digest-short-xenia.mp3` — непрерывная аудиоверсия без беззвучных
  списков;
- `video/short/technology-digest-short-xenia.mp4` — полное Full HD-видео;
- `video/short/scenes.json` — сцены, кадры и таймкоды;
- `video/short/youtube-chapters.txt` и `youtube-description.txt` — материалы публикации.

Повторная сборка из корня проекта:

```bash
python3 scripts/build_video_scenes.py
python3 scripts/prepare_tts_text.py narration-short.txt narration-short-tts.txt
${SILERO_HOME}/.venv/bin/python \
  scripts/generate_silero_final.py \
  --model ${SILERO_HOME}/v5_6_ru.pt \
  --saytxt ${SILERO_HOME}/saytxt.py \
  --voice xenia --resume
python3 scripts/render_video_short.py
python3 scripts/assemble_video.py \
  video/short/scenes.json video/short/technology-digest-short-xenia.mp4 \
  --title "Технологический инструментальный дайджест — краткий вариант"
ffmpeg -nostdin -y -i audio/short-spoken-silero-v5_6-xenia.wav \
  -c:a libmp3lame -b:a 192k audio/technology-digest-short-xenia.mp3
python3 scripts/export_video_metadata.py
```

Генератор Silero сохраняет отдельные WAV-фрагменты и поддерживает `--resume`. Он создаёт
две шкалы: полную с шестисекундными паузами для видео и непрерывную для MP3. Рендерер
принимает `--preview-indices`, например `--preview-indices 1,214,230,692
--output-dir video/short-preview`, для проверки вёрстки без готового аудиоманифеста.

## Общая запись технологии

- `id` — стабильный идентификатор внутри дайджеста;
- `name` — название из источника;
- `homepage_url`, `repository_url` — первичные ссылки;
- `logo` — имя логотипа в источнике;
- `cncf_status` — Graduated, Incubating, Sandbox или отсутствие статуса;
- `open_source` — только явно заданное значение, без вывода из наличия репозитория;
- `source_description` — исходное краткое описание, если оно есть;
- `placements` — одно или несколько размещений в категориях;
- `source_refs` — источник, commit, исходное имя записи и её адреса.

## Редакционная запись

Для каждой технологии:

- `display_name` — исправленное отображаемое имя; исходное `name` остаётся в инвентаре;
- `homepage_url` — редакционно уточнённая ссылка, если адрес в источнике ведёт не на
  документацию конкретного продукта;
- `type` — краткий русский тип инструмента;
- `summary_ru` — основное назначение;
- `role_ru` — необязательное пояснение места в архитектуре;
- `placement_roles` — необязательные пояснения для повторных размещений с ключами
  `категория/подкатегория`;
- `fact_source` — адрес первичного источника описания;
- `review_status` — `reviewed`, `source_based_machine_assisted`, `needs_review` или
  `needs_description`; `needs_review` означает, что прежний текст сохранён, но независимое
  ревью не смогло подтвердить его по доступному первоисточнику; такая карточка получает в
  статье пометку «требует дополнительной проверки»;
- `note` — необязательная редакционная пометка, не выводимая в статью.

Для категории или подкатегории используются `title_ru`, `summary` и, для подкатегории,
`type`. Последний служит типом по умолчанию для карточек.

## Подключение нового источника

1. Добавить снимок в отдельную подпапку `sources/`.
2. Создать отдельный импортёр, который выпускает записи общей модели и `source_refs`.
3. Задать правила совпадения с существующими технологиями; не объединять записи только
   по похожему названию или общему сайту компании.
4. Добавить новые категории или связи с существующими.
5. Дополнить таксономию и при необходимости ручные overrides.
6. Обобщить введение и заключение, если новая предметная область выходит за CNCF.
7. Повторно собрать и проверить статью. Изменять генератор для нового импортёра, дающего
   общую модель, не требуется.

## Полная сборка текущей версии

Из корня `technology-digest`:

```bash
mkdir -p sources
git clone https://github.com/cncf/landscape.git sources/cncf-landscape
git -C sources/cncf-landscape checkout --detach 50dbda00211607ce849502405f966cb729bca372
```

Для пересборки статей из сохранённых данных можно начать с `build_article.py`.
Для обновления исходного инвентаря и описаний выполните шаги импорта и обогащения.

```bash
python3 scripts/import_cncf_landscape.py \
  sources/cncf-landscape data/inventory.json \
  --report reports/inventory.md --report-json reports/inventory.json
python3 scripts/enrich_descriptions.py \
  data/inventory.json data/enrichment.json --workers 6
python3 scripts/translate_descriptions.py \
  data/inventory.json data/enrichment.json data/translations.ru.json --workers 6
python3 scripts/build_article.py
python3 scripts/validate_article.py
python3 scripts/build_article.py \
  --selection content/shortlist.json \
  --output article-short.md \
  --editorial-output data/editorial-short.ru.json \
  --report-output reports/article-short.json
python3 scripts/validate_article.py \
  --selection content/shortlist.json \
  --article article-short.md \
  --editorial data/editorial-short.ru.json \
  --report-output reports/validation-short.json
python3 scripts/build_narration.py --pilot-output narration-pilot.txt
```

Для импорта нужны Python 3 и PyYAML. Генераторы аудио используют окружение Silero с
PyTorch, NumPy и SoundFile. Для видео дополнительно нужны Pillow, Inkscape и FFmpeg.
Остальные скрипты используют стандартную библиотеку.
Сетевые этапы обращаются только к публичным сайтам из источника и публичному endpoint
машинного перевода; их кеши позволяют повторять сборку без повторной загрузки всего
каталога.

## Обновление CNCF Landscape

```bash
git -C sources/cncf-landscape fetch --depth 1 origin master
git -C sources/cncf-landscape checkout --detach FETCH_HEAD
```

После обновления выполняется полная сборка. Нужно сопоставить идентификаторы, проверить
новые и исчезнувшие записи и повторно оценить машинные описания. Старые overrides не
удаляются автоматически: сборка сообщит о тех, которых больше нет в инвентаре.

## Проверка

`validate_article.py` проверяет соответствие идентификаторов, полноту размещений,
внутренние ссылки, число повторов и их локальные роли, единственность полных карточек,
наличие описаний и источников, остаточные шаблоны, слишком короткие и дублирующиеся тексты.
Поле `language_review_candidates` в `reports/validation.json` собирает возможные остатки
навигационного и рекламного текста; это очередь для ручной проверки, а не доказанные ошибки
и не повод для автоматической замены. Успешная сборка с нулём ошибок и предупреждений
является обязательным условием выпуска. Машинно подготовленные описания при этом не
считаются вручную проверенными: их доля отражена в `reports/validation.json`.
