#!/usr/bin/env python3

import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

STATUS_RU = {
    "graduated": "Graduated",
    "incubating": "Incubating",
    "sandbox": "Sandbox",
}


def clean_text(value):
    return re.sub(r"\s+", " ", value or "").strip()


def shorten(value, max_chars=520, max_sentences=3):
    value = clean_text(value)
    if not value:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZА-ЯЁ0-9«\"'])", value)
    selected = []
    for sentence in sentences:
        if len(selected) >= max_sentences:
            break
        candidate = " ".join(selected + [sentence])
        if selected and len(candidate) > max_chars:
            break
        selected.append(sentence)
        if len(candidate) >= max_chars:
            break
    result = " ".join(selected) if selected else value
    if len(result) > max_chars:
        boundary = result.rfind(" ", 0, max_chars - 1)
        result = result[:boundary].rstrip(" ,;:-") + "…"
    return result


def russian_plural(number, forms):
    if number % 100 in range(11, 15):
        return forms[2]
    if number % 10 == 1:
        return forms[0]
    if number % 10 in range(2, 5):
        return forms[1]
    return forms[2]


def replace_placeholders(text, inventory, report):
    source = inventory["sources"][0]
    item_count = len(inventory["items"])
    placement_count = report["technology_placements"]
    values = {
        "{{ITEM_COUNT}}": f"{item_count} {russian_plural(item_count, ('технология', 'технологии', 'технологий'))}",
        "{{PLACEMENT_COUNT}}": f"{placement_count} {russian_plural(placement_count, ('позиция', 'позиции', 'позиций'))}",
        "{{SOURCE_COMMIT}}": source["commit"],
        "{{SOURCE_DATE}}": source["commit_date"][:10],
    }
    for placeholder, value in values.items():
        text = text.replace(placeholder, value)
    return text


def load_json(path, default):
    if not path or not path.exists():
        return default
    return json.loads(path.read_text())


def select_inventory(inventory, selection):
    selected_placements = selection["placements"]
    available_placements = {
        f"{category['id']}/{subcategory['id']}": set(subcategory["item_ids"])
        for category in inventory["categories"]
        for subcategory in category["subcategories"]
    }
    unknown_placements = set(selected_placements) - set(available_placements)
    if unknown_placements:
        raise ValueError(f"Unknown selected placements: {sorted(unknown_placements)}")

    limit = selection.get("limit_per_subcategory")
    selected_ids = set()
    for placement_key, identifiers in selected_placements.items():
        if len(identifiers) != len(set(identifiers)):
            raise ValueError(f"Duplicate selected ids: {placement_key}")
        if limit is not None and len(identifiers) > limit:
            raise ValueError(f"Selection limit exceeded: {placement_key}")
        unknown_ids = set(identifiers) - available_placements[placement_key]
        if unknown_ids:
            raise ValueError(f"Unknown ids for {placement_key}: {sorted(unknown_ids)}")
        selected_ids.update(identifiers)

    items = {}
    for identifier in selected_ids:
        item = dict(inventory["items"][identifier])
        item["placements"] = [
            dict(placement)
            for placement in item["placements"]
            if f"{placement['category_id']}/{placement['subcategory_id']}" in selected_placements
        ]
        items[identifier] = item

    categories = []
    for category in inventory["categories"]:
        subcategories = []
        for subcategory in category["subcategories"]:
            placement_key = f"{category['id']}/{subcategory['id']}"
            if placement_key not in selected_placements:
                continue
            selected_subcategory = dict(subcategory)
            selected_subcategory["item_ids"] = selected_placements[placement_key]
            subcategories.append(selected_subcategory)
        if subcategories:
            selected_category = dict(category)
            selected_category["subcategories"] = subcategories
            categories.append(selected_category)
    return {**inventory, "items": items, "categories": categories}


