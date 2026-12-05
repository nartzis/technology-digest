#!/usr/bin/env python3

import argparse
import json
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

import render_video_pilot as base


def base_scene(scene, index, total):
    image = Image.new("RGB", (base.WIDTH, base.HEIGHT), base.BG)
    draw = ImageDraw.Draw(image)
    draw.ellipse((1510, -330, 2130, 290), fill="#111B31")
    draw.ellipse((-250, 850, 250, 1350), fill="#10243A")
    draw.text((96, 48), scene.get("eyebrow", ""), font=base.font(25, True), fill=base.ACCENT)
    draw.text((1824, 48), "CNCF LANDSCAPE • КРАТКИЙ ВАРИАНТ", font=base.font(22), fill=base.MUTED, anchor="ra")
    draw.line((96, 103, 1824, 103), fill="#29344A", width=2)
    draw.line((96, 1001, 1824, 1001), fill="#29344A", width=2)
    progress = 96 + (1824 - 96) * index / total
    draw.line((96, 1001, progress, 1001), fill=base.ACCENT, width=4)
    draw.text((96, 1023), "ТЕХНОЛОГИЧЕСКИЙ ДАЙДЖЕСТ", font=base.font(20), fill=base.MUTED)
    draw.text((1824, 1023), f"{index:03d} / {total:03d}", font=base.font(20, True), fill=base.MUTED, anchor="ra")
    return image, draw


