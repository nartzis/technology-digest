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
    parser = argparse.ArgumentParser(description="Генерация полной озвучки и тишины для видеосцен")
    parser.add_argument("--scenes", type=Path, default=Path("content/video-short-scenes.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("audio/short-scenes"))
    parser.add_argument("--master-output", type=Path, default=Path("audio/short-runtime-silero-v5_6-xenia.wav"))
    parser.add_argument("--spoken-master-output", type=Path, default=Path("audio/short-spoken-silero-v5_6-xenia.wav"))
    parser.add_argument("--manifest-output", type=Path, default=Path("video/short/audio-manifest.json"))
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--saytxt", type=Path, required=True)
    parser.add_argument("--voice", default="xenia")
    parser.add_argument("--sample-rate", type=int, default=48000)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    scenes = json.loads(args.scenes.read_text())
    split_text = load_splitter(args.saytxt)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.master_output.parent.mkdir(parents=True, exist_ok=True)
    args.spoken_master_output.parent.mkdir(parents=True, exist_ok=True)
    args.manifest_output.parent.mkdir(parents=True, exist_ok=True)

    pending = []
    for index, scene in enumerate(scenes, 1):
        path = args.output_dir / f"scene-{index:03d}.wav"
        if not scene["silent"] and not (args.resume and path.exists()):
            pending.append(index)

    model = None
    if pending:
        print("Загрузка Silero...", flush=True)
        model = torch.package.PackageImporter(str(args.model)).load_pickle("tts_models", "model")
        model.to(torch.device("cpu"))

    silence = np.zeros(args.sample_rate // 4, dtype=np.float32)
    for index, scene in enumerate(scenes, 1):
        path = args.output_dir / f"scene-{index:03d}.wav"
        if args.resume and path.exists():
            print(f"Сцена {index}/{len(scenes)} — уже готова", flush=True)
            continue
        print(f"Сцена {index}/{len(scenes)}", flush=True)
        if scene["silent"]:
            audio = np.zeros(round(scene["duration_seconds"] * args.sample_rate), dtype=np.float32)
        else:
            pieces = []
            for chunk in split_text(scene["text_tts"]):
                pieces.append(model.apply_tts(
                    text=chunk,
                    speaker=args.voice,
                    sample_rate=args.sample_rate,
                ).detach().cpu().numpy())
                pieces.append(silence)
            if not pieces:
                raise ValueError(f"Пустой текст в сцене {index}")
            audio = np.concatenate(pieces)
        sf.write(path, audio, args.sample_rate, subtype="PCM_16")

    rendered = []
    start = 0.0
    spoken_duration = 0.0
    with sf.SoundFile(
        args.master_output,
        mode="w",
        samplerate=args.sample_rate,
        channels=1,
        subtype="PCM_16",
    ) as master, sf.SoundFile(
        args.spoken_master_output,
        mode="w",
        samplerate=args.sample_rate,
        channels=1,
        subtype="PCM_16",
    ) as spoken_master:
        for index, scene in enumerate(scenes, 1):
            path = args.output_dir / f"scene-{index:03d}.wav"
            audio, sample_rate = sf.read(path, dtype="float32")
            if sample_rate != args.sample_rate or audio.ndim != 1 or not len(audio):
                raise ValueError(f"Некорректный WAV: {path}")
            master.write(audio)
            if not scene["silent"]:
                spoken_master.write(audio)
            duration = len(audio) / args.sample_rate
            entry = {
                "index": index,
                "id": f"scene-{index:03d}",
                "silent": scene["silent"],
                "audio": str(path.resolve()),
                "start_seconds": round(start, 6),
                "duration_seconds": round(duration, 6),
            }
            if not scene["silent"]:
                entry["text_tts"] = scene["text_tts"]
                spoken_duration += duration
            rendered.append(entry)
            start += duration

    manifest = {
        "engine": "silero",
        "model": "v5_6_ru",
        "voice": args.voice,
        "sample_rate": args.sample_rate,
        "master_audio": str(args.master_output.resolve()),
        "spoken_master_audio": str(args.spoken_master_output.resolve()),
        "duration_seconds": round(start, 6),
        "spoken_duration_seconds": round(spoken_duration, 6),
        "scenes": rendered,
    }
    args.manifest_output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({
        "scenes": len(scenes),
        "spoken_scenes": sum(not scene["silent"] for scene in scenes),
        "silent_scenes": sum(scene["silent"] for scene in scenes),
        "duration_seconds": round(start, 3),
        "spoken_duration_seconds": round(spoken_duration, 3),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
