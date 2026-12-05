#!/usr/bin/env python3

import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from build_article import select_inventory


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--article", type=Path)
    parser.add_argument("--editorial", type=Path)
    parser.add_argument("--report-output", type=Path)
    args = parser.parse_args()
    root = args.root
    inventory = json.loads((root / "data/inventory.json").read_text())
    source_inventory = inventory
    selection = json.loads(args.selection.read_text()) if args.selection else None
    if selection:
        inventory = select_inventory(inventory, selection)
    editorial_path = args.editorial or root / "data/editorial.ru.json"
    article_path = args.article or root / "article.md"
    report_path = args.report_output or root / "reports/validation.json"
    editorial = json.loads(editorial_path.read_text())
    taxonomy = json.loads((root / "content/taxonomy.ru.json").read_text())
    translations = json.loads((root / "data/translations.ru.json").read_text())
    article = article_path.read_text()
    source = inventory["sources"][0]

    errors = []
    warnings = []
    item_ids = set(inventory["items"])
    if set(editorial) != item_ids:
        errors.append("Editorial ids do not match inventory ids")
    if not selection and set(translations) - item_ids:
        warnings.append("Translation cache contains ids absent from inventory")
    if item_ids - set(translations):
        errors.append("Translation ids do not cover inventory ids")
    if "{{" in article or "}}" in article:
        errors.append("Unresolved template placeholders in article")
    if selection:
        expected_placements = {
            f"{category['id']}/{subcategory['id']}"
            for category in source_inventory["categories"]
            if category["id"] in taxonomy
            for subcategory in category["subcategories"]
            if subcategory["item_ids"]
        }
        if set(selection["placements"]) != expected_placements:
            errors.append("Selection does not cover every populated article subcategory")

    listed_ids = []
    placement_count = 0
    for category in inventory["categories"]:
        populated = [s for s in category["subcategories"] if s["item_ids"]]
        if not populated:
            continue
        if category["id"] not in taxonomy:
            errors.append(f"Missing category taxonomy: {category['id']}")
            continue
        tax_subcategories = taxonomy[category["id"]]["subcategories"]
        for subcategory in populated:
            placement_count += len(subcategory["item_ids"])
            if subcategory["id"] not in tax_subcategories:
                errors.append(
                    f"Missing subcategory taxonomy: {category['id']}/{subcategory['id']}"
                )
            listed_ids.extend(subcategory["item_ids"])
    if set(listed_ids) != item_ids:
        errors.append("Article category placements do not cover inventory exactly")
    anchors = set(re.findall(r'<a id="([^"]+)"></a>', article))
    for target in re.findall(r"\]\(#([^)]+)\)", article):
        if target not in anchors:
            errors.append(f"Broken internal link: {target}")
    expected_repeats = placement_count - len(item_ids)
    actual_repeats = article.count("*Повторное размещение.")
    if actual_repeats != expected_repeats:
        errors.append(
            f"Repeat placement count mismatch: expected {expected_repeats}, got {actual_repeats}"
        )
    for identifier in sorted(item_ids):
        anchor_count = article.count(f'<a id="item-{identifier}"></a>')
        if anchor_count != 1:
            errors.append(f"Full card anchor count for {identifier}: {anchor_count}")
        entry = editorial.get(identifier, {})
        summary = entry.get("summary_ru", "")
        if not summary:
            errors.append(f"Missing description: {identifier}")
        elif len(summary) < 20:
            warnings.append(f"Very short description: {identifier}")
        if len(summary) > 540:
            warnings.append(f"Long description: {identifier}: {len(summary)}")
        if summary and not re.search(r"[А-Яа-яЁё]", summary):
            warnings.append(f"No Cyrillic text in description: {identifier}")
        if re.search(
            r"(?i)официальный сайт|пример сайта|описание будет|документация для|"
            r"метатег|не имеет коляски|хотите узнать больше|\bапач\b",
            summary,
        ):
            warnings.append(f"Generic or malformed description: {identifier}")
        if summary.endswith("…"):
            warnings.append(f"Truncated description: {identifier}")
        fact_source = entry.get("fact_source") or ""
        if fact_source and not fact_source.startswith(("http://", "https://")):
            errors.append(f"Invalid fact source: {identifier}: {fact_source}")
        homepage_url = entry.get("homepage_url") or ""
        if homepage_url and not homepage_url.startswith(("http://", "https://")):
            errors.append(f"Invalid homepage: {identifier}: {homepage_url}")
        valid_placements = {
            f"{placement['category_id']}/{placement['subcategory_id']}"
            for placement in inventory["items"][identifier]["placements"]
        }
        placement_roles = entry.get("placement_roles", {})
        for placement_key, role in placement_roles.items():
            if placement_key not in valid_placements:
                errors.append(f"Unknown placement role: {identifier}: {placement_key}")
            if not re.sub(r"\s+", "", role or ""):
                errors.append(f"Empty placement role: {identifier}: {placement_key}")
        if entry.get("review_status") == "needs_description":
            errors.append(f"Editorial review still required: {identifier}")
        if translations.get(identifier, {}).get("error"):
            errors.append(f"Translation error: {identifier}")

    summaries = defaultdict(list)
    for identifier, entry in editorial.items():
        normalized = re.sub(r"\s+", " ", entry.get("summary_ru", "").casefold()).strip()
        if normalized:
            summaries[normalized].append(identifier)
    duplicate_summaries = [
        identifiers for identifiers in summaries.values() if len(identifiers) > 1
    ]
    for identifiers in duplicate_summaries:
        warnings.append(f"Duplicate descriptions: {', '.join(identifiers)}")

    language_pattern = re.compile(
        r"Узнайте|Узнать|Скачать|нашими|нового поколения|"
        r"корпоративного уровня|сервисной сетки|периферийный и сервисный",
        re.IGNORECASE,
    )
    language_review_candidates = {}
    for identifier, entry in editorial.items():
        matches = sorted(set(language_pattern.findall(entry.get("summary_ru", ""))))
        if matches:
            language_review_candidates[identifier] = matches

    article_words = len(re.findall(r"\w+", article, re.UNICODE))
    report = {
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "source_commit": source["commit"],
        "technologies": len(item_ids),
        "placements": placement_count,
        "full_cards": article.count('<a id="item-'),
        "article_words": article_words,
        "estimated_audio_minutes_at_130_wpm": round(article_words / 130, 1),
        "review_statuses": dict(
            Counter(entry["review_status"] for entry in editorial.values())
        ),
        "description_sources": dict(
            Counter(entry["source_kind"] for entry in editorial.values())
        ),
        "duplicate_description_groups": duplicate_summaries,
        "language_review_candidates": language_review_candidates,
        "errors": errors,
        "warnings": warnings,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key not in ("errors", "warnings", "duplicate_description_groups")}, ensure_ascii=False, indent=2))
    print(f"Errors: {len(errors)}; warnings: {len(warnings)}")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
