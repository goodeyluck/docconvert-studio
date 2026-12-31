"""Core document conversion engine for DocConvert Studio.

Supports:
- PDF -> Image (PNG/JPG/ZIP), Word (.docx), Excel (.xlsx), HWPX 2018 (XML 1.2), HWPX 2020 (XML 1.5)
- HWPX / Word / Excel / PowerPoint / Image / Text -> PDF
- PDF Merge, Page Selection, Rotation, File Size Optimization
- Table auto-detection (pdfplumber) and optional Tesseract OCR fallback
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import urllib.request
import urllib.error
import zipfile
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

import fitz  # PyMuPDF
import pdfplumber
from PIL import Image
from docx import Document
from docx.shared import Pt, Inches
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from pptx import Presentation

from .hwpx_builder import build_hwpx_bytes, extract_hwpx_content, convert_hwpx_version, rebuild_hwpx_clean


_XML_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")


def clean_xml_text(text: Any) -> str:
    """Strip NULL bytes and XML-incompatible control characters from extracted PDF text."""
    if text is None:
        return ""
    return _XML_ILLEGAL_RE.sub("", str(text))


OPTIMIZE_PRESETS = {
    "high": {"dpi": 200, "jpg_quality": 92, "garbage": 2, "deflate": True},
    "balanced": {"dpi": 144, "jpg_quality": 80, "garbage": 3, "deflate": True},
    "small": {"dpi": 96, "jpg_quality": 62, "garbage": 4, "deflate": True},
}


def find_korean_font() -> Optional[str]:
    candidates = [
        r"C:\Windows\Fonts\malgun.ttf",
        r"C:\Windows\Fonts\NanumGothic.ttf",
        r"C:\Windows\Fonts\gulim.ttc",
        r"C:\Windows\Fonts\batang.ttc",
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def parse_page_range(spec: Optional[str], total_pages: int) -> List[int]:
    """Parse 1-indexed page selection like '1-3, 5' into sorted unique 0-indexed list."""
    if not spec or not spec.strip():
        return list(range(total_pages))
    selected: List[int] = []
    seen = set()
    for token in spec.split(","):
        token = token.strip()
        if not token:
            continue
        if "-" in token:
            parts = token.split("-", 1)
            try:
                start = max(1, int(parts[0].strip()))
                end = min(total_pages, int(parts[1].strip()))
            except ValueError:
                continue
            if start > end:
                start, end = end, start
            for p in range(start - 1, end):
                if p not in seen:
                    selected.append(p)
                    seen.add(p)
        else:
            try:
                p = int(token) - 1
            except ValueError:
                continue
            if 0 <= p < total_pages and p not in seen:
                selected.append(p)
                seen.add(p)
    return selected if selected else list(range(total_pages))


def _is_ocr_available() -> bool:
    try:
        import pytesseract  # type: ignore
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _ocr_page_image(page: fitz.Page, lang: str = "kor+eng") -> str:
    try:
        import pytesseract  # type: ignore
        pix = page.get_pixmap(dpi=200)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        return pytesseract.image_to_string(img, lang=lang)
    except Exception:
        return ""


def _gemini_vision_ocr(png_bytes: bytes, api_key: str) -> Tuple[Optional[str], Optional[str]]:
    """Use Gemini Vision API to accurately transcribe Korean math worksheets & symbols."""
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash:generateContent?key={api_key.strip()}"
    )
    prompt = (
        "이 문서/수학 문제지 페이지의 모든 텍스트, 숫자, 선택지(①②③④⑤), 표, 수식을 "
        "원본 순서 그대로 정확하게 옮겨 적어 주세요.\n"
        "- 분수, 근호, 지수, 적분, 시그마, 그리스 문자 등 수학 기호는 깨지지 않게 "
        "표준 유니코드 또는 LaTeX($...$)로 표기하세요.\n"
        "- 표는 깔끔한 행/열 구분으로 작성하세요.\n"
        "- 불필요한 설명 없이 본문 내용만 출력하세요."
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": "image/png",
                            "data": base64.b64encode(png_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return clean_xml_text(text).strip(), None
    except urllib.error.HTTPError as exc:
        return None, f"Gemini API 오류 (HTTP {exc.code}): API 키와 사용량을 확인해 주세요."
    except Exception as exc:
        return None, f"Gemini Vision OCR 실패: {exc}"


def extract_pdf_data(
    pdf_path: str,
    page_range: Optional[str] = None,
    use_ocr: bool = False,
    ocr_lang: str = "kor+eng",
    detect_tables: bool = True,
    preserve_layout: bool = False,
    ai_ocr: bool = False,
    gemini_api_key: str = "",
    render_dpi: int = 160,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Extract paragraphs, tables, and optional layout images per selected page from a PDF."""
    notes: List[str] = []
    ocr_ready = _is_ocr_available() if (use_ocr and not ai_ocr) else False
    if use_ocr and not ai_ocr and not ocr_ready:
        notes.append("Tesseract OCR 미설치로 기본 텍스트 추출을 사용했습니다. (AI 수식 OCR을 켜면 수식 인식이 가능합니다)")
    if ai_ocr and not gemini_api_key.strip():
        notes.append("Gemini API 키가 입력되지 않아 기본 텍스트 추출을 사용했습니다.")
        ai_ocr = False

    doc = fitz.open(pdf_path)
    indices = parse_page_range(page_range, len(doc))
    pages_data: List[Dict[str, Any]] = []

    plumber_pdf = pdfplumber.open(pdf_path) if (detect_tables and not preserve_layout) else None
    try:
        for idx in indices:
            page = doc[idx]
            img_info = None
            png_bytes = None
            if preserve_layout or ai_ocr:
                pix = page.get_pixmap(dpi=render_dpi if preserve_layout else 180)
                png_bytes = pix.tobytes("png")
                if preserve_layout:
                    img_info = {"bytes": png_bytes, "width": pix.width, "height": pix.height}

            raw_text = ""
            if ai_ocr and png_bytes:
                ai_text, ai_err = _gemini_vision_ocr(png_bytes, gemini_api_key)
                if ai_text:
                    raw_text = ai_text
                    notes.append("AI 수식 OCR(Gemini Vision)을 적용했습니다.")
                elif ai_err:
                    notes.append(ai_err)
                    raw_text = page.get_text("text").strip()
            elif not preserve_layout:
                raw_text = page.get_text("text").strip()
                if (not raw_text or len(raw_text) < 10) and ocr_ready:
                    ocr_text = _ocr_page_image(page, ocr_lang).strip()
                    if ocr_text:
                        raw_text = ocr_text
                        notes.append(f"{idx + 1}페이지에 OCR 텍스트 인식을 적용했습니다.")

            paragraphs = [clean_xml_text(line).strip() for line in raw_text.splitlines() if clean_xml_text(line).strip()]
            tables: List[List[List[str]]] = []
            if plumber_pdf is not None and not ai_ocr and idx < len(plumber_pdf.pages):
                try:
                    extracted = plumber_pdf.pages[idx].extract_tables() or []
                    for t in extracted:
                        cleaned = [
                            [clean_xml_text(c).strip().replace("\n", " ") for c in row]
                            for row in t
                            if row and any(clean_xml_text(c).strip() for c in row)
                        ]
                        if cleaned:
                            tables.append(cleaned)
                except Exception:
                    pass

            if preserve_layout:
                notes.append("수학·도형 원본 보존 모드(고화질 이미지 삽입)가 적용되었습니다.")

            pages_data.append(
                {
                    "number": idx + 1,
                    "paragraphs": paragraphs,
                    "tables": tables,
                    "image": img_info,
                }
            )
    finally:
        if plumber_pdf is not None:
            plumber_pdf.close()
        doc.close()

    return pages_data, list(dict.fromkeys(notes))


