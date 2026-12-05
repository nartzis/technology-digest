# Технологический дайджест CNCF Landscape

Русскоязычная карта cloud-native-инструментов для периодического повторения. Карточки объясняют, к какому классу относится технология, какую задачу она решает и где применяется.

## Что читать

| Материал | Содержание |
| --- | --- |
| [Короткий дайджест](article-short.md) | 312 технологий для первого знакомства и повторения |
| [Видео на YouTube](https://youtu.be/L9hst1NaM_0) | Короткий дайджест с озвучкой и главами |
| [Полный дайджест](article.md) | 1 460 технологий с классификацией и ссылками на первоисточники |
| [Сценарий короткой версии](narration-short.txt) | Текст для озвучивания |
| [Модель данных и сборка](03-data-model.md) | Как устроены данные, как обновлять снимок и пересобирать материалы |

## Сборка

Для пересборки обеих статей из сохранённых JSON достаточно Python 3. Из корня репозитория выполните:

```bash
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
```

Для обновления исходного каталога или сборки аудио и видео используйте [инструкции и список зависимостей](03-data-model.md). В репозитории хранятся текстовые материалы и скрипты сборки.

## Источник и лицензии

Дайджест адаптирует данные [CNCF Landscape](https://landscape.cncf.io/) от Cloud Native Computing Foundation и участников проекта [cncf/landscape](https://github.com/cncf/landscape). Использован файл `landscape.yml` из [снимка от 30 ноября 2026 года](https://github.com/cncf/landscape/blob/50dbda00211607ce849502405f966cb729bca372/landscape.yml). Для дайджеста записи были отфильтрованы, объединены и дополнены русскоязычными карточками. Дайджест подготовлен независимо от CNCF.

- Скрипты дайджеста распространяются по [Apache License 2.0](LICENSE).
- Для данных, адаптированных из `landscape.yml`, используется предложенная CNCF лицензия [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Оригинальные редакционные тексты и сценарии дайджеста также распространяются по CC BY 4.0.
- Права на сторонние метаданные, товарные знаки и другие материалы описаны в [NOTICE.md](NOTICE.md).