def primary_taxonomy(item, taxonomy):
    for placement in item["placements"]:
        category = taxonomy.get(placement["category_id"])
        if category and placement["subcategory_id"] in category["subcategories"]:
            return category["subcategories"][placement["subcategory_id"]]
    raise ValueError(f"No taxonomy for {item['id']}")


def build_editorial(inventory, taxonomy, translations, overrides):
    editorial = {}
    for identifier, item in inventory["items"].items():
        override = overrides.get(identifier, {})
        tax = primary_taxonomy(item, taxonomy)
        translation = translations.get(identifier, {})
        summary = override.get("summary_ru") or shorten(translation.get("summary_ru"))
        review_status = override.get("review_status")
        if override:
            review_status = review_status or "reviewed"
        elif summary:
            review_status = "source_based_machine_assisted"
        else:
            review_status = "needs_description"
        editorial[identifier] = {
            "display_name": clean_text(override.get("display_name")) or item["name"],
            "homepage_url": override.get("homepage_url") or item["homepage_url"],
            "type": override.get("type") or tax["type"],
            "summary_ru": summary,
            "role_ru": clean_text(override.get("role_ru")),
            "placement_roles": override.get("placement_roles", {}),
            "fact_source": override.get("fact_source") or translation.get("fact_source") or item["homepage_url"],
            "source_kind": translation.get("source_kind", "unavailable"),
            "review_status": review_status,
            "note": override.get("note", ""),
        }
    return editorial


def card_text(
    identifier,
    item,
    editorial,
    full=True,
    primary_location=None,
    category_id=None,
    subcategory_id=None,
):
    entry = editorial[identifier]
    title = entry["display_name"]
    homepage_url = entry.get("homepage_url")
    if homepage_url:
        title = f"[{title}]({homepage_url})"
    if not full:
        placement_key = f"{category_id}/{subcategory_id}"
        placement_role = entry.get("placement_roles", {}).get(placement_key, "")
        role_text = f" {placement_role}" if placement_role else ""
        return (
            f"#### {title}\n\n*Повторное размещение.{role_text} "
            f"Основное описание: [{entry['display_name']}](#item-{primary_location}).*\n"
        )
    metadata = entry["type"]
    if item.get("cncf_status") in STATUS_RU:
        metadata += f" · проект CNCF {STATUS_RU[item['cncf_status']]}"
    if entry["review_status"] == "needs_review":
        metadata += " · требует дополнительной проверки"
    lines = [f'<a id="item-{identifier}"></a>', f"#### {title}", "", f"*{metadata}*", ""]
    if entry["summary_ru"]:
        lines.append(entry["summary_ru"])
    else:
        lines.append(
            f"В зафиксированном источнике отсутствует краткое описание {entry['display_name']}. "
            "Назначение требует редакционного уточнения по первичным источникам."
        )
    if entry["role_ru"]:
        lines.extend(["", entry["role_ru"]])
    lines.append("")
    return "\n".join(lines)


def build_article(inventory, taxonomy, editorial, introduction, conclusion, report):
    output = [replace_placeholders(introduction, inventory, report).rstrip(), ""]
    included_categories = []
    for category in inventory["categories"]:
        subcategories = [s for s in category["subcategories"] if s["item_ids"]]
        if not subcategories:
            continue
        included_categories.append((category, subcategories))
    output.extend(["## Содержание каталога", ""])
    for index, (category, _) in enumerate(included_categories, 1):
        title = taxonomy[category["id"]]["title_ru"]
        output.append(f"{index}. [{title}](#category-{category['id']})")
    output.append("")

    described_ids = set()
    category_number = 0
    for category, subcategories in included_categories:
        category_number += 1
        tax_category = taxonomy[category["id"]]
        output.extend(
            [
                f'<a id="category-{category["id"]}"></a>',
                f'## {category_number}. {tax_category["title_ru"]}',
                "",
                tax_category["summary"],
                "",
            ]
        )
        for subcategory in subcategories:
            tax_subcategory = tax_category["subcategories"][subcategory["id"]]
            output.extend(
                [
                    f'### {tax_subcategory["title_ru"]}',
                    "",
                    tax_subcategory["summary"],
                    "",
                    f"*Технологий в этом размещении: {len(subcategory['item_ids'])}.*",
                    "",
                ]
            )
            for identifier in subcategory["item_ids"]:
                item = inventory["items"][identifier]
                full = identifier not in described_ids
                primary_location = next(
                    (
                        p["category_id"]
                        for p in item["placements"]
                        if p["category_id"] in taxonomy
                    ),
                    category["id"],
                )
                output.append(
                    card_text(
                        identifier,
                        item,
                        editorial,
                        full=full,
                        primary_location=identifier,
                        category_id=category["id"],
                        subcategory_id=subcategory["id"],
                    )
                )
                described_ids.add(identifier)
    output.extend([replace_placeholders(conclusion, inventory, report).rstrip(), ""])
    return "\n".join(output)


