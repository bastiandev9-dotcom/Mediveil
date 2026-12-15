"""MedMNIST downloader and loader.

Usage:
    python -m app.cli.dataset list
    python -m app.cli.dataset download --name pneumoniamnist_128
    python -m app.cli.dataset info --name pneumoniamnist_128

Only the official Zenodo distribution is used. If the download is slow or
blocked, the .npz can be downloaded manually and placed in ``data/``.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DEST = REPO_ROOT / "data"

_ZENODO = "https://zenodo.org/records/10519652/files"

DATASETS: dict[str, dict] = {
    "pneumoniamnist": {
        "url": f"{_ZENODO}/pneumoniamnist.npz?download=1",
        "md5": "28209eda62fecd6e6a2d98b1501bb15f",
        "size": 28,
    },
    "pneumoniamnist_64": {
        "url": f"{_ZENODO}/pneumoniamnist_64.npz?download=1",
        "md5": "8f4eceb4ccffa70c672198ea285246c6",
        "size": 64,
    },
    "pneumoniamnist_128": {
        "url": f"{_ZENODO}/pneumoniamnist_128.npz?download=1",
        "md5": "05b46931834c231683c68f40c47b2971",
        "size": 128,
    },
    "pneumoniamnist_224": {
        "url": f"{_ZENODO}/pneumoniamnist_224.npz?download=1",
        "md5": "d6a3c71de1b945ea11211b03746c1fe1",
        "size": 224,
    },
    "dermamnist": {
        "url": f"{_ZENODO}/dermamnist.npz?download=1",
        "md5": "0744692d530f8e62ec473284d019b0c7",
        "size": 28,
    },
    "dermamnist_64": {
        "url": f"{_ZENODO}/dermamnist_64.npz?download=1",
        "md5": "b70a2f5635c6199aeaa28c31d7202e1f",
        "size": 64,
    },
    "dermamnist_128": {
        "url": f"{_ZENODO}/dermamnist_128.npz?download=1",
        "md5": "2defd784463fa5243564e855ed717de1",
        "size": 128,
    },
    "dermamnist_224": {
        "url": f"{_ZENODO}/dermamnist_224.npz?download=1",
        "md5": "8974907d8e169bef5f5b96bc506ae45d",
        "size": 224,
    },
}


def md5sum(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dataset_path(name: str, dest: Path = DEFAULT_DEST) -> Path:
    return dest / f"{name}.npz"


def _download_once(url: str, target: Path) -> None:
    request = urllib.request.Request(
        url, headers={"User-Agent": "mediveil-dataset/1.0"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        last_report = -1
        with target.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                mb = done // (1024 * 1024)
                if mb != last_report:
                    last_report = mb
                    pct = f" ({done * 100 // total}%)" if total else ""
                    sys.stdout.write(f"\r  {mb} MB{pct}")
                    sys.stdout.flush()
        sys.stdout.write("\n")


def download(
    name: str = "pneumoniamnist_128",
    dest: Path = DEFAULT_DEST,
    force: bool = False,
    url: str | None = None,
    md5: str | None = None,
    retries: int = 3,
) -> Path:
    spec = DATASETS.get(name, {})
    url = url or spec.get("url")
    md5 = md5 or spec.get("md5")
    if not url:
        raise SystemExit(
            f"Dataset '{name}' tidak dikenal. Pakai --url dan --md5, atau pilih: "
            + ", ".join(DATASETS)
        )

    dest.mkdir(parents=True, exist_ok=True)
    path = dataset_path(name, dest)
    if path.exists() and not force:
        if md5 is None or md5sum(path) == md5:
            print(f"Sudah ada: {path}")
            return path
        print(f"MD5 tidak cocok, mengunduh ulang: {path}")

    part = path.with_suffix(".npz.part")
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            print(f"Mengunduh {name} (percobaan {attempt}/{retries})...")
            _download_once(url, part)
            if md5 and md5sum(part) != md5:
                raise ValueError("MD5 tidak cocok setelah unduhan")
            part.replace(path)
            print(f"Selesai: {path}")
            return path
        except Exception as exc:  # network errors, checksum mismatch
            last_error = exc
            part.unlink(missing_ok=True)
            if attempt < retries:
                wait = 2**attempt
                print(f"Gagal: {exc}. Coba lagi dalam {wait}s...")
                time.sleep(wait)

    raise SystemExit(
        f"Unduhan gagal: {last_error}\n"
        f"Unduh manual dari:\n  {url}\n"
        f"lalu letakkan sebagai:\n  {path}"
    )


def load_array(
    name: str = "pneumoniamnist_128", dest: Path = DEFAULT_DEST, split: str = "test"
) -> np.ndarray:
    path = Path(name) if name.endswith(".npz") else dataset_path(name, dest)
    if not path.exists():
        raise FileNotFoundError(
            f"{path} tidak ditemukan. Jalankan: npm run dataset -- download --name {name}"
        )
    with np.load(path) as data:
        key = f"{split}_images"
        if key not in data:
            raise KeyError(f"'{key}' tidak ada di {path}; tersedia: {data.files}")
        images = data[key]
    if images.ndim == 4 and images.shape[-1] == 1:
        images = images[..., 0]
    return images


def load_images(
    name: str = "pneumoniamnist_128",
    dest: Path = DEFAULT_DEST,
    split: str = "test",
    limit: int | None = None,
) -> list[Image.Image]:
    images = load_array(name, dest, split)
    if limit is not None:
        images = images[:limit]
    out: list[Image.Image] = []
    for img in images:
        if img.ndim == 2:
            out.append(Image.fromarray(img).convert("L"))
        elif img.ndim == 3 and img.shape[-1] == 3:
            out.append(Image.fromarray(img, "RGB"))
        else:
            raise ValueError(f"jumlah kanal tidak didukung: {img.shape}")
    return out


def _cmd_list(_: argparse.Namespace) -> None:
    print(f"{'Nama':<26} {'Ukuran':>6}  URL")
    for name, spec in DATASETS.items():
        print(f"{name:<26} {spec['size']:>6}  {spec['url']}")


def _cmd_download(args: argparse.Namespace) -> None:
    download(args.name, Path(args.dest), args.force, args.url, args.md5)


def _cmd_info(args: argparse.Namespace) -> None:
    path = dataset_path(args.name, Path(args.dest))
    if not path.exists():
        raise SystemExit(f"Belum ada: {path}. Jalankan download dulu.")
    with np.load(path) as data:
        print(f"File: {path} ({path.stat().st_size / 1e6:.1f} MB)")
        for key in data.files:
            print(f"  {key}: {data[key].shape} {data[key].dtype}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Kelola dataset MedMNIST")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="Daftar dataset yang dikenali")
    p_list.set_defaults(func=_cmd_list)

    p_dl = sub.add_parser("download", help="Unduh dan verifikasi dataset")
    p_dl.add_argument("--name", default="pneumoniamnist_128")
    p_dl.add_argument("--dest", default=str(DEFAULT_DEST))
    p_dl.add_argument("--force", action="store_true")
    p_dl.add_argument("--url")
    p_dl.add_argument("--md5")
    p_dl.set_defaults(func=_cmd_download)

    p_info = sub.add_parser("info", help="Lihat isi file npz")
    p_info.add_argument("--name", default="pneumoniamnist_128")
    p_info.add_argument("--dest", default=str(DEFAULT_DEST))
    p_info.set_defaults(func=_cmd_info)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
