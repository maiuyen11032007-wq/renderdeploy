"""Independent KPI calculation using pure Python csv + Decimal (no pandas)."""

from __future__ import annotations

import csv
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any


def compute_independent_kpis(clean_csv: Path, kpi_json: Path) -> dict[str, Any]:
    sum_r = Decimal("0")
    sum_c = Decimal("0")
    sum_g = Decimal("0")
    completed_count = 0
    total_rows = 0

    with clean_csv.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_rows += 1
            if row["status"].strip().upper() == "COMPLETED":
                completed_count += 1
                qty = Decimal(row["quantity"].strip())
                price = Decimal(row["unit_price"].strip())
                cost = Decimal(row["unit_cost"].strip())
                disc = Decimal(row["discount_rate"].strip())

                r = (qty * price * (Decimal("1") - disc)).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
                c = qty * cost
                g = r - c
                sum_r += r
                sum_c += c
                sum_g += g

    gross_margin = float(sum_g / sum_r) if sum_r > 0 else None
    aov = float(sum_r / Decimal(completed_count)) if completed_count > 0 else None

    diag = json.loads(kpi_json.read_text(encoding="utf-8"))["kpis"]

    checks = {
        "total_revenue": {
            "independent": float(sum_r),
            "pipeline": float(diag["total_revenue"]["value"]),
            "diff": abs(float(sum_r) - float(diag["total_revenue"]["value"])),
        },
        "total_gross_profit": {
            "independent": float(sum_g),
            "pipeline": float(diag["total_gross_profit"]["value"]),
            "diff": abs(float(sum_g) - float(diag["total_gross_profit"]["value"])),
        },
        "gross_margin": {
            "independent": gross_margin,
            "pipeline": float(diag["gross_margin"]["value"]),
            "diff": abs(gross_margin - float(diag["gross_margin"]["value"])),
        },
        "avg_completed_tx_value": {
            "independent": aov,
            "pipeline": float(diag["avg_completed_tx_value"]["value"]),
            "diff": abs(aov - float(diag["avg_completed_tx_value"]["value"])),
        },
    }
    all_matched = all(v["diff"] < 1e-9 for v in checks.values())
    return {
        "total_clean_rows": total_rows,
        "completed_count": completed_count,
        "checks": checks,
        "all_matched": all_matched,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    res = compute_independent_kpis(
        root / "outputs/clean.csv", root / "outputs/kpi_diagnostic_summary.json"
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    assert res["all_matched"], "Independent KPI check failed!"
