"""PDF and CSV export helpers for service history, build sheets, logbooks
and fuel, plus user-profile JSON export/import."""

import csv
import io
import json
import zipfile
from datetime import date, datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _photo_names(photo_keys) -> list[str]:
    """Map MinIO keys to the short filenames used inside an export ZIP."""
    if not photo_keys:
        return []
    keys = photo_keys if isinstance(photo_keys, list) else []
    names = []
    for k in keys:
        fname = k.rsplit("/", 1)[-1]
        names.append(f"images/{fname}")
    return names


def _photo_csv(photo_keys) -> str:
    return "; ".join(_photo_names(photo_keys))


SERVICE_EXPORT_SCHEMA_VERSION = "1.0"


def _xml_escape(text) -> str:
    """Escape text for reportlab Paragraph (parsed as XML)."""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def _iso(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc)
        return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)

def export_zip(
    csv_bytes: bytes,
    images: dict[str, bytes],
    manifest: dict | None = None,
) -> bytes:
    """Bundle a CSV (with image references), referenced images, and optional manifest."""
    files = [("export.csv", csv_bytes)] + [(f"images/{name}", data) for name, data in images.items()]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, data in files:
            zf.writestr(path, data)
        if manifest is not None:
            meta = dict(manifest)
            modified_at = meta.get("generated_at") or utc_now_iso()
            meta["files"] = [
                {"path": path, "bytes": len(data), "modified_at": modified_at}
                for path, data in files
            ]
            zf.writestr("manifest.json", json.dumps(meta, indent=2))
    return buf.getvalue()


def _items_text(r) -> str:
    if not getattr(r, "items", None):
        return ""
    parts = []
    for it in r.items:
        label = it.name
        if it.part_no:
            label += f" [{it.part_no}]"
        if it.quantity and it.quantity != 1:
            label += f" x{it.quantity}"
        parts.append(label)
    return "; ".join(parts)


def _items_breakdown(r) -> str:
    """Structured item details for the appended CSV/PDF fields."""
    if not getattr(r, "items", None):
        return ""
    parts = []
    for it in r.items:
        bits = [str(getattr(it, "name", "") or "")]
        if getattr(it, "part_no", None):
            bits.append(f"part_no={it.part_no}")
        bits.append(f"qty={getattr(it, 'quantity', 1)}")
        bits.append(f"unit_cost={getattr(it, 'unit_cost', 0.0)}")
        bits.append(f"kind={getattr(it, 'kind', 'item')}")
        parts.append(" | ".join(bits))
    return "; ".join(parts)

def export_service_history_csv(
    records: list,
    label: str,
    generated_at: str | None = None,
    schema_version: str = SERVICE_EXPORT_SCHEMA_VERSION,
) -> bytes:
    generated_at = generated_at or utc_now_iso()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["AutoBrain Service History", label])
    writer.writerow(["Generated At", generated_at, "Schema Version", schema_version])
    writer.writerow(["Date", "Odometer (km)", "Type", "Workshop", "Cost", "Currency", "Items", "Notes", "Images",
                     "ID", "Status", "Completed Date", "Created At", "Next Due (km)", "Next Due Date",
                     "AI Prediction", "Item Breakdown"])
    for r in records:
        writer.writerow(
            [r.service_date, r.odometer_km, r.service_type, r.workshop or "",
             r.cost, r.currency, _items_text(r), (r.notes or ""), _photo_csv(r.photo_keys),
             getattr(r, "id", ""), getattr(r, "status", ""),
             _iso(getattr(r, "completed_date", None)), _iso(getattr(r, "created_at", None)),
             getattr(r, "next_due_km", None) if getattr(r, "next_due_km", None) is not None else "",
             _iso(getattr(r, "next_due_date", None)),
             getattr(r, "ai_prediction", None) or "", _items_breakdown(r)]
        )
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


WHITE_STYLE = None


def _get_white_style():
    global WHITE_STYLE
    if WHITE_STYLE is None:
        base = getSampleStyleSheet()["BodyText"]
        WHITE_STYLE = base.clone("WhiteHeader")
        WHITE_STYLE.textColor = colors.white
        WHITE_STYLE.fontName = "Helvetica-Bold"
    return WHITE_STYLE


