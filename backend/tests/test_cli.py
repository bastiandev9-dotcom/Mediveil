"""Smoke tests for the dataset loader and experiment runner."""

from __future__ import annotations

import argparse
import csv

import numpy as np

from app.cli import dataset, experiment


def test_dataset_loader_from_npz(tmp_path):
    path = tmp_path / "toy.npz"
    np.savez(
        path,
        test_images=np.arange(3 * 8 * 8, dtype=np.uint8).reshape(3, 8, 8, 1),
    )
    images = dataset.load_images(str(path), tmp_path, "test", limit=2)
    assert len(images) == 2
    assert images[0].mode == "L"
    assert images[0].size == (8, 8)


def test_dataset_loader_preserves_color(tmp_path):
    path = tmp_path / "toy_color.npz"
    np.savez(path, test_images=np.zeros((2, 8, 8, 3), dtype=np.uint8))
    images = dataset.load_images(str(path), tmp_path, "test", limit=1)
    assert images[0].mode == "RGB"
    assert images[0].size == (8, 8)


def test_make_record_reaches_target():
    record = experiment.make_record(300)
    assert len(experiment.packet.patient_to_json(record)) >= 300


def test_parse_variants():
    variants = experiment.parse_variants("lsb,hybrid,hybrid-ecc", 24)
    assert variants == [
        ("lsb", "none", 0),
        ("hybrid", "none", 0),
        ("hybrid", "rs", 24),
    ]


def test_experiment_color_smoke(tmp_path):
    args = argparse.Namespace(
        source="synthetic-color",
        dataset="dermamnist_128",
        dest=str(tmp_path / "data"),
        split="test",
        images=1,
        size=64,
        seed=1,
        methods="lsb,hybrid",
        sizes="20",
        attacks="",
        password="",
        roi="none",
        mask=None,
        parity=8,
        out=str(tmp_path / "results"),
    )
    out_dir = experiment.run(args)
    rows = list(csv.DictReader((out_dir / "experiment.csv").open(encoding="utf-8")))
    assert len(rows) == 2
    assert all(r["extract_ok"] == "True" for r in rows)


def test_experiment_smoke(tmp_path):
    args = argparse.Namespace(
        source="synthetic",
        dataset="pneumoniamnist_128",
        dest=str(tmp_path / "data"),
        split="test",
        images=1,
        size=64,
        seed=1,
        methods="lsb,hybrid",
        sizes="20",
        attacks="jpeg90",
        password="",
        roi="none",
        mask=None,
        parity=8,
        out=str(tmp_path / "results"),
    )
    out_dir = experiment.run(args)
    rows = list(csv.DictReader((out_dir / "experiment.csv").open(encoding="utf-8")))
    assert len(rows) == 4  # 2 metode x (none + jpeg90)
    assert {r["attack"] for r in rows} == {"none", "jpeg90"}
    assert (out_dir / "summary.md").exists()
    assert (out_dir / "report.html").exists()
