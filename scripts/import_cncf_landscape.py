#!/usr/bin/env python3

import argparse
import hashlib
import json
import re
import subprocess
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import yaml

SOURCE_ID = "cncf-landscape"
ORGANIZATION_SUBCATEGORIES = {
    ("Special", "Kubernetes Certified Service Provider"),
    ("Special", "Kubernetes and Cloud Native Training Partner"),
}


def slugify(value):
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return value or "item"


def normalize_url(value):
    if not value:
        return ""
    parts = urlsplit(value.strip())
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = parts.port
    if port and port not in (80, 443):
        host = f"{host}:{port}"
    path = parts.path.rstrip("/")
    return urlunsplit(("", host, path, "", ""))


DEEPFLOW_HOMEPAGES = {
    "deepflow.yunshan.net/community.html",
    "deepflow.io",
}


def canonical_key(item):
    name = item["name"].casefold()
    homepage = normalize_url(item.get("homepage_url"))
    if name == "deepflow" and homepage.removeprefix("//") in DEEPFLOW_HOMEPAGES:
        return "name:deepflow|homepage:deepflow.io"
    if homepage:
        return f"name:{name}|homepage:{homepage}"
    repository = normalize_url(item.get("repo_url"))
    if repository:
        return f"name:{name}|repository:{repository}"
    return f"name:{name}"


def item_id(name, key, used_ids):
    base = slugify(name)
    candidate = base
    if candidate in used_ids and used_ids[candidate] != key:
        suffix = hashlib.sha1(key.encode()).hexdigest()[:8]
        candidate = f"{base}-{suffix}"
    used_ids[candidate] = key
    return candidate


def load_source(root):
    document = yaml.safe_load((root / "landscape.yml").read_text())
    commit = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    commit_date = subprocess.check_output(
        ["git", "-C", str(root), "log", "-1", "--format=%cI"], text=True
    ).strip()
    return document, {
        "id": SOURCE_ID,
        "repository": "https://github.com/cncf/landscape",
        "landscape_url": "https://landscape.cncf.io/",
        "commit": commit,
        "commit_date": commit_date,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "data_file": "landscape.yml",
        "license": "CC-BY-4.0 or Apache-2.0; see source README for exceptions",
    }