def export_service_history_pdf(
    records: list,
    label: str,
    rego: str = "",
    generated_at: str | None = None,
    schema_version: str = SERVICE_EXPORT_SCHEMA_VERSION,
) -> bytes:
    title = f"Service History — {label} — {rego}" if rego else f"Service History — {label}"
    generated_at = generated_at or utc_now_iso()
    rows = []
    for r in records:
        next_due = " / ".join(
            str(v) for v in (
                f"{r.next_due_km} km" if getattr(r, "next_due_km", None) is not None else "",
                _iso(getattr(r, "next_due_date", None)),
            ) if v
        )
        rows.append([
            str(r.service_date), str(r.odometer_km), r.service_type,
            r.workshop or "", f"{r.cost:,.2f} {r.currency}",
            getattr(r, "status", "") or "", next_due, r.notes or "",
        ])
    details = []
    for r in records:
        details.extend([
            Paragraph(_xml_escape(f"Record ID: {getattr(r, 'id', '')}"),
                      getSampleStyleSheet()["BodyText"]),
            Paragraph(
                _xml_escape(
                    f"Completed: {_iso(getattr(r, 'completed_date', None))} | "
                    f"Created: {_iso(getattr(r, 'created_at', None))}"
                ),
                getSampleStyleSheet()["BodyText"],
            ),
            Paragraph(
                _xml_escape(f"AI prediction: {getattr(r, 'ai_prediction', None) or ''}"),
                getSampleStyleSheet()["BodyText"],
            ),
            Paragraph(
                _xml_escape(f"Item breakdown: {_items_breakdown(r)}"),
                getSampleStyleSheet()["BodyText"],
            ),
            Spacer(1, 6),
        ])
    footer = f"Generated at: {generated_at} | Schema version: {schema_version}"
    return _pdf_table(
        title=title,
        header=["Date", "Odometer (km)", "Type", "Workshop", "Cost", "Status", "Next Due", "Notes"],
        rows=rows,
        extra_story=details,
        footer=footer,
        use_landscape=True,
    )


def export_build_sheet_csv(mods: list, label: str) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["AutoBrain Build Sheet", label])
    writer.writerow([])
    writer.writerow(["Date", "Name", "Category", "Brand", "Cost", "Notes", "Images"])
    for m in mods:
        writer.writerow([m.install_date or "", m.name, m.category, m.brand or "",
                         m.cost, m.notes or "", _photo_csv(m.photo_keys)])
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


def export_build_sheet_pdf(mods: list, label: str, rego: str = "") -> bytes:
    title = f"Build Sheet — {label} — {rego}" if rego else f"Build Sheet — {label}"
    return _pdf_table(
        title=title,
        header=["Date", "Name", "Category", "Brand", "Cost"],
        rows=[
            [str(m.install_date or ""), m.name, m.category, m.brand or "", f"{m.cost:,.2f}"]
            for m in mods
        ],
    )


def _pdf_table(
    title: str,
    header: list[str],
    rows: list[list],
    extra_story: list | None = None,
    footer: str | None = None,
    use_landscape: bool = False,
) -> bytes:
    buf = io.BytesIO()
    pagesize = landscape(A4) if use_landscape else A4
    doc = SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=32)
    styles = getSampleStyleSheet()
    story = [Paragraph(title, styles["Title"]), Spacer(1, 12)]

    def cell(text: str, *, bold: bool = False) -> Paragraph:
        safe = _xml_escape(text)
        style = _get_white_style() if bold else styles["BodyText"]
        return Paragraph(safe, style)

    data = [[cell(h, bold=True) for h in header]] + [[cell(c) for c in row] for row in rows]
    table = Table(data, repeatRows=1, colWidths=None)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(table)
    if extra_story:
        story.append(Spacer(1, 12))
        story.extend(extra_story)
    if footer:
        def _draw_footer(canvas, _doc):
            canvas.saveState()
            canvas.setFont("Helvetica", 8)
            canvas.drawString(28, 16, footer)
            canvas.restoreState()
        doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    else:
        doc.build(story)
    return buf.getvalue()