def build_report(inventory, editorial):
    statuses = Counter(entry["review_status"] for entry in editorial.values())
    source_kinds = Counter(entry["source_kind"] for entry in editorial.values())
    summaries = [entry["summary_ru"] for entry in editorial.values()]
    words = sum(len(re.findall(r"\w+", summary, re.UNICODE)) for summary in summaries)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "technologies": len(inventory["items"]),
        "review_statuses": dict(statuses),
        "description_sources": dict(source_kinds),
        "summary_words": words,
        "missing_descriptions": [
            identifier
            for identifier, entry in editorial.items()
            if not entry["summary_ru"]
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--editorial-output", type=Path)
    parser.add_argument("--report-output", type=Path)
    args = parser.parse_args()
    root = args.root
    inventory = json.loads((root / "data/inventory.json").read_text())
    taxonomy = json.loads((root / "content/taxonomy.ru.json").read_text())
    translations = load_json(root / "data/translations.ru.json", {})
    overrides_document = load_json(root / "content/overrides.ru.json", {})
    overrides = overrides_document.get("items", overrides_document)
    quality_overrides = load_json(root / "content/quality-overrides.ru.json", {})
    overrides.update(quality_overrides.get("items", quality_overrides))
    unknown_overrides = set(overrides) - set(inventory["items"])
    if unknown_overrides:
        raise ValueError(f"Unknown override ids: {sorted(unknown_overrides)}")

    selection = load_json(args.selection, {}) if args.selection else None
    if selection:
        inventory = select_inventory(inventory, selection)
    editorial = build_editorial(inventory, taxonomy, translations, overrides)
    editorial_path = args.editorial_output or root / "data/editorial.ru.json"
    editorial_path.write_text(json.dumps(editorial, ensure_ascii=False, indent=2) + "\n")
    inventory_report = json.loads((root / "reports/inventory.json").read_text())
    if selection:
        inventory_report = dict(inventory_report)
        inventory_report["technology_placements"] = sum(
            len(subcategory["item_ids"])
            for category in inventory["categories"]
            for subcategory in category["subcategories"]
        )
    introduction = (root / "content/introduction.md").read_text()
    if selection and selection.get("document_title"):
        introduction = re.sub(
            r"\A# [^\n]+", f"# {selection['document_title']}", introduction, count=1
        )
    if selection and selection.get("note_ru"):
        marker = "\n## CNCF Landscape"
        if marker not in introduction:
            raise ValueError("Cannot find insertion point for selection note")
        introduction = introduction.replace(marker, f"\n{selection['note_ru']}\n{marker}", 1)
    article = build_article(
        inventory,
        taxonomy,
        editorial,
        introduction,
        (root / "content/conclusion.md").read_text(),
        inventory_report,
    )
    output_path = args.output or root / "article.md"
    output_path.write_text(article)
    report = build_report(inventory, editorial)
    report_path = args.report_output or root / "reports/article.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