def _create_text_pdf_doc(
    blocks: List[Dict[str, Any]],
    landscape: bool = False,
) -> fitz.Document:
    """Render structured text/table blocks to PDF with Korean font support."""
    doc = fitz.open()
    page_w, page_h = (842, 595) if landscape else (595, 842)
    margin = 42
    content_w = page_w - margin * 2
    font_path = find_korean_font()
    font_name = "korfont" if font_path else "helv"

    def new_page() -> fitz.Page:
        p = doc.new_page(width=page_w, height=page_h)
        if font_path:
            p.insert_font(fontname=font_name, fontfile=font_path)
        return p

    page = new_page()
    y = margin

    def ensure_space(needed: float):
        nonlocal page, y
        if y + needed > page_h - margin:
            page = new_page()
            y = margin

    for block in blocks:
        btype = block.get("type", "text")
        if btype == "page_break":
            if len(doc) > 0 and y > margin:
                page = new_page()
                y = margin
            continue

        if btype == "heading":
            text = str(block.get("text", "")).strip()
            if not text:
                continue
            ensure_space(28)
            rect = fitz.Rect(margin, y, margin + content_w, page_h - margin)
            rc = page.insert_textbox(
                rect,
                text,
                fontsize=14,
                fontname=font_name,
                color=(0.08, 0.14, 0.28),
            )
            lines_used = max(1, (len(text) // 42) + 1)
            y += max(24, lines_used * 20)
            if rc < 0:
                page = new_page()
                y = margin
            continue

        if btype == "text":
            text = str(block.get("text", "")).strip()
            if not text:
                y += 6
                continue
            fontsize = float(block.get("fontsize", 10.5))
            line_h = fontsize * 1.48
            # Wrap long lines safely
            max_chars = max(20, int(content_w / (fontsize * 0.72)))
            wrapped_lines: List[str] = []
            for raw_line in text.splitlines():
                if not raw_line:
                    wrapped_lines.append("")
                    continue
                for i in range(0, len(raw_line), max_chars):
                    wrapped_lines.append(raw_line[i : i + max_chars])

            for line in wrapped_lines:
                ensure_space(line_h + 2)
                page.insert_text(
                    (margin, y + fontsize),
                    line,
                    fontsize=fontsize,
                    fontname=font_name,
                    color=(0.12, 0.16, 0.22),
                )
                y += line_h
            y += 4
            continue

        if btype == "table":
            rows = block.get("rows", [])
            if not rows:
                continue
            col_cnt = max(len(r) for r in rows)
            col_w = content_w / max(1, col_cnt)
            row_h = 20
            y += 6
            for r_idx, row in enumerate(rows):
                ensure_space(row_h + 2)
                if r_idx == 0:
                    bg = fitz.Rect(margin, y, margin + content_w, y + row_h)
                    page.draw_rect(bg, color=(0.78, 0.82, 0.89), fill=(0.93, 0.95, 0.99), width=0.6)
                for c_idx in range(col_cnt):
                    cell_rect = fitz.Rect(
                        margin + c_idx * col_w,
                        y,
                        margin + (c_idx + 1) * col_w,
                        y + row_h,
                    )
                    page.draw_rect(cell_rect, color=(0.78, 0.82, 0.89), width=0.5)
                    val = str(row[c_idx]) if c_idx < len(row) and row[c_idx] is not None else ""
                    val = val.replace("\n", " ").strip()
                    max_cell_chars = max(4, int((col_w - 8) / 7.2))
                    if len(val) > max_cell_chars:
                        val = val[: max_cell_chars - 1] + "…"
                    page.insert_text(
                        (cell_rect.x0 + 4, cell_rect.y0 + 13),
                        val,
                        fontsize=8.5,
                        fontname=font_name,
                        color=(0.1, 0.14, 0.2),
                    )
                y += row_h
            y += 10

    return doc


def _save_pdf_optimized(doc: fitz.Document, out_path: str, optimize: str = "balanced") -> None:
    preset = OPTIMIZE_PRESETS.get(optimize, OPTIMIZE_PRESETS["balanced"])
    try:
        doc.subset_fonts()
    except Exception:
        pass
    doc.save(
        out_path,
        garbage=preset["garbage"],
        deflate=preset["deflate"],
        clean=True,
    )
    doc.close()


def convert_file(
    input_path: str,
    target_format: str,
    output_dir: str,
    original_name: str,
    options: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Convert a single file to the target format."""
    options = options or {}
    stem = Path(original_name).stem or "converted"
    ext = Path(original_name).suffix.lower()
    target = target_format.lower().strip()
    page_range = options.get("page_range")
    rotation = int(options.get("rotation", 0) or 0) % 360
    optimize = options.get("optimize", "balanced")
    use_ocr = bool(options.get("ocr", False))
    ocr_lang = str(options.get("ocr_lang", "kor+eng"))
    detect_tables = bool(options.get("detect_tables", True))
    preserve_layout = bool(options.get("preserve_layout", False))
    ai_ocr = bool(options.get("ai_ocr", False))
    gemini_api_key = str(options.get("gemini_api_key", "") or "")
    preset = OPTIMIZE_PRESETS.get(optimize, OPTIMIZE_PRESETS["balanced"])

    notes: List[str] = []
    out_filename = ""
    out_path = ""

    # ── PDF -> Other Formats ─────────────────────────────────────────
    if ext == ".pdf" and target in ("png", "jpg", "jpeg"):
        fmt = "jpg" if target in ("jpg", "jpeg") else "png"
        doc = fitz.open(input_path)
        indices = parse_page_range(page_range, len(doc))
        if len(indices) == 1:
            page = doc[indices[0]]
            if rotation:
                page.set_rotation((page.rotation + rotation) % 360)
            pix = page.get_pixmap(dpi=preset["dpi"])
            out_filename = f"{stem}_p{indices[0] + 1}.{fmt}"
            out_path = os.path.join(output_dir, out_filename)
            if fmt == "jpg":
                img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
                img.save(out_path, "JPEG", quality=preset["jpg_quality"], optimize=True)
            else:
                pix.save(out_path)
        else:
            out_filename = f"{stem}_{fmt}_pages.zip"
            out_path = os.path.join(output_dir, out_filename)
            with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for idx in indices:
                    page = doc[idx]
                    if rotation:
                        page.set_rotation((page.rotation + rotation) % 360)
                    pix = page.get_pixmap(dpi=preset["dpi"])
                    if fmt == "jpg":
                        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
                        buf = io.BytesIO()
                        img.save(buf, "JPEG", quality=preset["jpg_quality"], optimize=True)
                        zf.writestr(f"{stem}_page_{idx + 1}.jpg", buf.getvalue())
                    else:
                        zf.writestr(f"{stem}_page_{idx + 1}.png", pix.tobytes("png"))
            notes.append(f"총 {len(indices)}페이지를 ZIP으로 묶어 저장했습니다.")
        doc.close()

    elif ext == ".pdf" and target == "docx":
        pages_data, notes = extract_pdf_data(
            input_path, page_range, use_ocr, ocr_lang, detect_tables,
            preserve_layout=preserve_layout, ai_ocr=ai_ocr,
            gemini_api_key=gemini_api_key, render_dpi=preset["dpi"],
        )
        word = Document()
        style = word.styles["Normal"]
        style.font.name = "맑은 고딕"
        style.font.size = Pt(10.5)
        word.add_heading(clean_xml_text(stem), level=1)
        for i, p in enumerate(pages_data):
            if i > 0:
                word.add_page_break()
            word.add_heading(f"페이지 {p['number']}", level=2)
            if p.get("image") and p["image"].get("bytes"):
                word.add_picture(io.BytesIO(p["image"]["bytes"]), width=Inches(6.3))
            for para in p["paragraphs"]:
                word.add_paragraph(clean_xml_text(para))
            for tbl_rows in p["tables"]:
                if not tbl_rows:
                    continue
                col_cnt = max(len(r) for r in tbl_rows)
                t = word.add_table(rows=len(tbl_rows), cols=col_cnt)
                t.style = "Table Grid"
                for r_idx, row in enumerate(tbl_rows):
                    for c_idx in range(col_cnt):
                        val = row[c_idx] if c_idx < len(row) else ""
                        t.cell(r_idx, c_idx).text = clean_xml_text(val)
        out_filename = f"{stem}.docx"
        out_path = os.path.join(output_dir, out_filename)
        word.save(out_path)

    elif ext == ".pdf" and target == "xlsx":
        pages_data, notes = extract_pdf_data(
            input_path, page_range, use_ocr, ocr_lang, True,
            preserve_layout=False, ai_ocr=ai_ocr, gemini_api_key=gemini_api_key,
        )
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        header_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
        header_font = Font(bold=True, color="0F172A")
        sheet_count = 0
        for p in pages_data:
            if p["tables"]:
                for t_idx, rows in enumerate(p["tables"], start=1):
                    ws = wb.create_sheet(title=f"P{p['number']}_Table{t_idx}"[:31])
                    sheet_count += 1
                    for r_idx, row in enumerate(rows, start=1):
                        for c_idx, val in enumerate(row, start=1):
                            cell = ws.cell(row=r_idx, column=c_idx, value=clean_xml_text(val))
                            cell.alignment = Alignment(wrap_text=True, vertical="center")
                            if r_idx == 1:
                                cell.fill = header_fill
                                cell.font = header_font
            else:
                ws = wb.create_sheet(title=f"Page_{p['number']}"[:31])
                sheet_count += 1
                ws.cell(row=1, column=1, value=f"페이지 {p['number']} 텍스트").font = header_font
                for r_idx, line in enumerate(p["paragraphs"], start=2):
                    ws.cell(row=r_idx, column=1, value=clean_xml_text(line))
        if sheet_count == 0:
            ws = wb.create_sheet(title="Sheet1")
            ws.cell(row=1, column=1, value="추출된 내용이 없습니다.")
        out_filename = f"{stem}.xlsx"
        out_path = os.path.join(output_dir, out_filename)
        wb.save(out_path)

    elif ext == ".pdf" and target in ("hwpx_2018", "hwpx_2020"):
        xml_ver = "1.2" if target == "hwpx_2018" else "1.5"
        pages_data, notes = extract_pdf_data(
            input_path, page_range, use_ocr, ocr_lang, detect_tables,
            preserve_layout=preserve_layout, ai_ocr=ai_ocr,
            gemini_api_key=gemini_api_key, render_dpi=preset["dpi"],
        )
        hwpx_bytes = build_hwpx_bytes(pages_data, title=stem, xml_version=xml_ver)
        suffix = "2018_xml12" if xml_ver == "1.2" else "2020_xml15"
        out_filename = f"{stem}_{suffix}.hwpx"
        out_path = os.path.join(output_dir, out_filename)
        with open(out_path, "wb") as f:
            f.write(hwpx_bytes)
        notes.append(f"HWPX OWPML XML {xml_ver} 표준 패키지로 생성되었습니다.")

    elif ext == ".pdf" and target == "pdf":
        # Page selection, rotation, optimization
        src = fitz.open(input_path)
        dst = fitz.open()
        indices = parse_page_range(page_range, len(src))
        for idx in indices:
            dst.insert_pdf(src, from_page=idx, to_page=idx)
            if rotation:
                dst[-1].set_rotation((dst[-1].rotation + rotation) % 360)
        src.close()
        out_filename = f"{stem}_optimized.pdf"
        out_path = os.path.join(output_dir, out_filename)
        _save_pdf_optimized(dst, out_path, optimize)
        notes.append(f"{len(indices)}페이지 편집 및 최적화({optimize}) 완료.")

    # ── Other Formats -> PDF ─────────────────────────────────────────
    elif ext == ".hwpx" and target == "hwpx_2018_clean":
        out_filename = f"{stem}_2018_clean.hwpx"
        out_path = os.path.join(output_dir, out_filename)
        hwpx_bytes = rebuild_hwpx_clean(input_path, title=stem, xml_version="1.2")
        with open(out_path, "wb") as f:
            f.write(hwpx_bytes)
        notes.append("한글 2018 순수 XML 1.2 규격으로 새로 재구성했습니다. (2020 전용 태그 완전 제거)")
        notes.append("상위 버전 파일이 한글 2018에서 깨져 열릴 때 사용하세요.")

    elif ext == ".hwpx" and target in ("hwpx_2018", "hwpx_2020"):
        xml_ver = "1.2" if target == "hwpx_2018" else "1.5"
        suffix = "2018_xml12" if xml_ver == "1.2" else "2020_xml15"
        out_filename = f"{stem}_{suffix}.hwpx"
        out_path = os.path.join(output_dir, out_filename)
        info = convert_hwpx_version(input_path, out_path, target_xml_version=xml_ver)
        notes.append(
            f"한글 문서 버전 변환 완료: XML {info['source_version']} → XML {info['target_version']} ({info['label']})"
        )
        notes.append("줄 배치 캐시(linesegarray) 제거 적용. 만약 여전히 깨지면 '한글 2018 깨짐 방지 재구성'을 선택하세요.")

    elif ext == ".hwpx" and target == "pdf":
        data = extract_hwpx_content(input_path)
        blocks: List[Dict[str, Any]] = [
            {"type": "heading", "text": f"{stem} (HWPX XML {data['xml_version']})"}
        ]
        for p in data["paragraphs"]:
            blocks.append({"type": "text", "text": p})
        for tbl in data["tables"]:
            blocks.append({"type": "table", "rows": tbl})
        doc = _create_text_pdf_doc(blocks)
        out_filename = f"{stem}.pdf"
        out_path = os.path.join(output_dir, out_filename)
        _save_pdf_optimized(doc, out_path, optimize)

    elif ext == ".docx" and target == "pdf":
        word = Document(input_path)
        blocks = [{"type": "heading", "text": stem}]
        for p in word.paragraphs:
            if p.text.strip():
                blocks.append({"type": "text", "text": p.text})
        for tbl in word.tables:
            rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            if rows:
                blocks.append({"type": "table", "rows": rows})
        doc = _create_text_pdf_doc(blocks)
        out_filename = f"{stem}.pdf"
        out_path = os.path.join(output_dir, out_filename)
        _save_pdf_optimized(doc, out_path, optimize)

    elif ext == ".xlsx" and target == "pdf":
        wb = openpyxl.load_workbook(input_path, data_only=True)
        blocks = []
        for s_idx, name in enumerate(wb.sheetnames):
            if s_idx > 0:
                blocks.append({"type": "page_break"})
            blocks.append({"type": "heading", "text": f"시트: {name}"})
            ws = wb[name]
            rows = []
            for row in ws.iter_rows(values_only=True):
                cleaned = ["" if v is None else str(v) for v in row]
                if any(c.strip() for c in cleaned):
                    rows.append(cleaned)
            if rows:
                blocks.append({"type": "table", "rows": rows[:200]})
        doc = _create_text_pdf_doc(blocks, landscape=True)
        out_filename = f"{stem}.pdf"
        out_path = os.path.join(output_dir, out_filename)
        _save_pdf_optimized(doc, out_path, optimize)

    elif ext == ".pptx" and target == "pdf":
        prs = Presentation(input_path)
        blocks = []
        for s_idx, slide in enumerate(prs.slides, start=1):
            if s_idx > 1:
                blocks.append({"type": "page_break"})
            blocks.append({"type": "heading", "text": f"슬라이드 {s_idx}"})
            for shape in slide.shapes:
                if shape.has_text_frame:
                    txt = shape.text_frame.text.strip()
                    if txt:
                        blocks.append({"type": "text", "text": txt})
                if shape.has_table:
                    rows = [[c.text.strip() for c in r.cells] for r in shape.table.rows]
                    if rows:
                        blocks.append({"type": "table", "rows": rows})
        doc = _create_text_pdf_doc(blocks, landscape=True)
        out_filename = f"{stem}.pdf"
        out_path = os.path.join(output_dir, out_filename)
        _save_pdf_optimized(doc, out_path, optimize)

    elif ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp") and target == "pdf":
        img = Image.open(input_path).convert("RGB")
        if optimize == "small" and max(img.size) > 1600:
            img.thumbnail((1600, 1600))
        elif optimize == "balanced" and max(img.size) > 2200:
            img.thumbnail((2200, 2200))
        if rotation:
            img = img.rotate(-rotation, expand=True)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=preset["jpg_quality"], optimize=True)
        doc = fitz.open()
        w, h = img.size
        page = doc.new_page(width=w, height=h)
        page.insert_image(fitz.Rect(0, 0, w, h), stream=buf.getvalue())
        out_filename = f"{stem}.pdf"
        out_path = os.path.join(output_dir, out_filename)
        _save_pdf_optimized(doc, out_path, optimize)

    elif ext in (".txt", ".md", ".csv") and target == "pdf":
        raw_bytes = Path(input_path).read_bytes()
        text = None
        for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
            try:
                text = raw_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw_bytes.decode("utf-8", errors="replace")
        blocks = [
            {"type": "heading", "text": stem},
            {"type": "text", "text": text, "fontsize": 10},
        ]
        doc = _create_text_pdf_doc(blocks)
        out_filename = f"{stem}.pdf"
        out_path = os.path.join(output_dir, out_filename)
        _save_pdf_optimized(doc, out_path, optimize)

    elif ext == ".hwp":
        raise ValueError(
            "구형 바이너리 .hwp 파일은 직접 변환할 수 없습니다. "
            "한글 프로그램에서 '다른 이름으로 저장 → 한글 표준 문서(.hwpx)'로 저장 후 업로드해 주세요."
        )
    else:
        raise ValueError(f"지원하지 않는 변환 조합입니다: {ext} → {target}")

    return {
        "filename": out_filename,
        "path": out_path,
        "size": os.path.getsize(out_path),
        "notes": notes,
    }


def merge_pdfs(input_paths: List[str], output_path: str, optimize: str = "balanced") -> Dict[str, Any]:
    """Merge multiple PDF files in order."""
    if len(input_paths) < 2:
        raise ValueError("병합하려면 최소 2개 이상의 PDF 파일이 필요합니다.")
    merged = fitz.open()
    total_pages = 0
    for path in input_paths:
        src = fitz.open(path)
        total_pages += len(src)
        merged.insert_pdf(src)
        src.close()
    _save_pdf_optimized(merged, output_path, optimize)
    return {
        "path": output_path,
        "pages": total_pages,
        "size": os.path.getsize(output_path),
    }
