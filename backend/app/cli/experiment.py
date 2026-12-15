"""Experiment runner for the medical steganography case.

Runs LSB / PVD / Hybrid / Hybrid+RS over MedMNIST (or synthetic phantoms),
at several payload sizes, optionally under simulated attacks. Outputs a CSV,
an aggregated summary (Markdown + CSV), an HTML report, and diff images.

Examples:
    npm run dataset -- download --name pneumoniamnist_128
    npm run experiment -- --source synthetic --images 2 --sizes 100,500
    npm run experiment -- --images 10 --sizes 100,500,1000,max \
        --attacks jpeg90,jpeg70,resize50
"""

from __future__ import annotations

import argparse
import csv
import html
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

from app.cli.dataset import DEFAULT_DEST, REPO_ROOT, load_images
from app.core import attacks as attack_mod
from app.core import hybrid, medical, metrics, packet

BASE_RECORD = {
    "name": "Pasien Fiktif",
    "medical_record_id": "RM-EXP-001",
    "age": 47,
    "sex": "L",
    "diagnosis": "Observasi pneumonia",
    "lab_results": "Leukosit 11.500",
    "notes": "",
}

FIELDNAMES = [
    "image",
    "method",
    "ecc",
    "parity",
    "target",
    "payload_bytes",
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
    "attack",
    "header_ok",
    "ber",
    "error",
]


def synthetic_image(size: int = 128, seed: int = 1) -> Image.Image:
    """Chest-like phantom with texture, bright border, and dark lung fields."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size]
    arr = np.full((size, size), 165.0)
    left = ((xx - size * 0.36) ** 2 / (size * 0.17) ** 2 + (yy - size * 0.5) ** 2 / (size * 0.27) ** 2) < 1
    right = ((xx - size * 0.64) ** 2 / (size * 0.17) ** 2 + (yy - size * 0.5) ** 2 / (size * 0.27) ** 2) < 1
    arr[left | right] = 45.0
    arr += rng.normal(0, 6, arr.shape)
    arr[0:4, :] = 220
    arr[-4:, :] = 220
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L")


def synthetic_color_image(size: int = 128, seed: int = 1) -> Image.Image:
    """Skin-like color phantom: brown base, darker lesion, and texture."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size]
    arr = np.zeros((size, size, 3), dtype=np.float64)
    arr[..., 0] = 205
    arr[..., 1] = 160
    arr[..., 2] = 140
    lesion = ((xx - size * 0.5) ** 2 + (yy - size * 0.5) ** 2) < (size * 0.18) ** 2
    arr[lesion] = [95, 45, 40]
    arr += rng.normal(0, 8, arr.shape)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def make_record(target_bytes: int) -> dict:
    """A patient record whose JSON encoding is at least ``target_bytes``."""
    record = dict(BASE_RECORD)
    for _ in range(4):
        current = len(packet.patient_to_json(record))
        if current >= target_bytes:
            break
        record["notes"] += "x" * (target_bytes - current)
    return record


def parse_variants(text: str, parity: int) -> list[tuple[str, str, int]]:
    variants: list[tuple[str, str, int]] = []
    for token in text.split(","):
        token = token.strip().lower()
        if token == "hybrid-ecc":
            variants.append(("hybrid", "rs", parity))
        elif token in {"lsb", "pvd", "hybrid"}:
            variants.append((token, "none", 0))
        else:
            raise SystemExit(f"varian tidak dikenal: {token}")
    return variants


def variant_label(method: str, ecc: str, parity: int) -> str:
    return method if ecc == "none" else f"{method}+RS{parity}"


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in name)


def _row(
    image_name: str,
    method: str,
    ecc: str,
    parity: int,
    target: str,
    payload_bytes: int,
    out: medical.EmbedOutcome,
) -> dict:
    return {
        "image": image_name,
        "method": method,
        "ecc": ecc,
        "parity": parity,
        "target": target,
        "payload_bytes": payload_bytes,
        "capacity_bits": out.capacity_bits,
        "used_bits": out.used_bits,
        "bpp": out.bpp,
        "psnr": out.metrics["psnr"],
        "mse": out.metrics["mse"],
        "ssim": out.metrics["ssim"],
    }


def _error_row(
    image_name: str, method: str, ecc: str, parity: int, target: str, error: str
) -> dict:
    return {
        "image": image_name,
        "method": method,
        "ecc": ecc,
        "parity": parity,
        "target": target,
        "payload_bytes": 0,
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
        "attack": "none",
        "header_ok": False,
        "ber": None,
        "error": error,
    }