def _pdf_style_table(header: list[str], rows: list[list], col_widths=None) -> Table:
    styles = getSampleStyleSheet()

    def cell(text: str, *, bold: bool = False) -> Paragraph:
        safe = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        style = _get_white_style() if bold else styles["BodyText"]
        return Paragraph(safe, style)

    data = [[cell(h, bold=True) for h in header]] + [[cell(c) for c in row] for row in rows]
    table = Table(data, repeatRows=1, colWidths=col_widths)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _sample_watermark(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica-Bold", 40)
    canvas.setFillColor(colors.Color(0.82, 0.82, 0.82, alpha=0.55))
    canvas.translate(A4[0] / 2, A4[1] / 2)
    canvas.rotate(35)
    canvas.drawCentredString(0, 0, "SAMPLE DATA - NOT REAL RECORDS")
    canvas.restoreState()


def export_insights_pack_pdf(pack: dict) -> bytes:
    """Render an Ownership Insights Pack as a PDF (AUT-405 Phase 0)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    story: list = [Paragraph("Ownership Insights Pack", styles["Title"]), Spacer(1, 8)]

    if pack.get("sample"):
        story.append(Paragraph("<b>SAMPLE DATA — NOT REAL RECORDS</b>", styles["Heading2"]))
        story.append(Spacer(1, 6))

    vehicle = pack.get("vehicle") or {}
    story.append(Paragraph(f"Vehicle: {vehicle.get('label', '')}", styles["BodyText"]))
    story.append(Paragraph(f"Generated at: {pack.get('generated_at', '')}", styles["BodyText"]))
    story.append(Paragraph(f"Schema version: {pack.get('schema_version', '')}", styles["BodyText"]))
    story.append(Spacer(1, 10))

    readiness = pack.get("readiness") or {}
    story.append(Paragraph("Resale readiness", styles["Heading2"]))
    story.append(Paragraph(
        f"Score: {readiness.get('score', 0)}/100 ({readiness.get('band', '')}) — "
        f"{readiness.get('score_label', 'heuristic')}; confidence: {readiness.get('confidence', '')}",
        styles["BodyText"],
    ))
    story.append(Paragraph(str(readiness.get("confidence_basis", "")), styles["BodyText"]))
    story.append(Spacer(1, 4))
    story.append(_pdf_style_table(
        ["Factor", "Points", "Impact", "Explanation"],
        [
            [f.get("label", ""), f"{f.get('points', 0)}/{f.get('max_points', 0)}",
             f.get("impact", ""), f.get("explanation", "")]
            for f in readiness.get("factors", [])
        ],
        col_widths=[110, 45, 55, 329],
    ))
    story.append(Spacer(1, 10))

    valuation = pack.get("valuation") or {}
    story.append(Paragraph("Valuation", styles["Heading2"]))
    story.append(Paragraph(
        f"Estimate: {valuation.get('estimated_value')} {valuation.get('currency', '')} "
        f"(range {valuation.get('low')} - {valuation.get('high')}) — "
        f"{valuation.get('estimate_label', 'estimate')}; source: {valuation.get('source', '')}",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        f"As of: {valuation.get('as_of') or 'not recorded'}; "
        f"confidence: {valuation.get('confidence', '')}",
        styles["BodyText"],
    ))
    story.append(Spacer(1, 4))
    story.append(_pdf_style_table(
        ["Driver", "Value", "Explanation"],
        [
            [d.get("label", ""), str(d.get("value", "")), d.get("explanation", "")]
            for d in valuation.get("drivers", [])
        ],
        col_widths=[130, 80, 329],
    ))
    for rec in valuation.get("recommendations", []):
        story.append(Paragraph(f"• {rec}", styles["BodyText"]))
    story.append(Spacer(1, 6))

    market = valuation.get("market") or {}
    story.append(Paragraph(
        f"Market data: source {market.get('source', 'unavailable')}; "
        f"as of {market.get('as_of') or 'unavailable'}; sample size {market.get('sample_size', 0)}; "
        f"stale: {'yes' if market.get('stale') else 'no'}. {market.get('note', '')}",
        styles["BodyText"],
    ))
    story.append(Spacer(1, 6))

    trend = valuation.get("trend") or []
    story.append(Paragraph("Valuation trend", styles["Heading2"]))
    if valuation.get("trend_note"):
        story.append(Paragraph(str(valuation["trend_note"]), styles["BodyText"]))
    if trend:
        story.append(_pdf_style_table(
            ["Date", "Estimate"],
            [[t.get("date") or "", str(t.get("value", ""))] for t in trend],
            col_widths=[200, 339],
        ))
    story.append(Spacer(1, 10))

    tco = pack.get("tco") or {}
    summary = tco.get("summary") or {}
    forecast = tco.get("forecast") or {}
    story.append(Paragraph("Total cost of ownership", styles["Heading2"]))
    story.append(_pdf_style_table(
        ["Metric", "Value"],
        [
            ["Fuel total", f"{summary.get('fuel_total', 0)}"],
            ["Service total", f"{summary.get('service_total', 0)}"],
            ["Modifications total", f"{summary.get('mod_total', 0)}"],
            ["Total cost of ownership", f"{summary.get('total_cost_of_ownership', 0)}"],
            ["Cost per km", str(summary.get("cost_per_km"))],
            ["Tracked km", f"{summary.get('total_km_tracked', 0)}"],
        ],
        col_widths=[200, 339],
    ))
    story.append(Spacer(1, 4))
    story.append(_pdf_style_table(
        ["Month", "Fuel", "Service", "Mods"],
        [
            [m.get("month", ""), str(m.get("fuel", 0)), str(m.get("service", 0)), str(m.get("mod", 0))]
            for m in tco.get("monthly", [])
        ],
        col_widths=[149, 130, 130, 130],
    ))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f"12-month forecast: {forecast.get('next_12_months', 0)} — "
        f"{tco.get('forecast_label', 'estimate')}; confidence {forecast.get('confidence', '')} "
        f"({forecast.get('confidence_basis', 'heuristic')}); basis: {forecast.get('basis', '')}",
        styles["BodyText"],
    ))
    for insight in tco.get("insights", []):
        story.append(Paragraph(f"• {insight}", styles["BodyText"]))
    story.append(Spacer(1, 12))

    story.append(Paragraph("Disclaimer", styles["Heading2"]))
    story.append(Paragraph(str(pack.get("disclaimer", "")), styles["BodyText"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(f"Schema version: {pack.get('schema_version', '')}", styles["BodyText"]))

    if pack.get("sample"):
        doc.build(story, onFirstPage=_sample_watermark, onLaterPages=_sample_watermark)
    else:
        doc.build(story)
    return buf.getvalue()


def export_logbook_csv(entries: list, fy: int) -> bytes:
    """ATO logbook CSV for an Australian financial year (ends 30 June)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([f"AutoBrain Logbook — FY{fy-1}/{str(fy)[2:]}"])
    writer.writerow(["Trip", "Start time", "End time", "Start odo", "End odo",
                     "Distance (km)", "Purpose", "Reason", "Start location", "End location"])
    for i, e in enumerate(entries, 1):
        writer.writerow([
            i,
            e.started_at.strftime("%Y-%m-%d %H:%M") if e.started_at else "",
            e.ended_at.strftime("%Y-%m-%d %H:%M") if e.ended_at else "",
            e.start_odometer_km or "", e.end_odometer_km or "",
            e.distance_km or "", e.purpose, e.reason or "",
            e.start_location or "", e.end_location or "",
        ])
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


def export_fuel_csv(logs: list, fy: int) -> bytes:
    """Fuel CSV for a financial year (fuel tax / reimbursement records)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([f"AutoBrain Fuel — FY{fy-1}/{str(fy)[2:]}"])
    writer.writerow(["Date", "Odometer (km)", "Litres", "Price/L", "Total cost",
                     "Full tank", "Distance (km)", "L/100km", "Notes", "Image"])
    for l in logs:
        writer.writerow([
            l.fill_date, l.odometer_km, l.litres, l.price_per_litre, l.total_cost,
            "yes" if l.is_full_tank else "no", l.distance_km or "",
            l.l_per_100km or "", l.notes or "",
            _photo_csv([l.receipt.file_key]) if l.receipt else "",
        ])
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


def export_user_profile(user: dict, vehicles: list) -> dict:
    """Serialize a full user profile (user + all vehicles + their data) as JSON."""
    return {"app": "autobrain", "version": 1, "user": user, "vehicles": vehicles}


def parse_user_profile(data: dict) -> tuple[dict, list]:
    """Split an exported profile back into (user dict, vehicles list)."""
    if not isinstance(data, dict) or data.get("app") != "autobrain":
        raise ValueError("Not an AutoBrain export file")
    return data.get("user", {}), data.get("vehicles", []) or []
