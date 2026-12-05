#!/usr/bin/env python3

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path


def load_json(path):
    return json.loads(path.read_text())


def write_json_atomic(path, document):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, path)


def article_order(inventory):
    identifiers = []
    seen = set()
    for category in inventory["categories"]:
        for subcategory in category["subcategories"]:
            for identifier in subcategory["item_ids"]:
                if identifier not in seen:
                    identifiers.append(identifier)
                    seen.add(identifier)
    if seen != set(inventory["items"]):
        raise ValueError("Article order does not cover the inventory exactly")
    return identifiers


def build_card(identifier, inventory, editorial, translations):
    item = inventory["items"][identifier]
    current = editorial[identifier]
    translation = translations.get(identifier, {})
    placements = []
    for placement in item["placements"]:
        placement_key = f"{placement['category_id']}/{placement['subcategory_id']}"
        placements.append(
            {
                "category_id": placement["category_id"],
                "subcategory_id": placement["subcategory_id"],
                "category": placement["category"],
                "subcategory": placement["subcategory"],
                "current_role_ru": current.get("placement_roles", {}).get(placement_key),
            }
        )
    return {
        "id": identifier,
        "source_name": item["name"],
        "current": {
            "display_name": current["display_name"],
            "homepage_url": current.get("homepage_url"),
            "type": current["type"],
            "summary_ru": current["summary_ru"],
            "role_ru": current.get("role_ru", ""),
            "review_status": current["review_status"],
        },
        "source": {
            "homepage_url": item.get("homepage_url"),
            "repository_url": item.get("repository_url"),
            "cncf_status": item.get("cncf_status"),
            "original_text": item.get("source_description") or translation.get("original") or "",
            "fact_source": current.get("fact_source") or translation.get("fact_source"),
            "source_kind": current.get("source_kind") or translation.get("source_kind"),
            "source_refs": item["source_refs"],
        },
        "placements": placements,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--batch-size", type=int, default=30)
    args = parser.parse_args()
    if args.batch_size < 1:
        raise ValueError("Batch size must be positive")

    root = args.root
    exchange = root / "review-exchange"
    inventory = load_json(root / "data/inventory.json")
    editorial = load_json(root / "data/editorial.ru.json")
    translations = load_json(root / "data/translations.ru.json")
    state = load_json(exchange / "state.json")
    source_commit = inventory["sources"][0]["commit"]
    if state["source_commit"] != source_commit:
        raise ValueError("Review state and inventory use different source commits")

    existing_requests = sorted((exchange / "requests").glob("batch-*.json"))
    assigned_ids = set()
    existing_numbers = []
    for path in existing_requests:
        request = load_json(path)
        match = re.fullmatch(r"batch-(\d+)\.json", path.name)
        if not match:
            continue
        existing_numbers.append(int(match.group(1)))
        assigned_ids.update(request["card_ids"])

    remaining = [identifier for identifier in article_order(inventory) if identifier not in assigned_ids]
    if not remaining:
        print(json.dumps({"created_batches": [], "remaining_cards": 0}, ensure_ascii=False, indent=2))
        return

    now = datetime.now(timezone.utc).isoformat()
    first_number = max(existing_numbers, default=0) + 1
    has_active_assignment = any(
        batch.get("status") in {"assigned", "in_progress"}
        for batch in state.get("batches", {}).values()
    )
    created = []
    for offset in range(0, len(remaining), args.batch_size):
        number = first_number + offset // args.batch_size
        batch_id = f"batch-{number:03d}"
        identifiers = remaining[offset : offset + args.batch_size]
        status = "pending"
        if not has_active_assignment:
            status = "assigned"
            has_active_assignment = True
        request = {
            "protocol_version": 1,
            "batch_id": batch_id,
            "status": status,
            "created_at": now,
            "source_commit": source_commit,
            "card_ids": identifiers,
            "cards": [
                build_card(identifier, inventory, editorial, translations)
                for identifier in identifiers
            ],
        }
        write_json_atomic(exchange / "requests" / f"{batch_id}.json", request)
        state["batches"][batch_id] = {
            "status": status,
            "assigned_to": "codex" if status == "assigned" else None,
            "request": f"requests/{batch_id}.json",
            "response": None,
            "card_count": len(identifiers),
            "card_ids": identifiers,
            "created_at": now,
            "updated_at": now,
        }
        created.append(
            {
                "batch_id": batch_id,
                "status": status,
                "card_count": len(identifiers),
            }
        )

    state["inventory_cards"] = len(inventory["items"])
    write_json_atomic(exchange / "state.json", state)
    print(
        json.dumps(
            {
                "created_batches": created,
                "created_batch_count": len(created),
                "created_card_count": sum(batch["card_count"] for batch in created),
                "remaining_cards": 0,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
