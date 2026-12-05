#!/usr/bin/env python3

import argparse
import json
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1920
HEIGHT = 1080
BG = "#0B1020"
PANEL = "#151E32"
PANEL_ALT = "#1B2740"
TEXT = "#F4F7FB"
MUTED = "#AAB6CA"
ACCENT = "#62E2C2"
BLUE = "#7695FF"
PURPLE = "#B99AFF"
DARK = "#111827"
FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
LOGOS = {
    "containerd": "containerd.svg",
    "runc": "oci-runc.svg",
    "cri-o": "cri-o.svg",
    "podman-container-tools": "podman.svg",
    "kata-containers": "kata.svg",
    "kubernetes": "kubernetes.svg",
}
PRODUCT_NAMES = {
    "containerd": "containerd",
    "runc": "runc",
    "cri-o": "CRI-O",
    "podman-container-tools": "Podman\nContainer Tools",
    "kata-containers": "Kata\nContainers",
    "kubernetes": "Kubernetes",
}
MAP_STAGES = [
    "Подготовить\nсреду",
    "Запустить\nнагрузки",
    "Управлять\nсистемой",
    "Создать и\nдоставить",
    "Предоставить\nплатформу",
    "Наблюдать\nи проверять",
    "Добавить\nспециализации",
]


@lru_cache(maxsize=None)
def font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REGULAR, size)


def wrap(draw, text, face, max_width):
    lines = []
    for paragraph in text.splitlines() or [""]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            candidate = current + " " + word
            if draw.textlength(candidate, font=face) <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def text_block(draw, xy, text, face, color, max_width, line_gap=12, anchor=None):
    x, y = xy
    lines = wrap(draw, text, face, max_width)
    line_height = face.size + line_gap
    for line in lines:
        draw.text((x, y), line, font=face, fill=color, anchor=anchor)
        y += line_height
    return y


def base_scene(scene, index, total):
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    draw.ellipse((1510, -330, 2130, 290), fill="#111B31")
    draw.ellipse((-250, 850, 250, 1350), fill="#10243A")
    draw.text((96, 48), scene.get("eyebrow", ""), font=font(25, True), fill=ACCENT)
    draw.text((1824, 48), "CNCF LANDSCAPE • ПИЛОТ", font=font(22), fill=MUTED, anchor="ra")
    draw.line((96, 103, 1824, 103), fill="#29344A", width=2)
    draw.line((96, 1001, 1824, 1001), fill="#29344A", width=2)
    progress = 96 + (1824 - 96) * index / total
    draw.line((96, 1001, progress, 1001), fill=ACCENT, width=4)
    draw.text((96, 1023), "ТЕХНОЛОГИЧЕСКИЙ ДАЙДЖЕСТ", font=font(20), fill=MUTED)
    draw.text((1824, 1023), f"{index:02d} / {total:02d}", font=font(20, True), fill=MUTED, anchor="ra")
    return image, draw


def title(draw, value, size=60, y=145, max_width=1600):
    return text_block(draw, (96, y), value, font(size, True), TEXT, max_width, line_gap=14)


def footnote(draw, value, y=894):
    if value:
        text_block(draw, (96, y), value, font(27), MUTED, 1728, line_gap=8)