def _max_embedding(
    image: Image.Image,
    method: str,
    ecc: str,
    parity: int,
    password: str | None,
    roi_mode: str,
    mask_raw: bytes | None,
) -> tuple[int, dict, medical.EmbedOutcome, float] | None:
    lo, hi = 0, image.width * image.height * 2
    best: tuple[int, dict, medical.EmbedOutcome, float] | None = None
    while lo <= hi:
        mid = (lo + hi) // 2
        record = make_record(mid)
        t0 = time.perf_counter()
        try:
            out = medical.embed_record(
                image, record, password, method, roi_mode, mask_raw, ecc, parity
            )
        except (hybrid.CapacityError, ValueError):
            hi = mid - 1
        else:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            best = (mid, record, out, elapsed_ms)
            lo = mid + 1
    return best


def _run_one(
    rows: list[dict],
    image: Image.Image,
    image_name: str,
    method: str,
    ecc: str,
    parity: int,
    target: str,
    record: dict,
    out: medical.EmbedOutcome,
    password: str | None,
    roi_mode: str,
    mask_raw: bytes | None,
    attack_names: list[str],
    diff_dir: Path,
) -> None:
    plaintext = packet.patient_to_json(record)
    base = _row(image_name, method, ecc, parity, target, len(plaintext), out)

    t0 = time.perf_counter()
    ext = medical.extract_record(out.stego, password, method, roi_mode, mask_raw)
    extract_ms = (time.perf_counter() - t0) * 1000.0
    rows.append(
        {
            **base,
            "embed_ms": out.metrics.get("embed_ms", 0.0),
            "extract_ms": extract_ms,
            "extract_ok": ext.ok,
            "hash_valid": ext.hash_valid,
            "attack": "none",
            "header_ok": ext.ok,
            "ber": 0.0 if ext.ok else None,
            "error": ext.error,
        }
    )

    diff_path = diff_dir / f"{_safe(image_name)}_{method}_{ecc}{parity}_{target}.png"
    diff_path.write_bytes(metrics.diff_png(image, out.stego))

    for name in attack_names:
        result = medical.run_attacks(
            out.stego, plaintext, password, method, roi_mode, mask_raw, [name]
        )[0]
        rows.append(
            {
                **base,
                "embed_ms": out.metrics.get("embed_ms", 0.0),
                "extract_ms": result.elapsed_ms,
                "extract_ok": result.header_ok,
                "hash_valid": result.hash_valid,
                "attack": name,
                "header_ok": result.header_ok,
                "ber": result.ber,
                "error": result.error,
            }
        )


