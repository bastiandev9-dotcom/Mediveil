"""Benchmark embedding methods over one or more medical images.

Examples:
    & .\\.venv\\Scripts\\python.exe backend\\tools\\benchmark.py `
      --npz data\\pneumoniamnist_128.npz --size 1024 --images 3

    & .\\.venv\\Scripts\\python.exe backend\\tools\\benchmark.py `
      --dir docs --size 1024 --images 1 --attacks jpeg70,resize80,crop10
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import medical, metrics  # noqa: E402

RECORD = {
    "name": "Budi Fiktif",
    "medical_record_id": "RM-2026-001",
    "age": 55,
    "sex": "L",
    "diagnosis": "Pneumonia lobus kanan",
    "lab_results": "Leukosit 12.000",
    "notes": "Data fiktif untuk pengujian",
}
MESSAGE = json.dumps(RECORD, ensure_ascii=False, separators=(",", ":"))
SUPPORTED = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


def load_images(args) -> list[tuple[str, Image.Image]]:
    if args.npz:
        with np.load(args.npz) as data:
            key = f"{args.split}_images"
            if key not in data:
                raise SystemExit(f"'{key}' tidak ada di {args.npz}")
            arr = data[key][: args.images]
        images = []
        for i, item in enumerate(arr):
            if item.ndim == 4 and item.shape[-1] == 1:
                item = item[..., 0]
            img = Image.fromarray(item, "RGB" if item.ndim == 3 else "L")
            if args.size:
                img = img.resize((args.size, args.size), Image.BICUBIC)
            images.append((f"{Path(args.npz).stem}_{i:02d}", img))
        return images

    if args.dir:
        files = [
            p for p in sorted(Path(args.dir).iterdir()) if p.suffix.lower() in SUPPORTED
        ][: args.images]
        images = []
        for path in files:
            img = Image.open(path)
            if args.size:
                img = img.resize((args.size, args.size), Image.BICUBIC)
            images.append((path.stem, img.convert("RGB" if img.mode == "RGB" else "L")))
        return images

    raise SystemExit("pakai --npz <file> atau --dir <folder>")


def apply_attack(name: str, img: Image.Image) -> Image.Image:
    if name == "none":
        return img
    if name.startswith("jpeg"):
        quality = int(name[4:])
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        buf.seek(0)
        return Image.open(buf).convert(img.mode)
    if name.startswith("resize"):
        scale = int(name[6:]) / 100.0
        small = img.resize(
            (max(1, int(img.width * scale)), max(1, int(img.height * scale))),
            Image.BILINEAR,
        )
        return small.resize(img.size, Image.BILINEAR)
    if name.startswith("crop"):
        pct = int(name[4:]) / 100.0
        dx, dy = int(img.width * pct), int(img.height * pct)
        cut = img.crop((dx, dy, img.width - dx, img.height - dy))
        canvas = Image.new(img.mode, img.size, 0)
        canvas.paste(cut, ((img.width - cut.width) // 2, (img.height - cut.height) // 2))
        return canvas
    if name.startswith("gauss"):
        sigma = float(name[5:])
        arr = np.asarray(img).astype(np.float64)
        noise = np.random.default_rng(3).normal(0, sigma, arr.shape)
        return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8), img.mode)
    if name.startswith("salt"):
        amount = float(name[4:]) / 100.0
        arr = np.asarray(img).copy()
        rng = np.random.default_rng(5)
        pick = rng.random(arr.shape[:2])
        arr[pick < amount / 2] = 0
        arr[pick > 1 - amount / 2] = 255
        return Image.fromarray(arr, img.mode)
    raise ValueError(f"serangan tidak dikenal: {name}")


FIELDS = [
    "image",
    "method",
    "attack",
    "capacity_bits",
    "used_bits",
    "bpp",
    "psnr",
    "mse",
    "ssim",
    "embed_ms",
    "extract_ms",
    "extract_ok",
    "hash_valid",
    "ber",
    "error",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--npz", help="file MedMNIST .npz")
    parser.add_argument("--dir", help="folder berisi gambar")
    parser.add_argument("--split", default="test")
    parser.add_argument("--images", type=int, default=3)
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--methods", default="lsb,pvd,hybrid,dct-qim")
    parser.add_argument("--attacks", default="none,jpeg70,resize80,crop10")
    parser.add_argument("--parity", type=int, default=128)
    parser.add_argument("--password", default="")
    parser.add_argument("--out", default="results/benchmark")
    args = parser.parse_args()

    images = load_images(args)
    if not images:
        raise SystemExit("tidak ada citra")
    method_names = [m.strip() for m in args.methods.split(",") if m.strip()]
    attack_names = [a.strip() for a in args.attacks.split(",") if a.strip()]
    password = args.password or None

    rows: list[dict] = []
    for image_name, image in images:
        for method in method_names:
            try:
                t0 = time.perf_counter()
                emb = medical.embed_message(
                    image, MESSAGE, password, method, args.parity
                )
                embed_ms = (time.perf_counter() - t0) * 1000.0
            except ValueError as exc:
                rows.append(
                    {
                        "image": image_name,
                        "method": method,
                        "attack": "none",
                        "capacity_bits": 0,
                        "used_bits": 0,
                        "bpp": 0.0,
                        "psnr": None,
                        "mse": None,
                        "ssim": None,
                        "embed_ms": 0.0,
                        "extract_ms": 0.0,
                        "extract_ok": False,
                        "hash_valid": False,
                        "ber": None,
                        "error": str(exc),
                    }
                )
                continue

            quality = metrics.image_metrics(image, emb.stego)
            for attack in attack_names:
                attacked = apply_attack(attack, emb.stego)
                t1 = time.perf_counter()
                ext = medical.extract_message(attacked, password, method)
                extract_ms = (time.perf_counter() - t1) * 1000.0
                ber = (
                    metrics.bit_error_rate(MESSAGE.encode(), ext.plaintext)
                    if ext.plaintext is not None
                    else None
                )
                rows.append(
                    {
                        "image": image_name,
                        "method": method,
                        "attack": attack,
                        "capacity_bits": emb.capacity_bits,
                        "used_bits": emb.used_bits,
                        "bpp": emb.used_bits / (image.width * image.height),
                        "psnr": quality["psnr"],
                        "mse": quality["mse"],
                        "ssim": quality["ssim"],
                        "embed_ms": embed_ms,
                        "extract_ms": extract_ms,
                        "extract_ok": ext.ok,
                        "hash_valid": ext.hash_ok,
                        "ber": ber,
                        "error": ext.error,
                    }
                )

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out) / stamp
    out_dir.mkdir(parents=True, exist_ok=True)

    with (out_dir / "benchmark.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["method"], row["attack"])].append(row)

    lines = [
        "# Benchmark MediVeil",
        "",
        f"- Waktu: {datetime.now().isoformat(timespec='seconds')}",
        f"- Jumlah citra: {len(images)}",
        f"- Metode: {', '.join(method_names)}",
        f"- Serangan: {', '.join(attack_names)}",
        f"- Parity RS: {args.parity}",
        "",
        "| Metode | Serangan | n | PSNR | SSIM | Hash OK | BER rata-rata |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for (method, attack), items in sorted(grouped.items()):
        psnrs = [r["psnr"] for r in items if r["psnr"] is not None]
        ssims = [r["ssim"] for r in items if r["ssim"] is not None]
        bers = [r["ber"] for r in items if r["ber"] is not None]
        hash_rate = np.mean([bool(r["hash_valid"]) for r in items])
        lines.append(
            "| {m} | {a} | {n} | {p} | {s} | {h:.0%} | {b} |".format(
                m=method,
                a=attack,
                n=len(items),
                p="-" if not psnrs else f"{np.mean(psnrs):.1f} dB",
                s="-" if not ssims else f"{np.mean(ssims):.4f}",
                h=hash_rate,
                b="-" if not bers else f"{np.mean(bers) * 100:.2f}%",
            )
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Selesai. Output di: {out_dir}")
    print("\n".join(lines[7:]))


if __name__ == "__main__":
    main()