def placeholder_logo(identifier, output):
    image = Image.new("RGBA", (600, 320), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((130, 30, 470, 290), radius=60, fill="#E8F7F3")
    draw.text((300, 160), identifier.replace("-", " ")[:16], font=base.font(42, True), fill="#173B39", anchor="mm")
    image.save(output)


def prepare_logos(inventory, scenes, source_dir, cache_dir):
    cache_dir.mkdir(parents=True, exist_ok=True)
    identifiers = {scene["product"] for scene in scenes if scene["kind"] == "product"}
    identifiers.update(
        identifier
        for scene in scenes
        if scene["kind"] == "overview"
        for identifier in scene["products"]
    )
    identifiers.update(("kubernetes", "containerd"))
    paths = {}
    missing = []
    for number, identifier in enumerate(sorted(identifiers), 1):
        item = inventory["items"].get(identifier, {})
        filename = item.get("logo")
        output = cache_dir / f"{identifier}.png"
        source = source_dir / filename if filename else None
        if output.exists():
            paths[identifier] = output
            continue
        try:
            if not source or not source.exists():
                raise FileNotFoundError(str(source))
            if source.suffix.lower() == ".svg":
                subprocess.run(
                    ["inkscape", str(source), f"--export-filename={output}", "--export-width=600"],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                Image.open(source).convert("RGBA").save(output)
            paths[identifier] = output
        except Exception:
            placeholder_logo(identifier, output)
            paths[identifier] = output
            missing.append(identifier)
        if number % 50 == 0:
            print(f"Логотипы: {number}/{len(identifiers)}", flush=True)
    return paths, missing


def render_text(image, draw, scene):
    base.title(draw, scene["title"], size=62)
    size = 39
    while size > 27:
        lines = base.wrap(draw, scene["body"], base.font(size), 1640)
        if len(lines) * (size + 13) <= 560:
            break
        size -= 2
    base.text_block(draw, (112, 290), scene["body"], base.font(size), base.TEXT, 1640, line_gap=13)


def render_section(image, draw, scene):
    draw.rounded_rectangle((96, 214, 1824, 838), radius=42, fill=base.PANEL)
    draw.rectangle((96, 214, 114, 838), fill=base.ACCENT)
    length = len(scene["title"])
    size = 86 if length <= 30 else 74 if length <= 48 else 62
    end_y = base.text_block(draw, (160, 300), scene["title"], base.font(size, True), base.TEXT, 1500, line_gap=14)
    subtitle_y = min(max(690, end_y + 50), 758)
    base.text_block(draw, (160, subtitle_y), scene["subtitle"], base.font(34), base.MUTED, 1450)


def render_overview(image, draw, scene, logo_paths, editorial):
    base.title(draw, scene["title"], size=62)
    base.text_block(draw, (96, 222), scene["subtitle"], base.font(27), base.MUTED, 1690)
    products = scene["products"]
    count = len(products)
    gap = 32
    card_width = min(320, (1728 - gap * (count - 1)) // count)
    total_width = card_width * count + gap * (count - 1)
    start_x = 96 + (1728 - total_width) // 2
    y = 340
    for index, identifier in enumerate(products):
        x = start_x + index * (card_width + gap)
        draw.rounded_rectangle((x, y, x + card_width, y + 434), radius=26, fill=base.PANEL)
        draw.rounded_rectangle((x + 22, y + 25, x + card_width - 22, y + 253), radius=20, fill="#FFFFFF")
        base.paste_logo(image, logo_paths, identifier, (x + 42, y + 45, card_width - 84, 168))
        name = editorial[identifier]["display_name"]
        name_size = 29 if len(name) <= 24 else 25
        base.text_block(draw, (x + 24, y + 286), name, base.font(name_size, True), base.TEXT, card_width - 48, line_gap=8)
        draw.text((x + 24, y + 392), f"{index + 1:02d}", font=base.font(22, True), fill=base.ACCENT)


def render_product(image, draw, scene, logo_paths):
    length = len(scene["title"])
    title_size = 68 if length <= 20 else 58 if length <= 36 else 49 if length <= 58 else 42
    title_end = base.text_block(draw, (96, 126), scene["title"], base.font(title_size, True), base.TEXT, 1690, line_gap=10)
    type_y = max(218, title_end + 8)
    type_end = base.text_block(draw, (96, type_y), scene["type"], base.font(29), base.MUTED, 1680, line_gap=7)
    badge_y = type_end + 16
    badge_width = int(draw.textlength(scene["badge"], font=base.font(23, True))) + 54
    draw.rounded_rectangle((96, badge_y, 96 + badge_width, badge_y + 54), radius=20, fill="#1C3C42")
    draw.text((123, badge_y + 15), scene["badge"], font=base.font(23, True), fill=base.ACCENT)
    main_y = max(391, badge_y + 74)
    if main_y > 448:
        raise ValueError(f"Слишком длинный заголовок карточки: {scene['title']}")
    draw.rounded_rectangle((96, main_y, 568, 837), radius=32, fill="#FFFFFF")
    logo_height = 340 if main_y <= 410 else 280
    base.paste_logo(image, logo_paths, scene["product"], (132, main_y + 39, 400, logo_height))
    draw.rounded_rectangle((624, main_y, 1824, 837), radius=32, fill=base.PANEL)
    point_y = main_y + 55
    point_values = scene["points"]
    point_size = 34
    while point_size > 24:
        heights = [
            len(base.wrap(draw, value, base.font(point_size), 1042)) * (point_size + 10) + 31
            for value in point_values
        ]
        if sum(heights) <= 780 - point_y:
            break
        point_size -= 2
    base.points(draw, point_values, x=680, y=point_y, max_width=1080, size=point_size, gap=31)
    draw.text((680, 792), scene.get("card", ""), font=base.font(22, True), fill=base.BLUE)
    base.footnote(draw, scene.get("footnote"), y=890)


def directory_layout(draw, names, columns, rows):
    column_width = 1728 // columns
    cell_height = 570 / rows
    for size in range(32 if columns == 1 else 29 if columns == 2 else 27, 19, -1):
        line_sets = [
            base.wrap(draw, name, base.font(size), column_width - 44)
            for name in names
        ]
        if max(len(lines) for lines in line_sets) * (size + 6) <= cell_height - 6:
            return size, line_sets, column_width, cell_height
    return 20, line_sets, column_width, cell_height


def render_directory(image, draw, scene):
    base.title(draw, scene["title"], size=58)
    base.text_block(draw, (96, 218), scene["subtitle"], base.font(26), base.MUTED, 1690)
    names = scene["names"]
    columns = 1 if len(names) <= 5 else 2 if len(names) <= 12 else 3
    rows = math.ceil(len(names) / columns)
    size, line_sets, column_width, cell_height = directory_layout(draw, names, columns, rows)
    for index, (name, lines) in enumerate(zip(names, line_sets)):
        column = index // rows
        row = index % rows
        x = 96 + column * column_width
        y = 278 + row * cell_height
        draw.text((x, y + 2), f"{index + 1:02d}", font=base.font(18, True), fill=base.ACCENT)
        text_y = y
        for line in lines:
            draw.text((x + 38, text_y), line, font=base.font(size), fill=base.TEXT)
            text_y += size + 6
    base.footnote(draw, scene["footnote"], y=894)


def render_scene(scene, index, total, logo_paths, editorial):
    image, draw = base_scene(scene, index, total)
    kind = scene["kind"]
    if kind == "cover":
        base.render_cover(image, draw, scene)
    elif kind == "points":
        base.render_points(image, draw, scene)
    elif kind == "map":
        base.render_map(image, draw, scene)
    elif kind in ("flow", "example"):
        base.render_flow(image, draw, scene, logo_paths, example=kind == "example")
    elif kind == "section":
        render_section(image, draw, scene)
    elif kind == "text":
        render_text(image, draw, scene)
    elif kind == "overview":
        render_overview(image, draw, scene, logo_paths, editorial)
    elif kind == "product":
        render_product(image, draw, scene, logo_paths)
    elif kind == "directory":
        render_directory(image, draw, scene)
    else:
        raise ValueError(f"Неизвестный тип сцены: {kind}")
    return image


def parse_indices(value, maximum):
    indices = set()
    for part in value.split(","):
        if "-" in part:
            start, end = (int(number) for number in part.split("-", 1))
            indices.update(range(start, end + 1))
        else:
            indices.add(int(part))
    if not indices or min(indices) < 1 or max(indices) > maximum:
        raise ValueError("Некорректные номера сцен")
    return sorted(indices)


def main():
    parser = argparse.ArgumentParser(description="Рендеринг Full HD сцен короткого видео")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--scenes", type=Path, default=Path("content/video-short-scenes.json"))
    parser.add_argument("--audio-manifest", type=Path, default=Path("video/short/audio-manifest.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("video/short"))
    parser.add_argument("--preview-indices")
    args = parser.parse_args()
    root = args.root
    scene_path = args.scenes if args.scenes.is_absolute() else root / args.scenes
    audio_path = args.audio_manifest if args.audio_manifest.is_absolute() else root / args.audio_manifest
    output_dir = args.output_dir if args.output_dir.is_absolute() else root / args.output_dir
    scenes = json.loads(scene_path.read_text())
    inventory = json.loads((root / "data/inventory.json").read_text())
    editorial = json.loads((root / "data/editorial-short.ru.json").read_text())
    frames_dir = output_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    logo_paths, missing = prepare_logos(inventory, scenes, root / "sources/cncf-landscape/hosted_logos", output_dir / "logos")
    (output_dir / "logo-report.json").write_text(json.dumps({
        "logos": len(logo_paths),
        "placeholders": missing,
    }, ensure_ascii=False, indent=2) + "\n")

    if args.preview_indices:
        indices = parse_indices(args.preview_indices, len(scenes))
        for index in indices:
            frame = frames_dir / f"scene-{index:03d}.png"
            render_scene(scenes[index - 1], index, len(scenes), logo_paths, editorial).save(frame, optimize=True)
            print(f"Предпросмотр {index}: {frame}", flush=True)
        return

    audio_manifest = json.loads(audio_path.read_text())
    if len(scenes) != len(audio_manifest["scenes"]):
        raise ValueError(f"Количество сцен не совпадает: {len(scenes)} и {len(audio_manifest['scenes'])}")
    rendered = []
    for index, (scene, audio) in enumerate(zip(scenes, audio_manifest["scenes"]), 1):
        if scene["silent"] != audio["silent"]:
            raise ValueError(f"Тип аудиосцены не совпадает: {index}")
        frame = frames_dir / f"scene-{index:03d}.png"
        render_scene(scene, index, len(scenes), logo_paths, editorial).save(frame, optimize=True)
        rendered.append({**audio, "visual": scene, "frame": str(frame.resolve())})
        if index % 25 == 0 or index == len(scenes):
            print(f"Кадр {index}/{len(scenes)}", flush=True)

    concat_path = output_dir / "frames.ffconcat"
    lines = ["ffconcat version 1.0"]
    for scene in rendered:
        lines.extend([f"file '{scene['frame']}'", f"duration {scene['duration_seconds']:.6f}"])
    lines.append(f"file '{rendered[-1]['frame']}'")
    concat_path.write_text("\n".join(lines) + "\n")
    manifest = {
        "width": base.WIDTH,
        "height": base.HEIGHT,
        "fps": 30,
        "duration_seconds": audio_manifest["duration_seconds"],
        "spoken_duration_seconds": audio_manifest["spoken_duration_seconds"],
        "master_audio": audio_manifest["master_audio"],
        "spoken_master_audio": audio_manifest["spoken_master_audio"],
        "concat": str(concat_path.resolve()),
        "scenes": rendered,
    }
    manifest_path = output_dir / "scenes.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"frames": len(rendered), "manifest": str(manifest_path), "concat": str(concat_path)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