def run(args: argparse.Namespace) -> Path:
    password = args.password or None

    if args.mask and args.roi == "manual":
        mask_raw = Path(args.mask).read_bytes()
    elif args.roi == "manual":
        raise SystemExit("--roi manual membutuhkan --mask <file.png>")
    else:
        mask_raw = None

    if args.source == "synthetic":
        images = [
            synthetic_image(args.size, args.seed + i) for i in range(args.images)
        ]
        names = [f"synthetic_{i:02d}" for i in range(len(images))]
    elif args.source == "synthetic-color":
        images = [
            synthetic_color_image(args.size, args.seed + i)
            for i in range(args.images)
        ]
        names = [f"synthetic_color_{i:02d}" for i in range(len(images))]
    else:
        images = load_images(args.dataset, Path(args.dest), args.split, args.images)
        names = [f"{args.dataset}_{args.split}_{i:02d}" for i in range(len(images))]

    if not images:
        raise SystemExit("tidak ada citra yang dimuat")

    variants = parse_variants(args.methods, args.parity)
    sizes = [s.strip() for s in args.sizes.split(",") if s.strip()]
    for size in sizes:
        if size != "max":
            int(size)  # validate early
    attack_names = [a.strip() for a in args.attacks.split(",") if a.strip()]
    for name in attack_names:
        if name not in attack_mod.ATTACKS:
            raise SystemExit(f"serangan tidak dikenal: {name}")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out) / stamp
    diff_dir = out_dir / "diffs"
    diff_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    for image, name in zip(images, names):
        for method, ecc, parity in variants:
            for target in sizes:
                if target == "max":
                    best = _max_embedding(
                        image, method, ecc, parity, password, args.roi, mask_raw
                    )
                    if best is None:
                        rows.append(
                            _error_row(
                                name, method, ecc, parity, target,
                                "payload tidak muat di citra ini",
                            )
                        )
                        continue
                    _, record, out, embed_ms = best
                else:
                    record = make_record(int(target))
                    t0 = time.perf_counter()
                    try:
                        out = medical.embed_record(
                            image, record, password, method, args.roi, mask_raw,
                            ecc, parity,
                        )
                    except (hybrid.CapacityError, ValueError) as exc:
                        rows.append(
                            _error_row(name, method, ecc, parity, target, str(exc))
                        )
                        continue
                    embed_ms = (time.perf_counter() - t0) * 1000.0

                out.metrics["embed_ms"] = embed_ms
                _run_one(
                    rows, image, name, method, ecc, parity, target, record, out,
                    password, args.roi, mask_raw, attack_names, diff_dir,
                )

    with (out_dir / "experiment.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    summary = aggregate(rows, variants)
    write_summary(summary, rows, args, out_dir)
    write_html(summary, args, out_dir, variants)
    print(f"\nSelesai. Output di: {out_dir}")
    print(f"  experiment.csv  ({len(rows)} baris)")
    print("  summary.md, summary.csv, report.html, diffs/")
    return out_dir


def aggregate(
    rows: list[dict], variants: list[tuple[str, str, int]]
) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        key = (
            row["method"], row["ecc"], row["parity"],
            row["target"], row["attack"],
        )
        groups[key].append(row)

    order = {variant_label(m, e, p): i for i, (m, e, p) in enumerate(variants)}

    def _mean(values: list[float]) -> float | None:
        return float(np.mean(values)) if values else None

    summary = []
    for (method, ecc, parity, target, attack), items in groups.items():
        psnr = [r["psnr"] for r in items if r["psnr"] is not None and np.isfinite(float(r["psnr"]))]
        ssim = [r["ssim"] for r in items if r["ssim"] is not None]
        bers = [r["ber"] for r in items if r["ber"] is not None]
        summary.append(
            {
                "variant": variant_label(method, ecc, parity),
                "method": method,
                "ecc": ecc,
                "parity": parity,
                "target": target,
                "attack": attack,
                "n": len(items),
                "psnr": _mean(psnr),
                "ssim": _mean(ssim),
                "ber": _mean(bers),
                "header_rate": float(np.mean([bool(r["header_ok"]) for r in items])),
                "hash_rate": float(np.mean([bool(r["hash_valid"]) for r in items])),
                "bpp": _mean([r["bpp"] for r in items if r["bpp"]]),
                "capacity": _mean([r["capacity_bits"] for r in items if r["capacity_bits"]]),
                "payload": _mean([r["payload_bytes"] for r in items if r["payload_bytes"]]),
                "extract_ms": _mean([r["extract_ms"] for r in items if r["extract_ms"]]),
            }
        )

    def target_key(target: str) -> tuple[int, int]:
        return (1, 0) if target == "max" else (0, int(target))

    attack_key = {name: i for i, name in enumerate(["none", *attack_mod.ATTACKS])}
    return sorted(
        summary,
        key=lambda r: (
            order.get(r["variant"], 99), target_key(r["target"]),
            attack_key.get(r["attack"], 99),
        ),
    )


SUMMARY_FIELDS = [
    "variant", "method", "ecc", "parity", "target", "attack", "n", "psnr",
    "ssim", "ber", "header_rate", "hash_rate", "bpp", "capacity", "payload",
    "extract_ms",
]


def _fmt(value, digits: int = 2, suffix: str = "") -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and not np.isfinite(value):
        return "∞"
    if isinstance(value, float):
        return f"{value:.{digits}f}{suffix}"
    return f"{value}{suffix}"


def write_summary(
    summary: list[dict], rows: list[dict], args: argparse.Namespace, out_dir: Path
) -> None:
    with (out_dir / "summary.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        writer.writerows(summary)

    lines = ["# Ringkasan Eksperimen", ""]
    lines += [
        f"- Waktu: {datetime.now().isoformat(timespec='seconds')}",
        f"- Sumber citra: {args.source}"
        + (f" ({args.dataset}, split {args.split})" if args.source == "medmnist" else f" (sintetis {args.size}x{args.size})"),
        f"- Jumlah citra: {len(set(r['image'] for r in rows))}",
        f"- Metode: {args.methods}",
        f"- Ukuran pesan: {args.sizes}",
        f"- Serangan: {args.attacks or 'tidak ada'}",
        f"- ROI: {args.roi}",
        f"- Password: {'ya' if args.password else 'tidak'}",
        "",
        "## Kualitas & kapasitas (tanpa serangan)",
        "",
        "| Varian | Target | Payload | Kapasitas | bpp | PSNR | SSIM | Ekstraksi OK |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in summary:
        if r["attack"] != "none":
            continue
        lines.append(
            "| {v} | {t} | {p} | {c} | {bpp} | {psnr} | {ssim} | {ok} |".format(
                v=r["variant"], t=r["target"], p=_fmt(r["payload"], 0),
                c=_fmt(r["capacity"], 0), bpp=_fmt(r["bpp"], 3),
                psnr=_fmt(r["psnr"], 1, " dB"), ssim=_fmt(r["ssim"], 4),
                ok=f"{r['header_rate'] * 100:.0f}%",
            )
        )

    lines += [
        "",
        "## Ketahanan",
        "",
        "| Varian | Target | Serangan | Header OK | Hash OK | BER rata-rata |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in summary:
        if r["attack"] == "none":
            continue
        lines.append(
            "| {v} | {t} | {a} | {h} | {hash} | {ber} |".format(
                v=r["variant"], t=r["target"], a=r["attack"],
                h=f"{r['header_rate'] * 100:.0f}%",
                hash=f"{r['hash_rate'] * 100:.0f}%",
                ber="—" if r["ber"] is None else f"{r['ber'] * 100:.2f}%",
            )
        )

    lines += [
        "",
        "> BER dihitung terhadap data mentah hasil ekstraksi; hash gagal berarti",
        "> integritas tidak valid. LSB/PVD memang rapuh terhadap kompresi lossy.",
        "",
    ]
    (out_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def _table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def write_html(
    summary: list[dict],
    args: argparse.Namespace,
    out_dir: Path,
    variants: list[tuple[str, str, int]],
) -> None:
    quality = [
        [
            r["variant"], r["target"], _fmt(r["payload"], 0), _fmt(r["capacity"], 0),
            _fmt(r["bpp"], 3), _fmt(r["psnr"], 1, " dB"), _fmt(r["ssim"], 4),
            f"{r['header_rate'] * 100:.0f}%",
        ]
        for r in summary if r["attack"] == "none"
    ]
    robust = [
        [
            r["variant"], r["target"], r["attack"],
            f"{r['header_rate'] * 100:.0f}%", f"{r['hash_rate'] * 100:.0f}%",
            "—" if r["ber"] is None else f"{r['ber'] * 100:.2f}%",
        ]
        for r in summary if r["attack"] != "none"
    ]

    labels = [variant_label(m, e, p) for m, e, p in variants]
    diffs = sorted((out_dir / "diffs").glob("*.png"))
    diff_html = "".join(
        f'<figure><img src="diffs/{html.escape(p.name)}" alt="{html.escape(p.name)}">'
        f"<figcaption>{html.escape(p.name)}</figcaption></figure>"
        for p in diffs[:24]
    )

    doc = f"""<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<title>Laporan Eksperimen MediVeil</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #1e293b; }}
table {{ border-collapse: collapse; margin: 1rem 0; font-size: 14px; }}
th, td {{ border: 1px solid #cbd5e1; padding: 6px 10px; text-align: left; }}
th {{ background: #f1f5f9; }}
figure {{ display: inline-block; margin: 6px; }}
img {{ width: 160px; image-rendering: pixelated; border: 1px solid #cbd5e1; }}
figcaption {{ font-size: 11px; color: #64748b; max-width: 160px; overflow-wrap: anywhere; }}
code {{ background: #f1f5f9; padding: 2px 4px; }}
</style></head>
<body>
<h1>Laporan Eksperimen MediVeil</h1>
<p>Dibuat {html.escape(datetime.now().isoformat(timespec="seconds"))} ·
sumber <code>{html.escape(args.source)}</code> ·
ROI <code>{html.escape(args.roi)}</code> ·
password {'ya' if args.password else 'tidak'} ·
varian {html.escape(', '.join(labels))}</p>
<h2>Kualitas &amp; kapasitas (tanpa serangan)</h2>
{_table(["Varian", "Target", "Payload", "Kapasitas", "bpp", "PSNR", "SSIM", "Ekstraksi OK"], quality)}
<h2>Ketahanan</h2>
{_table(["Varian", "Target", "Serangan", "Header OK", "Hash OK", "BER"], robust)}
<h2>Diff images</h2>
{diff_html or "<p>Tidak ada.</p>"}
</body></html>
"""
    (out_dir / "report.html").write_text(doc, encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Runner eksperimen steganografi medis")
    parser.add_argument(
        "--source", choices=["medmnist", "synthetic", "synthetic-color"], default="medmnist"
    )
    parser.add_argument("--dataset", default="pneumoniamnist_128")
    parser.add_argument("--dest", default=str(DEFAULT_DEST))
    parser.add_argument("--split", default="test", choices=["train", "val", "test"])
    parser.add_argument("--images", type=int, default=5)
    parser.add_argument("--size", type=int, default=128, help="ukuran phantom sintetis")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--methods", default="lsb,pvd,hybrid,hybrid-ecc")
    parser.add_argument("--sizes", default="100,500,1000")
    parser.add_argument("--attacks", default="jpeg90,jpeg70,resize50")
    parser.add_argument("--password", default="")
    parser.add_argument("--roi", default="auto", choices=["auto", "manual", "none"])
    parser.add_argument("--mask", help="mask PNG untuk --roi manual")
    parser.add_argument("--parity", type=int, default=32)
    parser.add_argument("--out", default=str(REPO_ROOT / "results"))
    args = parser.parse_args(argv)
    run(args)


if __name__ == "__main__":
    main()