def points(draw, values, x=96, y=350, max_width=1650, size=39, gap=34, color=TEXT):
    face = font(size)
    for value in values:
        draw.ellipse((x, y + size // 2 - 5, x + 12, y + size // 2 + 7), fill=ACCENT)
        end_y = text_block(draw, (x + 38, y), value, face, color, max_width - 38, line_gap=10)
        y = end_y + gap
    return y


def prepare_logos(source_dir, cache_dir):
    cache_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for identifier, filename in LOGOS.items():
        source = source_dir / filename
        output = cache_dir / f"{identifier}.png"
        subprocess.run(
            ["inkscape", str(source), f"--export-filename={output}", "--export-width=600"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        paths[identifier] = output
    return paths


def paste_logo(image, logo_paths, identifier, box, padding=18):
    if identifier not in logo_paths:
        return
    logo = Image.open(logo_paths[identifier]).convert("RGBA")
    x, y, width, height = box
    logo.thumbnail((max(1, width - 2 * padding), max(1, height - 2 * padding)), Image.Resampling.LANCZOS)
    px = x + (width - logo.width) // 2
    py = y + (height - logo.height) // 2
    image.paste(logo, (px, py), logo)


def render_cover(image, draw, scene):
    draw.rounded_rectangle((96, 214, 124, 676), radius=14, fill=ACCENT)
    text_block(draw, (160, 238), scene["title"], font(76, True), TEXT, 1450, line_gap=14)
    text_block(draw, (160, 725), scene["subtitle"], font(35), MUTED, 1460, line_gap=12)
    draw.rounded_rectangle((1420, 770, 1824, 862), radius=28, fill=PANEL_ALT)
    draw.text((1622, 816), "СЛУШАТЬ • СМОТРЕТЬ • ВСПОМИНАТЬ", font=font(19, True), fill=ACCENT, anchor="mm")


def render_points(image, draw, scene):
    title(draw, scene["title"], size=65)
    points(draw, scene["points"], y=340, size=43, gap=46)
    footnote(draw, scene.get("footnote"), y=884)


def render_map(image, draw, scene):
    title(draw, scene["title"], size=58, y=134)
    if scene.get("subtitle"):
        text_block(draw, (96, 211), scene["subtitle"], font(28), MUTED, 1600)
    start_y = 300 if scene.get("subtitle") else 260
    card_width = 414
    card_height = 154
    for number, label in enumerate(MAP_STAGES, 1):
        row = 0 if number <= 4 else 1
        column = (number - 1) % 4
        x = 96 + column * 438
        y = start_y + row * 182
        active = scene.get("active") == number
        fill = "#1C3C42" if active else PANEL
        outline = ACCENT if active else "#29344A"
        draw.rounded_rectangle((x, y, x + card_width, y + card_height), radius=24, fill=fill, outline=outline, width=3 if active else 2)
        draw.text((x + 24, y + 24), f"{number:02d}", font=font(23, True), fill=ACCENT if active else BLUE)
        text_block(draw, (x + 82, y + 21), label, font(28, True), TEXT, card_width - 105, line_gap=6)
    if scene.get("points"):
        points(draw, scene["points"], y=705, size=30, gap=20)


def render_flow(image, draw, scene, logo_paths, example=False):
    title(draw, scene["title"], size=58)
    nodes = scene["nodes"]
    count = len(nodes)
    gap = 80
    node_width = (1728 - gap * (count - 1)) // count
    node_height = 286
    y = 390
    for index, label in enumerate(nodes):
        x = 96 + index * (node_width + gap)
        draw.rounded_rectangle((x, y, x + node_width, y + node_height), radius=28, fill=PANEL, outline="#344563", width=2)
        logo_id = None
        if example and index == 0:
            logo_id = "kubernetes"
        elif example and index == 2:
            logo_id = "containerd"
        if logo_id:
            draw.rounded_rectangle((x + 45, y + 25, x + node_width - 45, y + 133), radius=16, fill="#FFFFFF")
            paste_logo(image, logo_paths, logo_id, (x + 45, y + 25, node_width - 90, 108))
            text_y = y + 154
        else:
            draw.ellipse((x + node_width // 2 - 20, y + 38, x + node_width // 2 + 20, y + 78), fill=ACCENT if index == 1 else BLUE)
            text_y = y + 118
        lines = wrap(draw, label, font(30, True), node_width - 40)
        for line in lines:
            draw.text((x + node_width // 2, text_y), line, font=font(30, True), fill=TEXT, anchor="ma")
            text_y += 42
        if index < count - 1:
            arrow_x = x + node_width + 18
            arrow_y = y + node_height // 2
            draw.line((arrow_x, arrow_y, arrow_x + gap - 36, arrow_y), fill=ACCENT, width=5)
            draw.polygon([(arrow_x + gap - 36, arrow_y - 11), (arrow_x + gap - 36, arrow_y + 11), (arrow_x + gap - 20, arrow_y)], fill=ACCENT)
    footnote(draw, scene.get("footnote"), y=824)


def render_section(image, draw, scene):
    draw.rounded_rectangle((96, 214, 1824, 838), radius=42, fill=PANEL)
    draw.rectangle((96, 214, 114, 838), fill=ACCENT)
    text_block(draw, (160, 312), scene["title"], font(86, True), TEXT, 1500, line_gap=14)
    text_block(draw, (160, 690), scene["subtitle"], font(36), MUTED, 1450)


def render_overview(image, draw, scene, logo_paths):
    title(draw, scene["title"], size=64)
    products = scene["products"]
    card_width = 320
    gap = 32
    y = 330
    for index, identifier in enumerate(products):
        x = 96 + index * (card_width + gap)
        draw.rounded_rectangle((x, y, x + card_width, y + 434), radius=26, fill=PANEL)
        draw.rounded_rectangle((x + 22, y + 25, x + card_width - 22, y + 253), radius=20, fill="#FFFFFF")
        paste_logo(image, logo_paths, identifier, (x + 42, y + 45, card_width - 84, 168))
        text_block(draw, (x + 24, y + 290), PRODUCT_NAMES[identifier], font(29, True), TEXT, card_width - 48, line_gap=8)
        draw.text((x + 24, y + 392), f"0{index + 1}", font=font(22, True), fill=ACCENT)


def render_product(image, draw, scene, logo_paths):
    title(draw, scene["title"], size=59 if len(scene["title"]) > 20 else 68, y=138)
    text_block(draw, (96, 226), scene["type"], font(31), MUTED, 1680)
    badge_width = int(draw.textlength(scene["badge"], font=font(23, True))) + 54
    draw.rounded_rectangle((96, 292, 96 + badge_width, 346), radius=20, fill="#1C3C42")
    draw.text((123, 307), scene["badge"], font=font(23, True), fill=ACCENT)
    draw.rounded_rectangle((96, 391, 568, 837), radius=32, fill="#FFFFFF")
    paste_logo(image, logo_paths, scene["product"], (132, 430, 400, 340))
    draw.rounded_rectangle((624, 391, 1824, 837), radius=32, fill=PANEL)
    points(draw, scene["points"], x=680, y=450, max_width=1080, size=34, gap=31)
    draw.text((680, 792), scene.get("card", ""), font=font(22, True), fill=BLUE)
    footnote(draw, scene.get("footnote"), y=890)


def render_recap(image, draw, scene):
    title(draw, scene["title"], size=62)
    for index, (name, role) in enumerate(scene["items"]):
        column = index % 2
        row = index // 2
        x = 96 + column * 882
        y = 274 + row * 192
        draw.rounded_rectangle((x, y, x + 846, y + 158), radius=24, fill=PANEL)
        draw.text((x + 28, y + 26), name, font=font(31, True), fill=ACCENT if column == 0 else BLUE)
        text_block(draw, (x + 310, y + 27), role, font(28), TEXT, 505, line_gap=7)
    footnote(draw, scene.get("footnote"), y=882)


def main():
    parser = argparse.ArgumentParser(description="Рендеринг Full HD сцен пилотного видео")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--scenes", type=Path, default=Path("content/video-pilot-scenes.json"))
    parser.add_argument("--audio-manifest", type=Path, default=Path("video/pilot/audio-manifest.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("video/pilot"))
    args = parser.parse_args()
    root = args.root
    scene_path = args.scenes if args.scenes.is_absolute() else root / args.scenes
    audio_path = args.audio_manifest if args.audio_manifest.is_absolute() else root / args.audio_manifest
    output_dir = args.output_dir if args.output_dir.is_absolute() else root / args.output_dir
    scenes = json.loads(scene_path.read_text())
    audio_manifest = json.loads(audio_path.read_text())
    if len(scenes) != len(audio_manifest["scenes"]):
        raise ValueError(f"Количество сцен не совпадает: {len(scenes)} и {len(audio_manifest['scenes'])}")

    frames_dir = output_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    logo_paths = prepare_logos(root / "sources/cncf-landscape/hosted_logos", output_dir / "logos")
    rendered = []
    for index, (scene, audio) in enumerate(zip(scenes, audio_manifest["scenes"]), 1):
        image, draw = base_scene(scene, index, len(scenes))
        kind = scene["kind"]
        if kind == "cover":
            render_cover(image, draw, scene)
        elif kind == "points":
            render_points(image, draw, scene)
        elif kind == "map":
            render_map(image, draw, scene)
        elif kind in ("flow", "example"):
            render_flow(image, draw, scene, logo_paths, example=kind == "example")
        elif kind == "section":
            render_section(image, draw, scene)
        elif kind == "overview":
            render_overview(image, draw, scene, logo_paths)
        elif kind == "product":
            render_product(image, draw, scene, logo_paths)
        elif kind == "recap":
            render_recap(image, draw, scene)
        else:
            raise ValueError(f"Неизвестный тип сцены: {kind}")
        frame = frames_dir / f"scene-{index:03d}.png"
        image.save(frame, optimize=True)
        rendered.append({**audio, "visual": scene, "frame": str(frame.resolve())})
        print(f"Кадр {index}/{len(scenes)}", flush=True)

    concat_path = output_dir / "frames.ffconcat"
    lines = ["ffconcat version 1.0"]
    for scene in rendered:
        lines.extend([f"file '{scene['frame']}'", f"duration {scene['duration_seconds']:.6f}"])
    lines.append(f"file '{rendered[-1]['frame']}'")
    concat_path.write_text("\n".join(lines) + "\n")

    manifest = {
        "width": WIDTH,
        "height": HEIGHT,
        "fps": 30,
        "duration_seconds": audio_manifest["duration_seconds"],
        "master_audio": audio_manifest["master_audio"],
        "concat": str(concat_path.resolve()),
        "scenes": rendered,
    }
    manifest_path = output_dir / "scenes.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"frames": len(rendered), "manifest": str(manifest_path), "concat": str(concat_path)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
