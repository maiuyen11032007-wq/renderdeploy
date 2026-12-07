"""FastAPI backend wrapping the 4 Antigravity Skills for De 01."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parents[1]
DE01_DIR = ROOT_DIR / "Du_lieu" / "De_01"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "outputs"
RUNS_DIR = DEFAULT_OUTPUT_DIR / "runs"

PREP_SCRIPT = ROOT_DIR / ".agents" / "skills" / "data-prep-reconcile" / "scripts" / "prep_reconcile.py"
EDA_SCRIPT = ROOT_DIR / ".agents" / "skills" / "eda-hypothesis" / "scripts" / "run_eda.py"
KPI_SCRIPT = ROOT_DIR / ".agents" / "skills" / "kpi-diagnostic" / "scripts" / "run_kpi_diagnostic.py"
EXPORT_SCRIPT = ROOT_DIR / "scripts" / "export_deliverables.py"
INDEP_KPI_SCRIPT = ROOT_DIR / "tests" / "independent_kpi_check.py"
PYTEST_FILE = ROOT_DIR / "tests" / "test_de01_qa.py"

ALLOWED_DOWNLOADS = {
    "clean.csv",
    "quarantine.csv",
    "duplicates.csv",
    "clean_enriched.csv",
    "monthly_unit_kpi.csv",
    "test_report.md",
    "data_quality_report.md",
    "eda_report.md",
    "kpi_diagnostic_report.md",
    "test_report.docx",
    "data_quality_report.docx",
    "eda_report.docx",
    "kpi_diagnostic_report.docx",
    "De01_Du_lieu_da_xu_ly.xlsx",
    "Bao_cao_phan_tich_De01.docx",
    "Bao_cao_chat_luong_du_lieu.docx",
    "Bao_cao_chat_luong_du_lieu.pdf",
}

app = FastAPI(title="DA301 De 01 - Margin Diagnostic Agent API", version="1.0.0")

raw_origins = os.getenv("ALLOWED_ORIGINS", "*")
allowed_origins = [o.strip().rstrip("/") for o in raw_origins.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=("*" not in allowed_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    mode: Literal["de01_full", "replay_batch", "upload_single", "upload_bundle", "upload"] = "de01_full"
    step: Literal["gate1", "gate2", "gate1_2", "gate3", "qa", "all"] = "all"
    run_id: str | None = None
    uploaded_filename: str | None = None
    sources: list[str] | None = None
    note: str | None = None


def resolve_run_dir(run_id: str | None) -> tuple[str, Path]:
    if not run_id or run_id == "default":
        return "default", DEFAULT_OUTPUT_DIR
    safe_id = "".join(c for c in run_id if c.isalnum() or c in ("-", "_"))
    if not safe_id:
        raise HTTPException(status_code=400, detail="Invalid run_id")
    run_dir = RUNS_DIR / safe_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return safe_id, run_dir


def run_subprocess(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, cwd=str(ROOT_DIR), capture_output=True, text=True)
    if proc.returncode != 0:
        err_msg = (proc.stderr or proc.stdout or "Unknown error").strip()
        raise HTTPException(status_code=400, detail=err_msg)
    return proc.stdout


def load_json_if_exists(path: Path) -> dict[str, Any] | None:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def load_csv_preview(path: Path, limit: int = 50) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    import csv
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if i >= limit:
                break
            rows.append({
                "source_file": row.get("source_file", ""),
                "source_row": row.get("source_row", ""),
                "record_id": row.get("record_id", ""),
                "reason": row.get("reason", ""),
            })
    return rows


def load_monthly_unit_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    import csv
    rows: list[dict[str, Any]] = []
    num_fields = {
        "total_transactions", "completed_transactions", "completed_with_support",
        "revenue", "gross_cost", "gross_profit", "revenue_target", "promo_index",
        "operating_days", "gross_margin", "target_achievement_rate",
    }
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            parsed: dict[str, Any] = {}
            for k, v in row.items():
                if k in num_fields:
                    try:
                        parsed[k] = float(v) if v not in ("", None, "NA", "nan") else 0.0
                    except ValueError:
                        parsed[k] = 0.0
                else:
                    parsed[k] = v or ""
            rows.append(parsed)
    return rows


def build_state_payload(run_id: str, out_dir: Path) -> dict[str, Any]:
    charts_dir = out_dir / "charts"
    charts = []
    if charts_dir.exists():
        charts = sorted(p.name for p in charts_dir.glob("*.png"))

    available_downloads = [f for f in sorted(ALLOWED_DOWNLOADS) if (out_dir / f).exists()]
    for shared_name in [
        "test_report.docx",
        "data_quality_report.docx",
        "eda_report.docx",
        "kpi_diagnostic_report.docx",
        "De01_Du_lieu_da_xu_ly.xlsx",
        "Bao_cao_phan_tich_De01.docx",
        "Bao_cao_chat_luong_du_lieu.docx",
    ]:
        if run_id != "default" and (DEFAULT_OUTPUT_DIR / shared_name).exists() and shared_name not in available_downloads:
            available_downloads.append(shared_name)

    return {
        "run_id": run_id,
        "reconcile": load_json_if_exists(out_dir / "reconcile_summary.json"),
        "quarantine_preview": load_csv_preview(out_dir / "quarantine.csv", limit=50),
        "duplicates_preview": load_csv_preview(out_dir / "duplicates.csv", limit=50),
        "eda": load_json_if_exists(out_dir / "eda_summary.json"),
        "kpi": load_json_if_exists(out_dir / "kpi_diagnostic_summary.json"),
        "monthly_unit_rows": load_monthly_unit_rows(out_dir / "monthly_unit_kpi.csv"),
        "replay_timings": load_json_if_exists(DEFAULT_OUTPUT_DIR / "replay_timings.json"),
        "review_notes": load_json_if_exists(out_dir / "review_notes.json") or [],
        "charts": charts,
        "downloads": available_downloads,
    }


@app.get("/")
def serve_html_app() -> FileResponse:
    html_path = ROOT_DIR / "frontend" / "index.html"
    if not html_path.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(html_path, media_type="text/html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "dataset_ready": DE01_DIR.exists(),
        "default_outputs_ready": (DEFAULT_OUTPUT_DIR / "reconcile_summary.json").exists(),
    }


@app.get("/api/datasets")
def list_datasets() -> dict[str, Any]:
    return {
        "datasets": [
            {
                "id": "de01_full",
                "label": "Đề 01 - Toàn bộ lịch sử 2025 (48.480 dòng)",
                "description": "source_A.csv (24.000) + source_B.csv (24.480) + danh mục + events.csv",
            },
            {
                "id": "replay_batch",
                "label": "Lô kiểm thử replay_batch.csv (1.050 dòng)",
                "description": "1.000 giao dịch mới 01/2026 + 50 giao dịch đã có",
            },
            {
                "id": "upload",
                "label": "Upload tệp CSV tùy chỉnh (kiểm thử thiếu cột / lô mới)",
                "description": "Tải lên tệp CSV chuẩn hoặc thiếu cột để kiểm tra cơ chế cách ly & báo lỗi",
            },
        ]
    }


REF_FILES = {
    "schema_mapping.json",
    "units.csv",
    "items.csv",
    "parties.csv",
    "events.csv",
    "targets.csv",
    "context.csv",
}


def _copy_missing_defaults(input_dir: Path) -> list[str]:
    copied_defaults: list[str] = []
    for ref_name in sorted(REF_FILES):
        dest = input_dir / ref_name
        if not dest.exists():
            src_ref = DE01_DIR / ref_name
            if src_ref.exists():
                dest.write_bytes(src_ref.read_bytes())
                copied_defaults.append(ref_name)
    return copied_defaults


REQUIRED_TX_COLS = [
    "record_id",
    "record_date",
    "store_id",
    "product_id",
    "customer_id",
    "channel",
    "quantity",
    "unit_price",
    "unit_cost",
    "discount_rate",
    "status",
    "warranty_days",
]


def _inspect_csv_schema(file_path: Path, col_map: dict[str, str] | None) -> dict[str, Any]:
    import csv
    try:
        with file_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if not header or all(not c.strip() for c in header):
                return {"error": f"Tệp '{file_path.name}' rỗng hoặc không có dòng tiêu đề (header)."}
            raw_cols = [c.strip() for c in header]
            mapped_cols = [col_map.get(c, c) for c in raw_cols] if col_map else raw_cols
            missing = [c for c in REQUIRED_TX_COLS if c not in mapped_cols]
            extra = [c for c in mapped_cols if c not in REQUIRED_TX_COLS]
            bad_width_rows: list[int] = []
            row_count = 0
            for idx, r in enumerate(reader, start=1):
                row_count += 1
                if len(r) != len(raw_cols) and len(bad_width_rows) < 5:
                    bad_width_rows.append(idx)
            return {
                "file": file_path.name,
                "row_count": row_count,
                "found_cols": raw_cols,
                "missing_cols": missing,
                "extra_cols": extra,
                "bad_width_rows": bad_width_rows,
            }
    except UnicodeDecodeError:
        return {"error": f"Tệp '{file_path.name}' không đúng bảng mã văn bản UTF-8/CSV (có thể là tệp nhị phân hoặc Excel bị đổi đuôi)."}


@app.post("/api/upload")
async def upload_files(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    """Accept (2) 1 single CSV or (3) multiple CSVs / a .zip bundle with detailed schema diagnostics."""
    import io
    import zipfile

    if not files:
        raise HTTPException(status_code=400, detail="Chưa chọn tệp nào để tải lên.")

    run_id = f"upload_{uuid.uuid4().hex[:8]}"
    _, run_dir = resolve_run_dir(run_id)
    input_dir = run_dir / "input"
    input_dir.mkdir(parents=True, exist_ok=True)

    uploaded_names: list[str] = []
    unsupported_files: list[str] = []
    for uf in files:
        if not uf.filename:
            continue
        fname = Path(uf.filename).name
        content = await uf.read()
        lower = fname.lower()
        if lower.endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as zf:
                    for member in zf.infolist():
                        if member.is_dir():
                            continue
                        base = Path(member.filename).name
                        if not base or base.startswith(".") or base.startswith("__MACOSX"):
                            continue
                        if base.lower().endswith((".csv", ".json")):
                            (input_dir / base).write_bytes(zf.read(member.filename))
                            uploaded_names.append(base)
                        else:
                            unsupported_files.append(base)
            except zipfile.BadZipFile:
                raise HTTPException(
                    status_code=400,
                    detail=f"Nhận xét lỗi định dạng: Tệp '{fname}' không phải gói nén .zip hợp lệ (tệp bị hỏng hoặc sai cấu trúc nén).",
                )
        elif lower.endswith((".csv", ".json")):
            (input_dir / fname).write_bytes(content)
            uploaded_names.append(fname)
        else:
            ext = Path(fname).suffix or "(không có đuôi)"
            unsupported_files.append(f"{fname} (đuôi {ext})")

    if unsupported_files and not uploaded_names:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Nhận xét lỗi định dạng tệp:\n"
                f"- Tệp không hợp lệ: {', '.join(unsupported_files)}\n"
                f"- Yêu cầu hệ thống: Chỉ chấp nhận tệp dữ liệu .csv, tệp ánh xạ .json hoặc gói .zip chứa các tệp .csv.\n"
                f"- Cách khắc phục: Nếu đang dùng Excel (.xlsx/.xls), hãy lưu sang định dạng CSV UTF-8 (.csv) rồi tải lên lại."
            ),
        )

    if not uploaded_names:
        raise HTTPException(status_code=400, detail="Không tìm thấy tệp .csv/.json hợp lệ nào trong gói tải lên.")

    default_refs_used = _copy_missing_defaults(input_dir)

    uploaded_csvs = [n for n in uploaded_names if n.lower().endswith(".csv")]
    tx_candidates = [n for n in uploaded_csvs if n not in REF_FILES]
    if not tx_candidates:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Nhận xét lỗi dữ liệu tải lên:\n"
                f"- Đã nhận các tệp: {', '.join(uploaded_names)}\n"
                f"- Thiếu tệp giao dịch chính (ví dụ: source_A.csv, source_B.csv hoặc replay_batch.csv). Hệ thống chỉ thấy các bảng danh mục/cấu hình.\n"
                f"- Cách khắc phục: Vui lòng tải kèm ít nhất 1 tệp CSV chứa dữ liệu giao dịch."
            ),
        )

    # Load schema mapping for schema diagnostics
    mapping_path = input_dir / "schema_mapping.json"
    col_mappings = json.loads(mapping_path.read_text(encoding="utf-8-sig")) if mapping_path.exists() else {}

    schema_warnings: list[str] = []
    schema_errors: list[str] = []
    for tx_name in tx_candidates:
        info = _inspect_csv_schema(input_dir / tx_name, col_mappings.get(tx_name))
        if "error" in info:
            schema_errors.append(info["error"])
            continue
        if info["missing_cols"]:
            err_lines = [
                f"Tệp '{tx_name}' ({info['row_count']:,} dòng) KHÔNG đạt chuẩn cấu trúc giao dịch:",
                f"  • Thiếu {len(info['missing_cols'])} cột bắt buộc: {', '.join(info['missing_cols'])}",
            ]
            if info["extra_cols"]:
                err_lines.append(f"  • Thừa {len(info['extra_cols'])} cột ngoài chuẩn: {', '.join(info['extra_cols'])}")
            else:
                err_lines.append("  • Thừa cột ngoài chuẩn: Không có")
            err_lines.append(f"  • Các cột hiện có trong tệp ({len(info['found_cols'])} cột): {', '.join(info['found_cols'])}")
            if info["bad_width_rows"]:
                err_lines.append(f"  • Dòng có số lượng cột lệch tiêu đề (thừa/thiếu dấu phẩy): dòng {', '.join(map(str, info['bad_width_rows']))}")
            err_lines.append(f"  • Bộ 12 cột bắt buộc: {', '.join(REQUIRED_TX_COLS)}")
            schema_errors.append("\n".join(err_lines))
        else:
            if info["extra_cols"]:
                schema_warnings.append(
                    f"Tệp '{tx_name}' có thừa {len(info['extra_cols'])} cột ngoài chuẩn ({', '.join(info['extra_cols'])}) — sẽ được bỏ qua khi chuẩn hóa."
                )
            if info["bad_width_rows"]:
                schema_warnings.append(
                    f"Tệp '{tx_name}' có dòng lệch số cột so với tiêu đề tại dòng: {', '.join(map(str, info['bad_width_rows']))}."
                )

    if schema_errors:
        raise HTTPException(status_code=400, detail="\n\n".join(schema_errors))

    return {
        "run_id": run_id,
        "uploaded_files": uploaded_names,
        "detected_sources": tx_candidates,
        "uploaded_filename": tx_candidates[0],
        "default_refs_used": default_refs_used,
        "schema_warnings": schema_warnings,
    }


@app.post("/api/run")
def run_pipeline(req: RunRequest) -> dict[str, Any]:
    if req.mode == "de01_full":
        run_id, out_dir = resolve_run_dir(req.run_id or "default")
        input_dir = DE01_DIR
        sources = ["source_A.csv", "source_B.csv"]
    elif req.mode == "replay_batch":
        run_id, out_dir = resolve_run_dir(req.run_id or "replay_demo")
        input_dir = DE01_DIR
        sources = ["replay_batch.csv"]
    else:
        if not req.run_id:
            raise HTTPException(status_code=400, detail="Upload mode requires run_id")
        run_id, out_dir = resolve_run_dir(req.run_id)
        input_dir = out_dir / "input"
        if req.sources:
            sources = req.sources
        elif req.uploaded_filename:
            sources = [req.uploaded_filename]
        else:
            raise HTTPException(status_code=400, detail="Upload mode requires sources or uploaded_filename")

    if req.step == "all":
        steps_to_run = ["gate1", "gate2", "gate3", "qa"]
    elif req.step == "gate1_2":
        steps_to_run = ["gate1", "gate2"]
    else:
        steps_to_run = [req.step]

    if req.note and req.note.strip():
        from datetime import datetime
        notes_path = out_dir / "review_notes.json"
        existing_notes = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else []
        existing_notes.append({
            "timestamp": datetime.now().strftime("%H:%M:%S %d/%m/%Y"),
            "step": req.step,
            "note": req.note.strip(),
        })
        notes_path.write_text(json.dumps(existing_notes, indent=2, ensure_ascii=False), encoding="utf-8")

    if "gate1" in steps_to_run or "gate2" in steps_to_run:
        if "gate1" in steps_to_run or (req.note and req.note.strip()) or not (out_dir / "clean.csv").exists():
            run_subprocess([
                sys.executable,
                str(PREP_SCRIPT),
                "--input-dir", str(input_dir),
                "--output-dir", str(out_dir),
                "--sources", *sources,
            ])

    if "gate3" in steps_to_run:
        enriched = out_dir / "clean_enriched.csv"
        monthly_unit = out_dir / "monthly_unit_kpi.csv"
        if not enriched.exists() or not monthly_unit.exists():
            raise HTTPException(status_code=400, detail="Chưa có dữ liệu Chốt 1 & 2. Hãy chạy Chốt 1 & 2 trước.")
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_eda = pool.submit(
                run_subprocess,
                [sys.executable, str(EDA_SCRIPT), "--input", str(enriched), "--output-dir", str(out_dir)],
            )
            f_kpi = pool.submit(
                run_subprocess,
                [sys.executable, str(KPI_SCRIPT), "--enriched", str(enriched), "--monthly-unit", str(monthly_unit), "--output-dir", str(out_dir)],
            )
            f_eda.result()
            f_kpi.result()

    qa_output = None
    if "qa" in steps_to_run:
        indep_stdout = run_subprocess([sys.executable, str(INDEP_KPI_SCRIPT)])
        pytest_stdout = run_subprocess([sys.executable, "-m", "pytest", str(PYTEST_FILE), "-v"])
        qa_output = {
            "independent_kpi": json.loads(indep_stdout),
            "pytest_summary": pytest_stdout.splitlines()[-3:],
            "test_report_available": (DEFAULT_OUTPUT_DIR / "test_report.md").exists(),
        }

    payload = build_state_payload(run_id, out_dir)
    if qa_output is not None:
        payload["qa"] = qa_output
    return payload


@app.get("/api/results/{run_id}")
def get_results(run_id: str) -> dict[str, Any]:
    rid, out_dir = resolve_run_dir(run_id)
    return build_state_payload(rid, out_dir)


@app.get("/api/charts/{run_id}/{filename}")
def get_chart(run_id: str, filename: str) -> FileResponse:
    _, out_dir = resolve_run_dir(run_id)
    safe_name = Path(filename).name
    chart_path = out_dir / "charts" / safe_name
    if not chart_path.exists():
        fallback = DEFAULT_OUTPUT_DIR / "charts" / safe_name
        if fallback.exists():
            chart_path = fallback
        else:
            raise HTTPException(status_code=404, detail="Chart not found")
    return FileResponse(chart_path, media_type="image/png")


@app.get("/api/preview-input")
def preview_input(
    mode: Literal["de01_full", "replay_batch", "upload_single", "upload_bundle", "upload"] = "de01_full",
    run_id: str | None = None,
    filename: str | None = None,
) -> dict[str, Any]:
    import csv

    if mode in ("de01_full", "replay_batch"):
        input_dir = DE01_DIR
        default_file = "source_A.csv" if mode == "de01_full" else "replay_batch.csv"
    else:
        if not run_id:
            raise HTTPException(status_code=400, detail="Chưa tải tệp lên để xem trước")
        _, run_dir = resolve_run_dir(run_id)
        input_dir = run_dir / "input"
        if not input_dir.exists():
            raise HTTPException(status_code=404, detail="Không tìm thấy thư mục dữ liệu đầu vào")
        default_file = None

    available_files = sorted(p.name for p in input_dir.glob("*.csv"))
    if not available_files:
        raise HTTPException(status_code=404, detail="Không có tệp CSV nào trong dữ liệu đầu vào")

    if filename and Path(filename).name in available_files:
        target_name = Path(filename).name
    elif default_file and default_file in available_files:
        target_name = default_file
    else:
        tx_first = [f for f in available_files if f not in REF_FILES]
        target_name = tx_first[0] if tx_first else available_files[0]

    file_path = input_dir / target_name
    with file_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        rows = []
        for r in reader:
            rows.append(r)
            if len(rows) >= 50:
                break
        remaining = sum(1 for _ in f)
        total = len(rows) + remaining

    return {
        "type": "input_table",
        "filename": target_name,
        "available_files": available_files,
        "columns": header,
        "rows": rows,
        "total_rows": total,
    }


def _resolve_download_path(run_id: str, filename: str, allow_generate: bool = True) -> Path:
    safe_name = Path(filename).name
    if safe_name not in ALLOWED_DOWNLOADS:
        raise HTTPException(status_code=403, detail="File not allowed")
    _, out_dir = resolve_run_dir(run_id)
    file_path = out_dir / safe_name
    export_names = {
        "De01_Du_lieu_da_xu_ly.xlsx",
        "Bao_cao_phan_tich_De01.docx",
        "Bao_cao_chat_luong_du_lieu.docx",
        "Bao_cao_chat_luong_du_lieu.pdf",
        "data_quality_report.docx",
        "eda_report.docx",
        "kpi_diagnostic_report.docx",
        "test_report.docx",
    }
    # For de01_full runs, reuse pre-built deliverables immediately without regenerating
    if not file_path.exists() and run_id.startswith("de01_full") and safe_name in export_names:
        default_candidate = DEFAULT_OUTPUT_DIR / safe_name
        if default_candidate.exists():
            return default_candidate
    if allow_generate and not file_path.exists() and safe_name in export_names:
        if EXPORT_SCRIPT.exists():
            only_map = {
                "De01_Du_lieu_da_xu_ly.xlsx": "xlsx",
                "Bao_cao_phan_tich_De01.docx": "docx",
                "Bao_cao_chat_luong_du_lieu.docx": "dq_docx",
                "Bao_cao_chat_luong_du_lieu.pdf": "pdf",
                "data_quality_report.docx": "md_docx",
                "eda_report.docx": "md_docx",
                "kpi_diagnostic_report.docx": "md_docx",
                "test_report.docx": "md_docx",
            }
            can_gen = (
                only_map[safe_name] == "md_docx"
                or (out_dir / "kpi_diagnostic_summary.json").exists()
            )
            if can_gen:
                run_subprocess([
                    sys.executable,
                    str(EXPORT_SCRIPT),
                    "--output-dir", str(out_dir),
                    "--only", only_map[safe_name],
                ])
    if not file_path.exists() and safe_name in (export_names | {"test_report.md"}):
        file_path = DEFAULT_OUTPUT_DIR / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return file_path


def _read_csv_preview_sheet(csv_path: Path, max_rows: int = 25) -> dict[str, Any]:
    import csv
    if not csv_path.exists():
        return {"columns": [], "rows": [], "total_rows": 0}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        rows = []
        for r in reader:
            rows.append(r)
            if len(rows) >= max_rows:
                break
        total = len(rows) + sum(1 for _ in f)
    return {"columns": header, "rows": rows, "total_rows": total}


@app.get("/api/preview/{run_id}/{filename}")
def preview_file(run_id: str, filename: str) -> dict[str, Any]:
    safe_name = Path(filename).name
    if safe_name not in ALLOWED_DOWNLOADS:
        raise HTTPException(status_code=403, detail="File not allowed")
    _, out_dir = resolve_run_dir(run_id)
    lower = safe_name.lower()

    # Instant Excel preview directly from CSV + KPI JSON (< 0.05s, no openpyxl overhead!)
    if lower.endswith(".xlsx"):
        src_dir = out_dir if (out_dir / "clean.csv").exists() else DEFAULT_OUTPUT_DIR
        sheets: dict[str, Any] = {}
        kpi_path = src_dir / "kpi_diagnostic_summary.json"
        if kpi_path.exists():
            kpi_json = json.loads(kpi_path.read_text(encoding="utf-8"))
            kpi_cols = ["kpi_key", "kpi_name", "value", "formula", "unit", "grain", "numerator", "denominator", "zero_denom_handling", "business_meaning"]
            kpi_rows = [
                [
                    k,
                    str(v.get("name", k)),
                    "" if v.get("value") is None else str(v.get("value")),
                    str(v.get("formula", "")),
                    str(v.get("unit", "")),
                    str(v.get("grain", "")),
                    "" if v.get("numerator") is None else str(v.get("numerator")),
                    "" if v.get("denominator") is None else str(v.get("denominator")),
                    str(v.get("zero_denom_handling", "")),
                    str(v.get("business_meaning", "")),
                ]
                for k, v in kpi_json.get("kpis", {}).items()
            ]
            sheets["kpi_summary"] = {"columns": kpi_cols, "rows": kpi_rows, "total_rows": len(kpi_rows)}
            q34_cols = ["metric", "Q3_2025", "Q4_2025", "abs_change", "pct_change"]
            q34_rows = [
                [
                    m,
                    "" if vals.get("q3") is None else str(vals.get("q3")),
                    "" if vals.get("q4") is None else str(vals.get("q4")),
                    "" if vals.get("abs_change") is None else str(vals.get("abs_change")),
                    "" if vals.get("pct_change") is None else str(vals.get("pct_change")),
                ]
                for m, vals in kpi_json.get("q3_vs_q4", {}).items()
            ]
            sheets["q3_vs_q4"] = {"columns": q34_cols, "rows": q34_rows, "total_rows": len(q34_rows)}

        for sname, csv_name in [
            ("monthly_unit_kpi", "monthly_unit_kpi.csv"),
            ("quarantine", "quarantine.csv"),
            ("duplicates", "duplicates.csv"),
            ("clean", "clean.csv"),
        ]:
            sheets[sname] = _read_csv_preview_sheet(src_dir / csv_name, max_rows=25)
        return {"type": "excel", "filename": safe_name, "sheets": sheets}

    file_path = _resolve_download_path(run_id, safe_name)

    if lower.endswith(".csv"):
        res = _read_csv_preview_sheet(file_path, max_rows=50)
        return {"type": "table", "filename": file_path.name, **res}

    if lower.endswith(".docx"):
        from docx import Document
        doc = Document(str(file_path))
        paragraphs = [
            {"text": p.text, "style": p.style.name if p.style else "Normal"}
            for p in doc.paragraphs
            if p.text.strip()
        ]
        tables = []
        for tbl in doc.tables:
            t_rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            if t_rows:
                tables.append(t_rows)
        charts_dir = file_path.parent / "charts"
        chart_run_id = "default" if file_path.parent == DEFAULT_OUTPUT_DIR else run_id
        is_dq_doc = "chat_luong" in lower
        is_main_analysis = "phan_tich" in lower
        if is_dq_doc:
            chart_urls = (
                [f"/api/charts/{chart_run_id}/dq_quarantine_reasons.png"]
                if (charts_dir / "dq_quarantine_reasons.png").exists()
                else []
            )
            blocks: list[dict[str, Any]] = []
            tbl_idx = 0
            for p in paragraphs:
                txt = p["text"]
                sty = p["style"]
                if sty.startswith("Heading 1") and txt.startswith("2.") and tbl_idx < len(tables):
                    blocks.append({"kind": "table", "rows": tables[tbl_idx]})
                    tbl_idx += 1
                blocks.append({"kind": "paragraph", "text": txt, "style": sty})
            while tbl_idx < len(tables):
                blocks.append({"kind": "table", "rows": tables[tbl_idx]})
                tbl_idx += 1
            if chart_urls:
                blocks.append({"kind": "charts", "urls": chart_urls})
        elif is_main_analysis:
            chart_urls = (
                [f"/api/charts/{chart_run_id}/{p.name}" for p in sorted(charts_dir.glob("eda_*.png"))]
                if charts_dir.exists()
                else []
            )
            # Build ordered blocks so Charts sit inside Section 2 and KPI Table sits inside Section 3
            blocks = []
            charts_inserted = False
            table_inserted = False
            for p in paragraphs:
                txt = p["text"]
                sty = p["style"]
                if sty.startswith("Heading 1") and txt.startswith("3.") and not charts_inserted and chart_urls:
                    blocks.append({"kind": "charts", "urls": chart_urls})
                    charts_inserted = True
                if sty.startswith("Heading 1") and txt.startswith("4.") and not table_inserted and tables:
                    blocks.append({"kind": "table", "rows": tables[0]})
                    table_inserted = True
                blocks.append({"kind": "paragraph", "text": txt, "style": sty})
            if not charts_inserted and chart_urls:
                blocks.append({"kind": "charts", "urls": chart_urls})
            if not table_inserted and tables:
                blocks.append({"kind": "table", "rows": tables[0]})
        else:
            # Converted Word reports (data_quality_report.docx, eda_report.docx, kpi_diagnostic_report.docx, test_report.docx)
            chart_urls = []
            blocks = []
            p_iter = iter(doc.paragraphs)
            t_iter = iter(doc.tables)
            for child in doc.element.body.iterchildren():
                tag = child.tag.split("}")[-1]
                if tag == "p":
                    p_obj = next(p_iter, None)
                    if p_obj is not None and p_obj.text.strip():
                        blocks.append({"kind": "paragraph", "text": p_obj.text, "style": p_obj.style.name if p_obj.style else "Normal"})
                elif tag == "tbl":
                    t_obj = next(t_iter, None)
                    if t_obj is not None:
                        t_rows = [[cell.text.strip() for cell in row.cells] for row in t_obj.rows]
                        if t_rows:
                            blocks.append({"kind": "table", "rows": t_rows})

        return {
            "type": "docx",
            "filename": file_path.name,
            "blocks": blocks,
            "paragraphs": paragraphs,
            "tables": tables,
            "chart_urls": chart_urls,
        }

    if lower.endswith(".pdf"):
        return {"type": "pdf", "filename": file_path.name, "pdf_url": f"/api/preview-pdf/{run_id}/{file_path.name}"}

    # Default text/markdown
    return {"type": "markdown", "filename": file_path.name, "content": file_path.read_text(encoding="utf-8")}


@app.get("/api/preview-pdf/{run_id}/{filename}")
def preview_pdf(run_id: str, filename: str) -> FileResponse:
    file_path = _resolve_download_path(run_id, filename)
    return FileResponse(file_path, media_type="application/pdf", headers={"Content-Disposition": f"inline; filename={file_path.name}"})


@app.get("/api/download/{run_id}/{filename}")
def download_file(run_id: str, filename: str) -> FileResponse:
    file_path = _resolve_download_path(run_id, filename)
    return FileResponse(file_path, filename=file_path.name)


@app.get("/slides")
def serve_slides() -> FileResponse:
    slides_path = DEFAULT_OUTPUT_DIR / "Slide_Thuyet_trinh_AI_Agent.html"
    if not slides_path.exists():
        raise HTTPException(status_code=404, detail="Slide presentation not found")
    return FileResponse(slides_path, media_type="text/html")
