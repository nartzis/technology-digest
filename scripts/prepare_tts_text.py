#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path


def apply_pronunciation(text, entries):
    result = text
    replacements = {}
    for name in sorted(entries, key=len, reverse=True):
        pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
        result, count = pattern.subn(entries[name], result)
        if count:
            replacements[name] = count
    return result, replacements


def main():
    parser = argparse.ArgumentParser(description="Подготовка TXT для Silero с русскими фонетическими подстановками")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dictionary", type=Path, default=Path("content/pronunciation.ru.json"))
    args = parser.parse_args()

    text = args.input.read_text(encoding="utf-8-sig")
    entries = json.loads(args.dictionary.read_text(encoding="utf-8"))["entries"]
    result, replacements = apply_pronunciation(text, entries)
    result = re.sub(
        r"(^|[.!?…]\s+)([a-zа-яё])",
        lambda match: match.group(1) + match.group(2).upper(),
        result,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result, encoding="utf-8")
    print(json.dumps({
        "input": str(args.input),
        "output": str(args.output),
        "characters": len(result),
        "replaced_occurrences": sum(replacements.values()),
        "replacements": replacements,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
