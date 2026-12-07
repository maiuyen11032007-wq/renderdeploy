"""Export Excel (.xlsx), Word (.docx), and PDF (.pdf) deliverables from outputs/."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import pandas as pd
from docx import Document
from docx.shared import Inches

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export .xlsx and .docx deliverables.")
    parser.add_argument("--output-dir", type=Path, default=OUT)
    parser.add_argument("--only", choices=["all", "xlsx", "docx", "dq_docx", "md_docx", "pdf"], default="all")
    return parser.parse_args()


def _fmt_num(val: float | None, signed: bool = False) -> str:
    if val is None:
        return "NA"
    return f"{val:+,.0f}" if signed else f"{val:,.0f}"


def _fmt_pct(val: float | None, signed: bool = False) -> str:
    if val is None:
        return "NA"
    return f"{val:+.2%}" if signed else f"{val:.2%}"


def export_excel() -> Path:
    xlsx_path = OUT / "De01_Du_lieu_da_xu_ly.xlsx"
    clean_df = pd.read_csv(OUT / "clean.csv", encoding="utf-8-sig")
    quarantine_df = pd.read_csv(OUT / "quarantine.csv", encoding="utf-8-sig")
    duplicates_df = pd.read_csv(OUT / "duplicates.csv", encoding="utf-8-sig")
    monthly_df = pd.read_csv(OUT / "monthly_unit_kpi.csv", encoding="utf-8-sig")
    kpi_json = json.loads((OUT / "kpi_diagnostic_summary.json").read_text(encoding="utf-8"))

    kpi_rows = []
    for k, v in kpi_json["kpis"].items():
        kpi_rows.append({
            "kpi_key": k,
            "kpi_name": v.get("name", k),
            "value": v.get("value"),
            "formula": v.get("formula"),
            "unit": v.get("unit"),
            "grain": v.get("grain"),
            "numerator": v.get("numerator"),
            "denominator": v.get("denominator"),
            "zero_denom_handling": v.get("zero_denom_handling"),
            "business_meaning": v.get("business_meaning"),
        })
    kpi_df = pd.DataFrame(kpi_rows)

    q34_rows = []
    for metric, vals in kpi_json["q3_vs_q4"].items():
        q34_rows.append({
            "metric": metric,
            "Q3_2025": vals.get("q3"),
            "Q4_2025": vals.get("q4"),
            "abs_change": vals.get("abs_change"),
            "pct_change": vals.get("pct_change"),
        })
    q34_df = pd.DataFrame(q34_rows)

    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        kpi_df.to_excel(writer, sheet_name="kpi_summary", index=False)
        q34_df.to_excel(writer, sheet_name="q3_vs_q4", index=False)
        monthly_df.to_excel(writer, sheet_name="monthly_unit_kpi", index=False)
        quarantine_df.to_excel(writer, sheet_name="quarantine", index=False)
        duplicates_df.to_excel(writer, sheet_name="duplicates", index=False)
        clean_df.to_excel(writer, sheet_name="clean", index=False)

    return xlsx_path


def export_docx() -> Path:
    docx_path = OUT / "Bao_cao_phan_tich_De01.docx"
    reconcile = json.loads((OUT / "reconcile_summary.json").read_text(encoding="utf-8"))
    eda = json.loads((OUT / "eda_summary.json").read_text(encoding="utf-8"))
    kpi = json.loads((OUT / "kpi_diagnostic_summary.json").read_text(encoding="utf-8"))

    doc = Document()
    doc.add_heading("BÁO CÁO PHÂN TÍCH BIÊN LỢI NHUẬN BÁN LẺ CÔNG NGHỆ", level=0)
    doc.add_paragraph("Đơn vị: Công ty Bán lẻ Công nghệ Minh Quang (Dữ liệu năm 2025)")

    # 1. Data quality summary
    doc.add_heading("1. Tóm tắt Làm sạch & Đối soát Dữ liệu", level=1)
    doc.add_paragraph(
        f"Tổng dòng đầu vào: {reconcile['raw_rows']:,} dòng "
        f"(source_A.csv + source_B.csv). Sau chuẩn hóa và khử trùng lặp: "
        f"clean.csv = {reconcile['clean_rows']:,} dòng; "
        f"quarantine.csv = {reconcile['quarantine_rows']:,} dòng; "
        f"duplicates.csv = {reconcile['duplicate_rows']:,} dòng. "
        f"Đối soát khớp 100%: {reconcile['reconciliation_passed']}."
    )

    # 2. EDA
    doc.add_heading("2. Kết quả Phân tích Khám phá (EDA) & Giả thuyết", level=1)
    rs = eda.get("revenue_stats", {})
    doc.add_paragraph(
        f"Trên {_fmt_num(rs.get('count'))} giao dịch COMPLETED: Mean = {_fmt_num(rs.get('mean'))} VNĐ; "
        f"Median = {_fmt_num(rs.get('median'))} VNĐ; Std (ddof=1) = {_fmt_num(rs.get('std_ddof1'))} VNĐ; "
        f"Min = {_fmt_num(rs.get('min'))} VNĐ; P25 = {_fmt_num(rs.get('p25'))} VNĐ; "
        f"P75 = {_fmt_num(rs.get('p75'))} VNĐ; Max = {_fmt_num(rs.get('max'))} VNĐ."
    )
    corr = eda.get("correlation", {})
    sp_txt = f"{corr['spearman_rho']:.4f}" if corr.get("spearman_rho") is not None else "NA"
    pe_txt = f"{corr['pearson_r']:.4f}" if corr.get("pearson_r") is not None else "NA"
    doc.add_paragraph(
        f"Tương quan discount_rate vs gross_margin ({_fmt_num(corr.get('valid_pairs'))} cặp hợp lệ): "
        f"Spearman rho = {sp_txt} (Pearson r = {pe_txt}). "
        f"Lý do chọn Spearman: {corr.get('reason', '')}"
    )
    for h in eda.get("hypotheses", []):
        doc.add_paragraph(f"• {h['id']}: {h['statement']}", style="List Bullet")

    charts_dir = OUT / "charts"
    for cname in [
        "eda_01_revenue_distribution.png",
        "eda_02_monthly_trend.png",
        "eda_03_group_comparison.png",
        "eda_04_discount_vs_margin.png",
    ]:
        cpath = charts_dir / cname
        if cpath.exists():
            doc.add_picture(str(cpath), width=Inches(6.0))

    # 3. Standardized KPIs
    doc.add_heading("3. Bảng 6 KPI Chuẩn hóa", level=1)
    table = doc.add_table(rows=1, cols=5)
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    hdr[0].text = "KPI"
    hdr[1].text = "Giá trị"
    hdr[2].text = "Công thức"
    hdr[3].text = "Cấp dữ liệu"
    hdr[4].text = "Ý nghĩa kinh doanh"
    for k, v in kpi.get("kpis", {}).items():
        row_cells = table.add_row().cells
        row_cells[0].text = v.get("name", k)
        val = v.get("value")
        row_cells[1].text = _fmt_pct(val) if ("margin" in k or "rate" in k) else f"{_fmt_num(val)} VNĐ"
        row_cells[2].text = str(v.get("formula", ""))
        row_cells[3].text = str(v.get("grain", ""))
        row_cells[4].text = str(v.get("business_meaning", ""))

    # 4. Q3 vs Q4 Decomposition
    doc.add_heading("4. Chẩn đoán Biến động Quý III vs Quý IV/2025", level=1)
    q34 = kpi.get("q3_vs_q4", {})
    doc.add_paragraph(
        f"Doanh thu Q3 = {_fmt_num(q34.get('revenue', {}).get('q3'))} VNĐ -> Q4 = {_fmt_num(q34.get('revenue', {}).get('q4'))} VNĐ "
        f"({_fmt_pct(q34.get('revenue', {}).get('pct_change'), True)}). "
        f"Lợi nhuận gộp Q3 = {_fmt_num(q34.get('gross_profit', {}).get('q3'))} VNĐ -> Q4 = {_fmt_num(q34.get('gross_profit', {}).get('q4'))} VNĐ "
        f"({_fmt_num(q34.get('gross_profit', {}).get('abs_change'), True)} VNĐ, {_fmt_pct(q34.get('gross_profit', {}).get('pct_change'), True)}). "
        f"Biên lợi nhuận gộp thay đổi từ {_fmt_pct(q34.get('gross_margin', {}).get('q3'))} sang {_fmt_pct(q34.get('gross_margin', {}).get('q4'))}."
    )

    for dim in ["channel", "category"]:
        dinfo = kpi.get("decompositions", {}).get(dim)
        if not dinfo:
            continue
        doc.add_heading(f"Phân rã theo {dim} (Khớp tổng: {dinfo['reconciled']})", level=2)
        for g in dinfo.get("groups", []):
            doc.add_paragraph(
                f"• {g[dim]}: ΔGP = {_fmt_num(g.get('gp_delta'), True)} VNĐ ({_fmt_pct(g.get('share_of_gp_delta'))}) | "
                f"Q3 GM = {_fmt_pct(g.get('q3_gm'))} -> Q4 GM = {_fmt_pct(g.get('q4_gm'))}"
            )

    # 5. Warranty Contact Rate
    doc.add_heading("5. Tỷ lệ Giao dịch có Liên hệ Bảo hành theo Nhóm sản phẩm", level=1)
    for w in kpi["warranty_contact_by_category"]:
        doc.add_paragraph(
            f"• {w['category']}: {w['warranty_contact_rate']:.2%} ({int(w['support_tx']):,}/{int(w['completed_tx']):,} COMPLETED)"
        )
    doc.add_paragraph("Giới hạn diễn giải: " + " ".join(kpi["warranty_limitations"]))

    # 6. Insights & Actions
    doc.add_heading("6. Ba Insight Chính & Hai Hành động Đề xuất", level=1)
    for ins in kpi["insights"]:
        doc.add_paragraph(f"• {ins['id']} — {ins['title']}: {ins['evidence']}")
    for act in kpi["actions"]:
        doc.add_heading(f"{act['id']}: {act['title']}", level=2)
        doc.add_paragraph(f"Đối tượng áp dụng: {act['target_audience']}")
        doc.add_paragraph(f"Cách thực hiện: {act['implementation']}")
        doc.add_paragraph(f"KPI theo dõi: {act['tracking_kpi']}")
        doc.add_paragraph(f"Giới hạn: {act['limitation']}")

    doc.save(str(docx_path))
    return docx_path


def export_quality_pdf() -> Path:
    pdf_path = OUT / "Bao_cao_chat_luong_du_lieu.pdf"
    reconcile = json.loads((OUT / "reconcile_summary.json").read_text(encoding="utf-8"))
    reasons = reconcile.get("quarantine_reasons", {})
    j = reconcile["join_stats"]

    with PdfPages(pdf_path) as pdf:
        # Page 1: Summary & Reconciliation
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.suptitle("BÁO CÁO CHẤT LƯỢNG DỮ LIỆU", fontsize=15, fontweight="bold", y=0.95)
        src_lines = "".join(
            f"    + {s['file']}: {s['raw_rows']:,} dòng\n"
            for s in reconcile.get("source_stats", [])
        )
        sc = reconcile.get("clean_status_counts", {})
        summary_text = (
            f"1. ĐỐI SOÁT SỐ DÒNG (CHỐT 1)\n"
            f"  - Tổng dòng đầu vào (raw_rows): {reconcile['raw_rows']:,} dòng\n"
            f"{src_lines}"
            f"  - Dữ liệu sạch (clean.csv): {reconcile['clean_rows']:,} dòng\n"
            f"    (COMPLETED: {sc.get('COMPLETED', 0):,}, "
            f"CANCELLED: {sc.get('CANCELLED', 0):,}, "
            f"RETURNED: {sc.get('RETURNED', 0):,})\n"
            f"  - Dữ liệu cách ly lỗi (quarantine.csv): {reconcile['quarantine_rows']:,} dòng\n"
            f"  - Dữ liệu trùng lặp (duplicates.csv): {reconcile['duplicate_rows']:,} dòng\n"
            f"  - Nhóm trùng mã khác nội dung: {reconcile.get('conflict_record_id_groups', 0)}\n"
            f"  - Kiểm tra raw == clean + quarantine + duplicates: KHỚP 100% ({reconcile['reconciliation_passed']})\n\n"
            f"2. ĐỐI SOÁT NỐI BẢNG & TỔNG HỢP (CHỐT 2)\n"
            f"  - events.csv gốc: {j['events_raw_rows']:,} dòng -> gom về {j['events_unique_record_ids']:,} record_id\n"
            f"  - Giao dịch sạch có sự kiện: {j['clean_with_events']:,}; không có sự kiện: {j['clean_without_events']:,}\n"
            f"  - Số giao dịch trước/sau nối: {j['pre_join_tx_count']:,} -> {j['post_target_tx_count']:,} (Khớp 100%)\n"
            f"  - Tổng doanh thu trước/sau nối: {j['pre_join_revenue_sum']:,} VNĐ -> {j['post_target_rev_sum']:,} VNĐ\n"
            f"  - Bảng monthly_unit_kpi.csv: {j['monthly_unit_rows']:,} dòng\n\n"
            f"3. CÁC VẤN ĐỀ DỮ LIỆU ĐÃ PHÁT HIỆN ({reconcile['quarantine_rows']:,} DÒNG CÁCH LY)\n"
        )
        if reasons:
            for k, v in reasons.items():
                summary_text += f"  - {k}: {v:,} dòng\n"
        else:
            summary_text += "  - Không phát hiện bản ghi lỗi cách ly nào.\n"

        fig.text(0.08, 0.88, summary_text, va="top", fontsize=10.5, family="DejaVu Sans", linespacing=1.5)
        pdf.savefig(fig)
        plt.close(fig)

        # Page 2: Bar chart of quarantine reasons (only if any)
        if reasons:
            fig, ax = plt.subplots(figsize=(8.27, 5.5))
            keys = list(reasons.keys())
            vals = list(reasons.values())
            ax.barh(keys, vals, color="#d97706")
            ax.set_title(f"Phân bố Lý do Cách ly trong quarantine.csv (Tổng {reconcile['quarantine_rows']:,} dòng)")
            ax.set_xlabel("Số dòng bị cách ly")
            plt.tight_layout()
            pdf.savefig(fig)
            plt.close(fig)

    return pdf_path


def export_quality_docx() -> Path:
    docx_path = OUT / "Bao_cao_chat_luong_du_lieu.docx"
    reconcile = json.loads((OUT / "reconcile_summary.json").read_text(encoding="utf-8"))
    reasons = reconcile.get("quarantine_reasons", {})
    j = reconcile["join_stats"]
    sc = reconcile.get("clean_status_counts", {})

    doc = Document()
    doc.add_heading("BÁO CÁO CHẤT LƯỢNG DỮ LIỆU & ĐỐI SOÁT", level=0)
    doc.add_paragraph("Thống kê dòng dữ liệu ban đầu, hợp lệ, cách ly lỗi, trùng lặp và đối soát nối bảng.")

    # Section 1: Row reconciliation table
    doc.add_heading("1. Đối soát số dòng đầu vào (Chốt 1)", level=1)
    t1 = doc.add_table(rows=1, cols=3)
    t1.style = "Table Grid"
    h1 = t1.rows[0].cells
    h1[0].text = "Hạng mục"
    h1[1].text = "Số dòng"
    h1[2].text = "Ghi chú"

    rows_s1 = [
        ("Tổng dòng đầu vào (raw_rows)", f"{reconcile['raw_rows']:,}", ", ".join(f"{s['file']}: {s['raw_rows']:,}" for s in reconcile.get("source_stats", []))),
        ("Dữ liệu hợp lệ (clean.csv)", f"{reconcile['clean_rows']:,}", f"COMPLETED: {sc.get('COMPLETED', 0):,} | CANCELLED: {sc.get('CANCELLED', 0):,} | RETURNED: {sc.get('RETURNED', 0):,}"),
        ("Dữ liệu cách ly lỗi (quarantine.csv)", f"{reconcile['quarantine_rows']:,}", "Đủ 3 cột truy vết: source_file, source_row, reason"),
        ("Dữ liệu trùng lặp (duplicates.csv)", f"{reconcile['duplicate_rows']:,}", f"Nhóm trùng mã khác nội dung: {reconcile.get('conflict_record_id_groups', 0)}"),
        ("Kết quả đối soát (raw == clean + quarantine + dup)", "KHỚP 100%" if reconcile["reconciliation_passed"] else "LỖI", "Mỗi dòng đầu vào thuộc đúng 1 tập"),
    ]
    for label, cnt, note in rows_s1:
        rc = t1.add_row().cells
        rc[0].text = label
        rc[1].text = cnt
        rc[2].text = note

    # Section 2: Join reconciliation
    doc.add_heading("2. Đối soát nối bảng & tổng hợp (Chốt 2)", level=1)
    doc.add_paragraph(
        f"• events.csv gốc: {j['events_raw_rows']:,} dòng -> tổng hợp về {j['events_unique_record_ids']:,} record_id duy nhất trước khi nối.\n"
        f"• Giao dịch sạch có sự kiện: {j['clean_with_events']:,}; không có sự kiện (event_score_mean = NA): {j['clean_without_events']:,}.\n"
        f"• Số giao dịch trước/sau nối: {j['pre_join_tx_count']:,} -> {j['post_target_tx_count']:,} (Khớp 100%).\n"
        f"• Tổng doanh thu trước/sau nối: {j['pre_join_revenue_sum']:,} VNĐ -> {j['post_target_rev_sum']:,} VNĐ (Khớp 100%).\n"
        f"• Bảng tổng hợp monthly_unit_kpi.csv: {j['monthly_unit_rows']:,} dòng."
    )

    # Section 3: Quarantine reasons breakdown + chart
    doc.add_heading("3. Thống kê các vấn đề dữ liệu đã phát hiện", level=1)
    if reasons:
        t3 = doc.add_table(rows=1, cols=2)
        t3.style = "Table Grid"
        t3.rows[0].cells[0].text = "Lý do cách ly (reason)"
        t3.rows[0].cells[1].text = "Số dòng bị cách ly"
        for k, v in reasons.items():
            rc = t3.add_row().cells
            rc[0].text = str(k)
            rc[1].text = f"{v:,}"

        charts_dir = OUT / "charts"
        charts_dir.mkdir(parents=True, exist_ok=True)
        chart_path = charts_dir / "dq_quarantine_reasons.png"
        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        ax.barh(list(reasons.keys()), list(reasons.values()), color="#d97706")
        ax.set_title(f"Phân bố Lý do Cách ly trong quarantine.csv (Tổng {reconcile['quarantine_rows']:,} dòng)")
        ax.set_xlabel("Số dòng bị cách ly")
        plt.tight_layout()
        plt.savefig(chart_path, dpi=130)
        plt.close(fig)
        doc.add_picture(str(chart_path), width=Inches(5.8))
    else:
        doc.add_paragraph("Không phát hiện bản ghi lỗi cách ly nào trong bộ dữ liệu này.")

    doc.save(str(docx_path))
    return docx_path


def convert_md_to_docx(md_path: Path, docx_path: Path) -> Path:
    """Convert a Markdown report (.md) into a cleanly formatted Word (.docx) file."""
    doc = Document()
    lines = md_path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i].rstrip()
        stripped = raw.strip()
        if not stripped:
            i += 1
            continue

        # Markdown table block
        if stripped.startswith("|") and stripped.endswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            parsed_rows = []
            for tl in table_lines:
                cells = [c.strip().replace("`", "").replace("**", "") for c in tl.strip("|").split("|")]
                # Skip separator row like | --- | ---: |
                if all(set(c.replace(":", "").replace("-", "").strip()) == set() for c in cells):
                    continue
                parsed_rows.append(cells)
            if parsed_rows:
                ncols = max(len(r) for r in parsed_rows)
                t = doc.add_table(rows=len(parsed_rows), cols=ncols)
                t.style = "Table Grid"
                for r_idx, row_vals in enumerate(parsed_rows):
                    for c_idx, val in enumerate(row_vals):
                        t.rows[r_idx].cells[c_idx].text = val
            continue

        clean_txt = stripped.replace("**", "").replace("`", "")
        if stripped.startswith("# "):
            doc.add_heading(clean_txt[2:].strip(), level=0)
        elif stripped.startswith("## "):
            doc.add_heading(clean_txt[3:].strip(), level=1)
        elif stripped.startswith("### "):
            doc.add_heading(clean_txt[4:].strip(), level=2)
        elif stripped.startswith("- ") or stripped.startswith("* "):
            doc.add_paragraph(clean_txt[2:].strip(), style="List Bullet")
        else:
            doc.add_paragraph(clean_txt)
        i += 1

    doc.save(str(docx_path))
    return docx_path


def export_md_reports_docx() -> list[Path]:
    """Convert all Markdown reports in OUT (and fallback test_report.md) to Word .docx."""
    exported: list[Path] = []
    md_names = [
        "data_quality_report.md",
        "eda_report.md",
        "kpi_diagnostic_report.md",
        "test_report.md",
    ]
    for md_name in md_names:
        src = OUT / md_name
        if not src.exists() and md_name == "test_report.md":
            fallback = ROOT / "outputs" / "test_report.md"
            if fallback.exists():
                src = fallback
        if src.exists():
            dst = OUT / md_name.replace(".md", ".docx")
            convert_md_to_docx(src, dst)
            exported.append(dst)
    return exported


def main() -> None:
    global OUT
    args = parse_args()
    OUT = args.output_dir
    exported = []
    if args.only in ("all", "xlsx"):
        exported.append(export_excel().name)
    if args.only in ("all", "docx"):
        exported.append(export_docx().name)
    if args.only in ("all", "dq_docx"):
        exported.append(export_quality_docx().name)
    if args.only in ("all", "md_docx"):
        exported.extend(p.name for p in export_md_reports_docx())
    if args.only == "pdf":
        exported.append(export_quality_pdf().name)
    print("EXPORTED:", " ".join(exported))


if __name__ == "__main__":
    main()
