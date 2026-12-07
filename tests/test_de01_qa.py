"""Pytest QA suite (>= 8 test cases) for De 01."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
PREP_SCRIPT = ROOT / ".agents/skills/data-prep-reconcile/scripts/prep_reconcile.py"
INPUT_DIR = ROOT / "Du_lieu/De_01"
OUTPUT_DIR = ROOT / "outputs"

sys.path.insert(0, str(ROOT / "tests"))
from independent_kpi_check import compute_independent_kpis  # noqa: E402


def test_01_normalization_and_round_half_up() -> None:
    """TC01: Normalization of codes/channels/numbers and exact ROUND_HALF_UP."""
    sys.path.insert(0, str(PREP_SCRIPT.parent))
    import prep_reconcile  # noqa: E402

    norm = prep_reconcile.normalize_for_dedup({
        "record_id": "  d01-000001 ",
        "record_date": "15/03/2025",
        "store_id": " u001 ",
        "product_id": " p001 ",
        "customer_id": " c0001 ",
        "channel": " store ",
        "quantity": "2",
        "unit_price": "1,000.5",
        "unit_cost": "500",
        "discount_rate": "0",
        "status": " completed ",
        "warranty_days": "365",
    })
    assert norm["record_id"] == "D01-000001"
    assert norm["record_date"] == "2025-03-15"
    assert norm["channel"] == "STORE"
    assert norm["status"] == "COMPLETED"

    m1 = prep_reconcile.compute_transaction_metrics({
        "status": "COMPLETED", "quantity": 1, "unit_price": "10.5", "unit_cost": "5", "discount_rate": "0"
    })
    m2 = prep_reconcile.compute_transaction_metrics({
        "status": "COMPLETED", "quantity": 1, "unit_price": "2.5", "unit_cost": "1", "discount_rate": "0"
    })
    assert m1["revenue"] == 11
    assert m2["revenue"] == 3


def test_02_duplicates_removed_and_traced() -> None:
    """TC02: Duplicate record_ids are deduplicated (480 rows) with traceability columns."""
    dup = pd.read_csv(OUTPUT_DIR / "duplicates.csv", encoding="utf-8-sig")
    clean = pd.read_csv(OUTPUT_DIR / "clean.csv", encoding="utf-8-sig")
    assert len(dup) == 480
    assert clean["record_id"].is_unique
    for col in ["source_file", "source_row", "reason"]:
        assert col in dup.columns
        assert dup[col].notna().all()


def test_03_quarantine_and_row_reconciliation() -> None:
    """TC03: Quarantine rows have traceability and raw == clean + quarantine + duplicates."""
    summary = json.loads((OUTPUT_DIR / "reconcile_summary.json").read_text(encoding="utf-8"))
    assert summary["raw_rows"] == 48480
    assert summary["reconciliation_passed"] is True
    assert summary["raw_rows"] == (
        summary["clean_rows"] + summary["quarantine_rows"] + summary["duplicate_rows"]
    )
    q = pd.read_csv(OUTPUT_DIR / "quarantine.csv", encoding="utf-8-sig")
    for col in ["source_file", "source_row", "reason"]:
        assert col in q.columns
        assert q[col].notna().all()


def test_04_valid_outliers_retained() -> None:
    """TC04: Valid large transactions (outliers > P99) are retained in clean.csv."""
    clean = pd.read_csv(OUTPUT_DIR / "clean.csv", encoding="utf-8-sig")
    comp = clean[clean["status"] == "COMPLETED"]
    p99 = comp["revenue"].quantile(0.99)
    outliers = comp[comp["revenue"] > p99]
    assert len(outliers) >= 2
    assert (outliers["quantity"] > 0).all()
    assert (outliers["unit_price"] >= 0).all()


def test_05_table_joins_preserve_counts_and_revenue() -> None:
    """TC05: Joining events_agg, dims, and targets/context preserves tx count and revenue."""
    clean = pd.read_csv(OUTPUT_DIR / "clean.csv", encoding="utf-8-sig")
    enriched = pd.read_csv(OUTPUT_DIR / "clean_enriched.csv", encoding="utf-8-sig")
    mu = pd.read_csv(OUTPUT_DIR / "monthly_unit_kpi.csv", encoding="utf-8-sig")

    assert len(enriched) == len(clean)
    assert int(enriched["revenue"].sum()) == int(clean["revenue"].sum())
    assert int(mu["total_transactions"].sum()) == len(clean)
    assert int(mu["revenue"].sum()) == int(clean["revenue"].sum())
    assert enriched.loc[enriched["event_count"] == 0, "event_score_mean"].isna().all()


def test_06_independent_kpi_reconciliation() -> None:
    """TC06: Independent pure-Python KPI calculation matches kpi-diagnostic 100%."""
    res = compute_independent_kpis(
        OUTPUT_DIR / "clean.csv",
        OUTPUT_DIR / "kpi_diagnostic_summary.json",
    )
    assert res["all_matched"] is True


def test_07_replay_batch_idempotent_two_runs(tmp_path: Path) -> None:
    """TC07: Running replay_batch.csv twice on isolated copies yields identical keys & revenue."""
    run1 = tmp_path / "replay_run1"
    run2 = tmp_path / "replay_run2"

    timings: dict[str, float] = {}
    for label, run_dir in [("run1", run1), ("run2", run2)]:
        t0 = time.perf_counter()
        proc = subprocess.run(
            [
                sys.executable,
                str(PREP_SCRIPT),
                "--input-dir", str(INPUT_DIR),
                "--output-dir", str(run_dir),
                "--sources", "replay_batch.csv",
            ],
            capture_output=True,
            text=True,
        )
        timings[label] = round(time.perf_counter() - t0, 3)
        assert proc.returncode == 0, proc.stderr

    c1 = pd.read_csv(run1 / "clean.csv", encoding="utf-8-sig")
    c2 = pd.read_csv(run2 / "clean.csv", encoding="utf-8-sig")
    assert len(c1) == len(c2)
    assert c1["record_id"].is_unique
    assert set(c1["record_id"]) == set(c2["record_id"])
    assert int(c1["revenue"].sum()) == int(c2["revenue"].sum())

    # 2026-01 must not have revenue_target filled with 0
    mu1 = pd.read_csv(run1 / "monthly_unit_kpi.csv", encoding="utf-8-sig")
    jan26 = mu1[mu1["month"] == "2026-01"]
    assert not jan26.empty
    assert jan26["revenue_target"].isna().all()

    # Persist timing info for test_report.md
    (OUTPUT_DIR / "replay_timings.json").write_text(
        json.dumps({
            "run1_seconds": timings["run1"],
            "run2_seconds": timings["run2"],
            "replay_clean_rows": int(len(c1)),
            "replay_revenue": int(c1["revenue"].sum()),
        }, indent=2),
        encoding="utf-8",
    )


def test_08_missing_required_column_fails_safely(tmp_path: Path) -> None:
    """TC08: Missing required column raises error and preserves previous valid outputs."""
    bad_dir = tmp_path / "bad_input"
    bad_dir.mkdir()
    for fname in ["schema_mapping.json", "units.csv", "items.csv", "parties.csv", "events.csv", "targets.csv", "context.csv"]:
        (bad_dir / fname).write_bytes((INPUT_DIR / fname).read_bytes())

    (bad_dir / "bad_source.csv").write_text(
        "record_id,record_date,store_id,product_id,customer_id,channel,quantity,unit_cost,discount_rate,status,warranty_days\n"
        "R1,2025-01-01,S01,P001,C0001,STORE,1,100,0,COMPLETED,365\n",
        encoding="utf-8-sig",
    )

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    sentinel = out_dir / "clean.csv"
    sentinel.write_text("VALID_PREVIOUS_OUTPUT", encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            str(PREP_SCRIPT),
            "--input-dir", str(bad_dir),
            "--output-dir", str(out_dir),
            "--sources", "bad_source.csv",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "Missing required columns" in proc.stderr or "Missing required columns" in proc.stdout
    assert sentinel.read_text(encoding="utf-8") == "VALID_PREVIOUS_OUTPUT"
