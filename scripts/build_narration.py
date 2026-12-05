#!/usr/bin/env python3

import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from build_article import STATUS_RU, select_inventory


def words(text):
    return len(re.findall(r"\w+", text, re.UNICODE))


def card_narration(identifier, item, entry, full, category_id, subcategory_id):
    name = entry["display_name"]
    if not full:
        placement_key = f"{category_id}/{subcategory_id}"
        role = entry.get("placement_roles", {}).get(placement_key)
        return f"{name}. {role or entry['summary_ru']}"

    parts = [f"{name}.", f"Тип: {entry['type']}."]
    if item.get("cncf_status") in STATUS_RU:
        parts.append(f"Это проект CNCF уровня {STATUS_RU[item['cncf_status']]}.")
    parts.append(entry["summary_ru"])
    if entry.get("role_ru"):
        parts.append(entry["role_ru"])
    return " ".join(parts)


def render_narration(
    inventory,
    taxonomy,
    editorial,
    introduction,
    conclusion,
    only_placement=None,
):
    output = ["Технологический инструментальный дайджест. Краткий аудиовариант.", ""]
    if only_placement:
        output.extend([
            "Пилотный фрагмент для проверки озвучки, темпа и произношения.",
            "",
        ])
    output.extend([introduction.strip(), ""])
    described_ids = set()
    card_sequence = []
    full_cards = 0
    repeat_cards = 0
    category_number = 0
    subcategory_count = 0

    for category in inventory["categories"]:
        if category["id"] not in taxonomy:
            continue
        category_taxonomy = taxonomy[category["id"]]
        selected_subcategories = [
            subcategory
            for subcategory in category["subcategories"]
            if subcategory["item_ids"]
            and (
                not only_placement
                or f"{category['id']}/{subcategory['id']}" == only_placement
            )
        ]
        if not selected_subcategories:
            continue
        category_number += 1
        output.extend([
            f"Раздел {category_number}. {category_taxonomy['title_ru']}.",
            "",
            category_taxonomy["summary"],
            "",
        ])
        for subcategory in selected_subcategories:
            subcategory_count += 1
            subcategory_taxonomy = category_taxonomy["subcategories"][subcategory["id"]]
            output.extend([
                f"Подраздел. {subcategory_taxonomy['title_ru']}.",
                "",
                subcategory_taxonomy["summary"],
                "",
                f"Количество технологий в этой группе: {len(subcategory['item_ids'])}.",
                "",
            ])
            for identifier in subcategory["item_ids"]:
                full = identifier not in described_ids
                output.extend([
                    card_narration(
                        identifier,
                        inventory["items"][identifier],
                        editorial[identifier],
                        full,
                        category["id"],
                        subcategory["id"],
                    ),
                    "",
                ])
                card_sequence.append(identifier)
                described_ids.add(identifier)
                if full:
                    full_cards += 1
                else:
                    repeat_cards += 1

    output.extend([conclusion.strip(), ""])
    text = "\n".join(output)
    return text, {
        "categories": category_number,
        "subcategories": subcategory_count,
        "cards": len(card_sequence),
        "full_cards": full_cards,
        "repeat_cards": repeat_cards,
        "unique_cards": len(described_ids),
        "card_sequence": card_sequence,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report-output", type=Path)
    parser.add_argument("--pilot-output", type=Path)
    args = parser.parse_args()
    root = args.root
    selection_path = args.selection or root / "content/shortlist.json"
    output_path = args.output or root / "narration-short.txt"
    report_path = args.report_output or root / "reports/narration-short.json"

    inventory = json.loads((root / "data/inventory.json").read_text())
    selection = json.loads(selection_path.read_text())
    inventory = select_inventory(inventory, selection)
    taxonomy = json.loads((root / "content/taxonomy.ru.json").read_text())
    editorial = json.loads((root / "data/editorial-short.ru.json").read_text())
    introduction = (root / "content/narration-introduction.txt").read_text()
    conclusion = (root / "content/narration-conclusion.txt").read_text()

    text, stats = render_narration(
        inventory, taxonomy, editorial, introduction, conclusion
    )
    if stats["unique_cards"] != len(inventory["items"]):
        raise ValueError("Narration does not cover all selected technologies")
    if "http://" in text or "https://" in text or "](#" in text:
        raise ValueError("Narration contains links")
    output_path.write_text(text)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        **{key: value for key, value in stats.items() if key != "card_sequence"},
        "words": words(text),
        "estimated_audio_minutes_at_130_wpm": round(words(text) / 130, 1),
        "review_statuses": dict(Counter(entry["review_status"] for entry in editorial.values())),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    if args.pilot_output:
        pilot_text, pilot_stats = render_narration(
            inventory,
            taxonomy,
            editorial,
            introduction,
            "Пилот завершён. Проверьте, насколько легко на слух различить Kubernetes, containerd, CRI-O, runc, Podman и Kata Containers, а также восстановить их место в архитектуре.",
            only_placement="runtime/container-runtime",
        )
        args.pilot_output.write_text(pilot_text)
        report["pilot"] = {
            "cards": pilot_stats["cards"],
            "words": words(pilot_text),
            "estimated_audio_minutes_at_130_wpm": round(words(pilot_text) / 130, 1),
        }
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
