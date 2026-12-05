#!/usr/bin/env python3

import argparse
import copy
import json
import re
from collections import Counter
from pathlib import Path

from build_article import STATUS_RU, select_inventory
from build_narration import card_narration
from prepare_tts_text import apply_pronunciation


def paragraphs(text):
    return [part.strip() for part in re.split(r"\n\s*\n", text.strip()) if part.strip()]


def sentence_points(text):
    return [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-ZА-ЯЁ0-9«\"'])", text.strip())
        if sentence.strip()
    ]


def main():
    parser = argparse.ArgumentParser(description="Построение сцен полного короткого видео")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path, default=Path("content/video-short-scenes.json"))
    parser.add_argument("--report-output", type=Path, default=Path("reports/video-short-scenes.json"))
    parser.add_argument("--directory-duration", type=float, default=6.0)
    parser.add_argument("--names-per-directory-slide", type=int, default=21)
    args = parser.parse_args()

    root = args.root
    output_path = args.output if args.output.is_absolute() else root / args.output
    report_path = args.report_output if args.report_output.is_absolute() else root / args.report_output
    inventory = json.loads((root / "data/inventory.json").read_text())
    selection = json.loads((root / "content/shortlist.json").read_text())
    selected = select_inventory(inventory, selection)
    taxonomy = json.loads((root / "content/taxonomy.ru.json").read_text())
    editorial = json.loads((root / "data/editorial-short.ru.json").read_text())
    full_editorial = json.loads((root / "data/editorial.ru.json").read_text())
    introduction = (root / "content/narration-introduction.txt").read_text()
    conclusion = (root / "content/narration-conclusion.txt").read_text()
    narration = (root / "narration-short.txt").read_text()
    pilot_visuals = json.loads((root / "content/video-pilot-scenes.json").read_text())
    pronunciation = json.loads((root / "content/pronunciation.ru.json").read_text())["entries"]

    scenes = []
    described_ids = set()
    remaining_names = 0
    directory_names = 0
    full_cards = 0
    repeat_cards = 0

    def add_spoken(visual, text):
        scenes.append({**visual, "text": text, "silent": False})

    def add_directory(visual):
        scenes.append({**visual, "silent": True, "duration_seconds": args.directory_duration})

    intro_texts = [
        "Технологический инструментальный дайджест. Краткий аудиовариант.",
        *paragraphs(introduction),
    ]
    intro_visuals = [copy.deepcopy(pilot_visuals[0])] + copy.deepcopy(pilot_visuals[2:14])
    if len(intro_visuals) != len(intro_texts):
        raise ValueError("Шаблоны введения не совпадают с абзацами аудиотекста")
    intro_visuals[0]["subtitle"] = "CNCF Landscape • краткий вариант"
    for visual, text in zip(intro_visuals, intro_texts):
        add_spoken(visual, text)

    full_subcategories = {
        (category["id"], subcategory["id"]): subcategory
        for category in inventory["categories"]
        for subcategory in category["subcategories"]
    }

    for category_number, category in enumerate(selected["categories"], 1):
        category_taxonomy = taxonomy[category["id"]]
        subcategories = [subcategory for subcategory in category["subcategories"] if subcategory["item_ids"]]
        add_spoken(
            {
                "kind": "section",
                "eyebrow": f"Раздел {category_number:02d} из {len(selected['categories'])}",
                "title": category_taxonomy["title_ru"],
                "subtitle": f"Подразделов: {len(subcategories)}",
            },
            f"Раздел {category_number}. {category_taxonomy['title_ru']}.",
        )
        add_spoken(
            {
                "kind": "text",
                "eyebrow": category_taxonomy["title_ru"],
                "title": "Место в архитектуре",
                "body": category_taxonomy["summary"],
            },
            category_taxonomy["summary"],
        )

        for subcategory_number, subcategory in enumerate(subcategories, 1):
            subcategory_taxonomy = category_taxonomy["subcategories"][subcategory["id"]]
            selected_ids = subcategory["item_ids"]
            add_spoken(
                {
                    "kind": "section",
                    "eyebrow": f"Раздел {category_number:02d} • подраздел {subcategory_number:02d} из {len(subcategories):02d}",
                    "title": subcategory_taxonomy["title_ru"],
                    "subtitle": subcategory_taxonomy["type"].capitalize(),
                },
                f"Подраздел. {subcategory_taxonomy['title_ru']}.",
            )
            add_spoken(
                {
                    "kind": "text",
                    "eyebrow": subcategory_taxonomy["title_ru"],
                    "title": "Что объединяет инструменты",
                    "body": subcategory_taxonomy["summary"],
                },
                subcategory_taxonomy["summary"],
            )
            add_spoken(
                {
                    "kind": "overview",
                    "eyebrow": subcategory_taxonomy["title_ru"],
                    "title": "Основные технологии",
                    "subtitle": f"Озвучиваемых размещений: {len(selected_ids)} • всего в каталоге: {len(full_subcategories[(category['id'], subcategory['id'])]['item_ids'])}",
                    "products": selected_ids,
                },
                f"Количество технологий в этой группе: {len(selected_ids)}.",
            )

            for card_number, identifier in enumerate(selected_ids, 1):
                full = identifier not in described_ids
                entry = editorial[identifier]
                item = selected["items"][identifier]
                text = card_narration(
                    identifier,
                    item,
                    entry,
                    full,
                    category["id"],
                    subcategory["id"],
                )
                if full:
                    body = " ".join(part for part in (entry["summary_ru"], entry.get("role_ru", "")) if part)
                    badge = f"CNCF • {STATUS_RU[item['cncf_status']]}" if item.get("cncf_status") in STATUS_RU else "Основная карточка"
                    full_cards += 1
                else:
                    placement_key = f"{category['id']}/{subcategory['id']}"
                    body = entry.get("placement_roles", {}).get(placement_key) or entry["summary_ru"]
                    badge = "Дополнительная роль"
                    repeat_cards += 1
                add_spoken(
                    {
                        "kind": "product",
                        "product": identifier,
                        "card": f"Карточка {card_number} из {len(selected_ids)}",
                        "title": entry["display_name"],
                        "type": entry["type"].capitalize(),
                        "badge": badge,
                        "points": sentence_points(body),
                        "footnote": category_taxonomy["title_ru"] + " • " + subcategory_taxonomy["title_ru"],
                        "repeat": not full,
                    },
                    text,
                )
                described_ids.add(identifier)

            full_ids = full_subcategories[(category["id"], subcategory["id"])]["item_ids"]
            remaining = sorted(
                (identifier for identifier in full_ids if identifier not in selected_ids),
                key=lambda identifier: full_editorial.get(identifier, {}).get("display_name", inventory["items"][identifier]["name"]).casefold(),
            )
            remaining_names += len(remaining)
            for offset in range(0, len(remaining), args.names_per_directory_slide):
                chunk = remaining[offset:offset + args.names_per_directory_slide]
                names = [
                    full_editorial.get(identifier, {}).get("display_name", inventory["items"][identifier]["name"])
                    for identifier in chunk
                ]
                directory_names += len(names)
                part = offset // args.names_per_directory_slide + 1
                parts = (len(remaining) + args.names_per_directory_slide - 1) // args.names_per_directory_slide
                add_directory(
                    {
                        "kind": "directory",
                        "eyebrow": subcategory_taxonomy["title_ru"],
                        "title": "Другие инструменты категории" if parts == 1 else f"Другие инструменты • {part}/{parts}",
                        "subtitle": f"Названий на слайде: {len(names)} • всего вне озвучки: {len(remaining)}",
                        "names": names,
                        "footnote": "Без озвучки • можно поставить на паузу",
                    }
                )

    conclusion_titles = [
        "Краткий обзор завершён",
        "Вопросы для повторения",
        "Дополнительные вопросы для ИИ",
        "Что закрепить",
    ]
    conclusion_paragraphs = paragraphs(conclusion)
    if len(conclusion_paragraphs) != len(conclusion_titles):
        raise ValueError("Неожиданное число абзацев заключения")
    for title, text in zip(conclusion_titles, conclusion_paragraphs):
        add_spoken(
            {
                "kind": "text",
                "eyebrow": "Заключение",
                "title": title,
                "body": text,
            },
            text,
        )

    generated_paragraphs = [scene["text"] for scene in scenes if not scene["silent"]]
    if generated_paragraphs != paragraphs(narration):
        for index, (generated, expected) in enumerate(zip(generated_paragraphs, paragraphs(narration)), 1):
            if generated != expected:
                raise ValueError(f"Расхождение аудиотекста в абзаце {index}")
        raise ValueError("Число абзацев аудиотекста не совпадает")

    for scene in scenes:
        if scene["silent"]:
            continue
        text_tts, _ = apply_pronunciation(scene["text"], pronunciation)
        scene["text_tts"] = re.sub(
            r"(^|[.!?…]\s+)([a-zа-яё])",
            lambda match: match.group(1) + match.group(2).upper(),
            text_tts,
        )

    if full_cards + repeat_cards != 338:
        raise ValueError("Неожиданное число озвучиваемых карточек")
    if directory_names != remaining_names:
        raise ValueError("Списки не покрывают все оставшиеся размещения")
    if len(described_ids) != len(selected["items"]):
        raise ValueError("Видеосценарий не покрывает выбранные технологии")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(scenes, ensure_ascii=False, indent=2) + "\n")
    report = {
        "scenes": len(scenes),
        "spoken_scenes": sum(not scene["silent"] for scene in scenes),
        "silent_scenes": sum(scene["silent"] for scene in scenes),
        "silent_duration_seconds": sum(scene.get("duration_seconds", 0) for scene in scenes if scene["silent"]),
        "categories": len(selected["categories"]),
        "subcategories": sum(len(category["subcategories"]) for category in selected["categories"]),
        "cards": full_cards + repeat_cards,
        "full_cards": full_cards,
        "repeat_cards": repeat_cards,
        "unique_cards": len(described_ids),
        "remaining_placements": remaining_names,
        "total_placements": full_cards + repeat_cards + remaining_names,
        "directory_names_per_slide": args.names_per_directory_slide,
        "scene_kinds": dict(Counter(scene["kind"] for scene in scenes)),
        "output": str(output_path),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
