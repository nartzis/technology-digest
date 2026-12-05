#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path


def timestamp(seconds):
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def main():
    parser = argparse.ArgumentParser(description="Экспорт глав и описания короткого видео")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--manifest", type=Path, default=Path("video/short/scenes.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("video/short"))
    args = parser.parse_args()
    root = args.root
    manifest_path = args.manifest if args.manifest.is_absolute() else root / args.manifest
    output_dir = args.output_dir if args.output_dir.is_absolute() else root / args.output_dir
    manifest = json.loads(manifest_path.read_text())
    inventory = json.loads((root / "data/inventory.json").read_text())
    scene_report = json.loads((root / "reports/video-short-scenes.json").read_text())

    chapters = [(0.0, "Введение и общая карта")]
    for scene in manifest["scenes"]:
        visual = scene["visual"]
        if visual["kind"] == "section" and re.fullmatch(r"Раздел \d{2} из 14", visual.get("eyebrow", "")):
            chapters.append((scene["start_seconds"], f"{visual['eyebrow'][:9]}. {visual['title']}"))
        if visual["kind"] == "text" and visual.get("eyebrow") == "Заключение" and visual["title"] == "Краткий обзор завершён":
            chapters.append((scene["start_seconds"], "Заключение"))
    if len(chapters) != 16:
        raise ValueError(f"Неожиданное число глав: {len(chapters)}")

    output_dir.mkdir(parents=True, exist_ok=True)
    chapter_text = "\n".join(f"{timestamp(seconds)} {title}" for seconds, title in chapters) + "\n"
    (output_dir / "youtube-chapters.txt").write_text(chapter_text)
    (output_dir / "youtube-title.txt").write_text(
        "CNCF Landscape: технологический инструментальный дайджест\n"
    )
    source = inventory["sources"][0]
    description = f"""Технологический инструментальный дайджест по CNCF Landscape — краткий аудиовариант для периодического повторения.

Внутри: введение, общая карта и 14 разделов. Озвучены {scene_report['cards']} размещения и {scene_report['unique_cards']} уникальные технологии: до пяти основных карточек в каждой подкатегории. Ещё {scene_report['remaining_placements']} размещений показаны названиями на {scene_report['silent_scenes']} беззвучных слайдах по 6 секунд — их можно поставить на паузу и прочитать.

Это редакционный обзор, а не рейтинг продуктов или инструкция по выбору стека. Перед использованием проверяйте актуальную документацию, лицензии и условия эксплуатации.

Главы:
{chapter_text}
Источники:
CNCF Landscape: {source['landscape_url']}
Репозиторий: {source['repository']}
Снимок репозитория: {source['commit']} ({source['commit_date'][:10]})

Озвучка: Silero v5_6, голос Xenia.
"""
    (output_dir / "youtube-description.txt").write_text(description)
    print(json.dumps({
        "chapters": len(chapters),
        "chapters_file": str(output_dir / "youtube-chapters.txt"),
        "description_file": str(output_dir / "youtube-description.txt"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
