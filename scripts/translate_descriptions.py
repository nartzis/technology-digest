#!/usr/bin/env python3

import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

USER_AGENT = "technology-digest/1.0"


def translate(text):
    query = urlencode(
        {
            "client": "gtx",
            "sl": "auto",
            "tl": "ru",
            "dt": "t",
            "q": text,
        }
    )
    request = Request(
        "https://translate.googleapis.com/translate_a/single?" + query,
        headers={"User-Agent": USER_AGENT},
    )
    last_error = None
    for attempt in range(5):
        try:
            with urlopen(request, timeout=25) as response:
                data = json.load(response)
            return "".join(part[0] for part in data[0]).strip()
        except Exception as error:
            last_error = error
            time.sleep(1.5 * (attempt + 1))
    raise last_error


def clean_original(text, source_url):
    text = " ".join((text or "").split()).strip()
    if source_url and "github.com" in source_url:
        text = re.sub(
            r"\s+Contribute to\s+\S+\s+development by creating an account on GitHub\.?$",
            "",
            text,
        )
        text = text.split(" - GitHub - ")[0]
        text = re.sub(r"\s+-\s+[^\s/]+/[^\s/]+$", "", text)
    return text.strip()


def source_text(item, enrichment):
    if item.get("source_description"):
        return item["source_description"], item["homepage_url"], "landscape"
    metadata = enrichment.get(item["id"], {})
    if metadata.get("description"):
        description = clean_original(metadata["description"], metadata.get("source_url"))
        return description, metadata["source_url"], "homepage_metadata"
    return "", item.get("homepage_url"), "unavailable"


def translate_item(item, enrichment):
    original, fact_source, source_kind = source_text(item, enrichment)
    result = {
        "id": item["id"],
        "original": original,
        "fact_source": fact_source,
        "source_kind": source_kind,
        "translated_at": datetime.now(timezone.utc).isoformat(),
        "summary_ru": "",
        "error": None,
    }
    if original:
        try:
            result["summary_ru"] = translate(original)
        except Exception as error:
            result["error"] = f"{type(error).__name__}: {error}"
    return result


def save(path, results):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inventory", type=Path)
    parser.add_argument("enrichment", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    inventory = json.loads(args.inventory.read_text())
    enrichment = json.loads(args.enrichment.read_text())
    results = json.loads(args.output.read_text()) if args.output.exists() else {}
    results = {
        identifier: value
        for identifier, value in results.items()
        if identifier in inventory["items"]
    }
    pending = []
    for item in inventory["items"].values():
        original, _, _ = source_text(item, enrichment)
        cached = results.get(item["id"])
        if not cached or cached.get("original") != original or (
            original and not cached.get("summary_ru")
        ):
            pending.append(item)
    print(f"Translating {len(pending)} items; cached: {len(results)}", flush=True)
    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(translate_item, item, enrichment): item for item in pending
        }
        for future in as_completed(futures):
            item = futures[future]
            try:
                result = future.result()
            except Exception as error:
                result = {
                    "id": item["id"],
                    "original": "",
                    "fact_source": item.get("homepage_url"),
                    "source_kind": "unavailable",
                    "translated_at": datetime.now(timezone.utc).isoformat(),
                    "summary_ru": "",
                    "error": f"worker: {type(error).__name__}: {error}",
                }
            results[item["id"]] = result
            completed += 1
            if completed % 10 == 0:
                save(args.output, results)
                print(f"Processed {completed}/{len(pending)}", flush=True)
    results = dict(sorted(results.items()))
    save(args.output, results)
    translated = sum(bool(value.get("summary_ru")) for value in results.values())
    errors = sum(bool(value.get("error")) for value in results.values())
    print(f"Translations available: {translated}/{len(results)}; errors: {errors}")


if __name__ == "__main__":
    main()
