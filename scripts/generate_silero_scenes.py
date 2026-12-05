#!/usr/bin/env python3

import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np
import soundfile as sf
import torch


def load_splitter(path):
    spec = importlib.util.spec_from_file_location("saytxt", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.split_text


def main():
    parser = argparse.ArgumentParser(description="Поабзацная генерация Silero с таймкодами сцен")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--master-output", type=Path, required=True)
    parser.add_argument("--manifest-output", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--saytxt", type=Path, required=True)
    parser.add_argument("--voice", default="xenia")
    parser.add_argument("--sample-rate", type=int, default=48000)
    args = parser.parse_args()

    split_text = load_splitter(args.saytxt)
    text = args.input.read_text(encoding="utf-8-sig").strip()
    chunks = split_text(text)
    if not chunks:
        raise SystemExit("В файле нет текста.")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.master_output.parent.mkdir(parents=True, exist_ok=True)
    args.manifest_output.parent.mkdir(parents=True, exist_ok=True)

    print("Загрузка Silero...", flush=True)
    model = torch.package.PackageImporter(str(args.model)).load_pickle("tts_models", "model")
    model.to(torch.device("cpu"))

    silence = np.zeros(args.sample_rate // 4, dtype=np.float32)
    scenes = []
    start = 0.0
    with sf.SoundFile(
        args.master_output,
        mode="w",
        samplerate=args.sample_rate,
        channels=1,
        subtype="PCM_16",
    ) as master:
        for index, chunk in enumerate(chunks, 1):
            print(f"Сцена {index}/{len(chunks)}", flush=True)
            audio = model.apply_tts(
                text=chunk,
                speaker=args.voice,
                sample_rate=args.sample_rate,
            ).detach().cpu().numpy()
            segment = np.concatenate((audio, silence))
            filename = f"scene-{index:03d}.wav"
            path = args.output_dir / filename
            sf.write(path, segment, args.sample_rate, subtype="PCM_16")
            master.write(segment)
            duration = len(segment) / args.sample_rate
            scenes.append({
                "index": index,
                "id": f"scene-{index:03d}",
                "text_tts": chunk,
                "audio": str(path.resolve()),
                "start_seconds": round(start, 6),
                "duration_seconds": round(duration, 6),
            })
            start += duration

    manifest = {
        "engine": "silero",
        "model": "v5_6_ru",
        "voice": args.voice,
        "sample_rate": args.sample_rate,
        "master_audio": str(args.master_output.resolve()),
        "duration_seconds": round(start, 6),
        "scenes": scenes,
    }
    args.manifest_output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"scenes": len(scenes), "duration_seconds": round(start, 3)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
