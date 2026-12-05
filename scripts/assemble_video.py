#!/usr/bin/env python3

import argparse
import json
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Сборка видео из ffconcat-кадров и WAV-мастера")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preset", default="medium")
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--title", default="Технологический инструментальный дайджест — пилот")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-y", "-loglevel", "warning",
            "-f", "concat", "-safe", "0", "-i", manifest["concat"],
            "-i", manifest["master_audio"],
            "-vf", f"fps={manifest['fps']},format=yuv420p",
            "-c:v", "libx264", "-preset", args.preset,
            "-crf", str(args.crf), "-tune", "stillimage",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", "-t", str(manifest["duration_seconds"]),
            "-metadata", f"title={args.title}",
            str(args.output),
        ],
        check=True,
    )
    print(f"Готово: {args.output}")


if __name__ == "__main__":
    main()