def build_inventory(root):
    document, source = load_source(root)
    categories = []
    category_lookup = {}
    records = []
    excluded = Counter()

    for category in document["landscape"]:
        category_record = {
            "id": slugify(category["name"]),
            "name": category["name"],
            "subcategories": [],
        }
        categories.append(category_record)
        for subcategory in category.get("subcategories") or []:
            subcategory_record = {
                "id": slugify(subcategory["name"]),
                "name": subcategory["name"],
                "item_ids": [],
            }
            category_record["subcategories"].append(subcategory_record)
            category_lookup[(category["name"], subcategory["name"])] = subcategory_record
            for item in subcategory.get("items") or []:
                placement = {
                    "category_id": category_record["id"],
                    "subcategory_id": subcategory_record["id"],
                    "category": category["name"],
                    "subcategory": subcategory["name"],
                }
                if category["name"] == "CNCF Members" or (
                    category["name"], subcategory["name"]
                ) in ORGANIZATION_SUBCATEGORIES:
                    excluded["organizations"] += 1
                elif item.get("project") == "archived":
                    excluded["archived"] += 1
                else:
                    records.append((item, placement))

    used_ids = {}
    items = {}
    conflicts = []
    for item, placement in records:
        key = canonical_key(item)
        identifier = item_id(item["name"], key, used_ids)
        if identifier not in items:
            items[identifier] = {
                "id": identifier,
                "name": item["name"],
                "homepage_url": item.get("homepage_url"),
                "repository_url": item.get("repo_url"),
                "logo": item.get("logo"),
                "cncf_status": item.get("project"),
                "open_source": item.get("open_source"),
                "source_description": item.get("description"),
                "placements": [],
                "source_refs": [],
            }
        target = items[identifier]
        if identifier == "deepflow" and normalize_url(item.get("homepage_url")).removeprefix("//") == "deepflow.io":
            target["homepage_url"] = item["homepage_url"]
            target["repository_url"] = item.get("repo_url")
            target["source_description"] = item.get("description")
        if target["name"].casefold() != item["name"].casefold():
            conflicts.append({"id": identifier, "names": [target["name"], item["name"]]})
        for field, source_field in (
            ("homepage_url", "homepage_url"),
            ("repository_url", "repo_url"),
            ("logo", "logo"),
            ("source_description", "description"),
        ):
            if not target.get(field) and item.get(source_field):
                target[field] = item[source_field]
        if target.get("cncf_status") in (None, "archived") and item.get("project"):
            target["cncf_status"] = item["project"]
        if target.get("open_source") is None and item.get("open_source") is not None:
            target["open_source"] = item["open_source"]

        placements = [placement]
        for path in item.get("second_path") or []:
            names = [part.strip() for part in path.split("/", 1)]
            if len(names) != 2:
                conflicts.append({"id": identifier, "invalid_second_path": path})
                continue
            category_name, subcategory_name = names
            if (category_name, subcategory_name) not in category_lookup:
                conflicts.append({"id": identifier, "unknown_second_path": path})
                continue
            placements.append(
                {
                    "category_id": slugify(category_name),
                    "subcategory_id": slugify(subcategory_name),
                    "category": category_name,
                    "subcategory": subcategory_name,
                    "secondary": True,
                }
            )
        for candidate in placements:
            existing_index = next(
                (
                    index
                    for index, existing in enumerate(target["placements"])
                    if existing["category_id"] == candidate["category_id"]
                    and existing["subcategory_id"] == candidate["subcategory_id"]
                ),
                None,
            )
            if existing_index is None:
                target["placements"].append(candidate)
            elif not candidate.get("secondary"):
                target["placements"][existing_index] = candidate
        source_ref = {
            "source_id": SOURCE_ID,
            "commit": source["commit"],
            "name": item["name"],
            "homepage_url": item.get("homepage_url"),
            "repository_url": item.get("repo_url"),
        }
        if source_ref not in target["source_refs"]:
            target["source_refs"].append(source_ref)

    for item in items.values():
        for placement in item["placements"]:
            key = (placement["category"], placement["subcategory"])
            subcategory = category_lookup.get(key)
            if subcategory is None:
                continue
            if (placement["category"], placement["subcategory"]) in ORGANIZATION_SUBCATEGORIES:
                continue
            if item["id"] not in subcategory["item_ids"]:
                subcategory["item_ids"].append(item["id"])

    for category in categories:
        for subcategory in category["subcategories"]:
            subcategory["item_ids"].sort(
                key=lambda identifier: items[identifier]["name"].casefold()
            )

    items = dict(sorted(items.items()))
    primary_keys = {canonical_key(item) for item, _ in records}
    report = {
        "source": source,
        "categories_total": len(categories),
        "subcategories_total": sum(len(c["subcategories"]) for c in categories),
        "primary_records_in_source": sum(
            len(s.get("items") or [])
            for c in document["landscape"]
            for s in c.get("subcategories") or []
        ),
        "included_primary_records": len(records),
        "excluded_primary_records": dict(excluded),
        "unique_technologies": len(items),
        "unique_primary_keys": len(primary_keys),
        "technology_placements": sum(len(i["placements"]) for i in items.values()),
        "items_with_source_description": sum(
            bool(i["source_description"]) for i in items.values()
        ),
        "items_without_source_description": sum(
            not i["source_description"] for i in items.values()
        ),
        "cncf_statuses": dict(
            Counter(i["cncf_status"] or "not_cncf" for i in items.values())
        ),
        "merge_conflicts": conflicts,
    }
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": [source],
        "categories": categories,
        "items": items,
    }, report


def write_report(report, path):
    lines = [
        "# Инвентарь CNCF Landscape",
        "",
        f"- Commit: `{report['source']['commit']}`",
        f"- Дата commit: {report['source']['commit_date']}",
        f"- Разделов: {report['categories_total']}",
        f"- Подразделов: {report['subcategories_total']}",
        f"- Основных записей в источнике: {report['primary_records_in_source']}",
        f"- Исключено организаций: {report['excluded_primary_records'].get('organizations', 0)}",
        f"- Исключено архивных проектов: {report['excluded_primary_records'].get('archived', 0)}",
        f"- Уникальных технологий: {report['unique_technologies']}",
        f"- Размещений технологий с учётом second_path: {report['technology_placements']}",
        f"- С исходным описанием: {report['items_with_source_description']}",
        f"- Без исходного описания: {report['items_without_source_description']}",
        "",
        "## Статусы CNCF",
        "",
    ]
    for status, count in sorted(report["cncf_statuses"].items()):
        lines.append(f"- {status}: {count}")
    lines.extend(["", "## Конфликты объединения", ""])
    if report["merge_conflicts"]:
        for conflict in report["merge_conflicts"]:
            lines.append(f"- `{json.dumps(conflict, ensure_ascii=False)}`")
    else:
        lines.append("Не обнаружены.")
    path.write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source_root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--report-json", type=Path, required=True)
    args = parser.parse_args()

    inventory, report = build_inventory(args.source_root.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(inventory, ensure_ascii=False, indent=2) + "\n"
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    write_report(report, args.report)
    args.report_json.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
