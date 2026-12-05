#!/usr/bin/env python3

import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

USER_AGENT = "technology-digest/1.0 (+https://github.com/cncf/landscape)"
MAX_BYTES = 1_500_000


class MetadataParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.descriptions = []
        self.title_parts = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        attributes = {key.lower(): value for key, value in attrs}
        if tag.lower() == "title":
            self.in_title = True
        if tag.lower() != "meta":
            return
        key = (attributes.get("property") or attributes.get("name") or "").lower()
        content = attributes.get("content")
        if content and key in ("description", "og:description", "twitter:description"):
            self.descriptions.append(content.strip())

    def handle_endtag(self, tag):
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)


def clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def fetch_metadata(url):
    started = time.monotonic()
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=15) as response:
        content_type = response.headers.get_content_type()
        charset = response.headers.get_content_charset() or "utf-8"
        body = response.read(MAX_BYTES)
        final_url = response.url
    if content_type not in ("text/html", "application/xhtml+xml"):
        raise ValueError(f"unsupported content type: {content_type}")
    parser = MetadataParser()
    parser.feed(body.decode(charset, errors="replace"))
    description = clean(parser.descriptions[0] if parser.descriptions else "")
    title = clean("".join(parser.title_parts))
    return {
        "source_url": final_url,
        "title": title,
        "description": description,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }


def enrich_item(item):
    errors = []
    candidates = [item.get("homepage_url"), item.get("repository_url")]
    for url in dict.fromkeys(value for value in candidates if value):
        if not url.startswith(("http://", "https://")):
            continue
        try:
            metadata = fetch_metadata(url)
        except Exception as error:
            errors.append(f"{url}: {type(error).__name__}: {error}")
            continue
        metadata.update(
            {
                "id": item["id"],
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "errors": errors,
            }
        )
        if metadata["description"]:
            return metadata
    return {
        "id": item["id"],
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source_url": None,
        "title": "",
        "description": "",
        "errors": errors,
    }


def save(path, results):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inventory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    inventory = json.loads(args.inventory.read_text())
    results = json.loads(args.output.read_text()) if args.output.exists() else {}
    results = {
        identifier: value
        for identifier, value in results.items()
        if identifier in inventory["items"]
    }
    pending = [
        item
        for item in inventory["items"].values()
        if not item.get("source_description") and item["id"] not in results
    ]
    print(f"Enriching {len(pending)} items; cached: {len(results)}", flush=True)
    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(enrich_item, item): item for item in pending}
        for future in as_completed(futures):
            item = futures[future]
            try:
                result = future.result()
            except Exception as error:
                result = {
                    "id": item["id"],
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "source_url": None,
                    "title": "",
                    "description": "",
                    "errors": [f"worker: {type(error).__name__}: {error}"],
                }
            results[item["id"]] = result
            completed += 1
            if completed % 10 == 0:
                save(args.output, results)
                print(f"Processed {completed}/{len(pending)}", flush=True)
    results = dict(sorted(results.items()))
    save(args.output, results)
    with_description = sum(bool(value.get("description")) for value in results.values())
    print(f"Metadata descriptions available: {with_description}/{len(results)}")


if __name__ == "__main__":
    main()
