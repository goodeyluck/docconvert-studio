"""Automated compatibility test suite for DocConvert Studio.

Generates synthetic sample files in a temp directory and verifies:
- PDF -> PNG, JPG, DOCX, XLSX, HWPX 2018 (XML 1.2), HWPX 2020 (XML 1.5), PDF optimize/rotate/select
- HWPX, DOCX, XLSX, PPTX, PNG, TXT -> PDF
- PDF Merge
- HWPX XML version validation
"""

from __future__ import annotations

import os
import sys
import tempfile
import zipfile
from pathlib import Path

import fitz
from PIL import Image
from docx import Document
import openpyxl
from pptx import Presentation

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.converter import convert_file, merge_pdfs
from server.hwpx_builder import extract_hwpx_content


def _make_sample_pdf(path: Path) -> None:
    doc = fitz.open()
    for p_idx in range(2):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 70), f"DocConvert Sample Page {p_idx + 1}", fontsize=16)
        page.insert_text((50, 110), "Item | Quantity | Price", fontsize=11)
        page.insert_text((50, 130), "Apple | 3 | 3000", fontsize=11)
        # Draw simple bordered table so pdfplumber detects it
        rect = fitz.Rect(50, 170, 350, 230)
        page.draw_rect(rect)
        page.draw_line((150, 170), (150, 230))
        page.draw_line((250, 170), (250, 230))
        page.draw_line((50, 200), (350, 200))
        page.insert_text((60, 190), "Col A")
        page.insert_text((160, 190), "Col B")
        page.insert_text((260, 190), "Col C")
        page.insert_text((60, 220), "Val 1")
        page.insert_text((160, 220), "Val 2")
        page.insert_text((260, 220), "Val 3")
    doc.save(str(path))
    doc.close()


def _make_sample_docx(path: Path) -> None:
    d = Document()
    d.add_heading("워드 샘플 문서", level=1)
    d.add_paragraph("한글 및 영문 변환 테스트 문장입니다.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text = "항목"
    t.cell(0, 1).text = "값"
    t.cell(1, 0).text = "테스트"
    t.cell(1, 1).text = "성공"
    d.save(str(path))


def _make_sample_xlsx(path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "매출"
    ws.append(["품목", "수량", "금액"])
    ws.append(["노트북", 2, 2400000])
    ws.append(["마우스", 5, 150000])
    wb.save(str(path))


def _make_sample_pptx(path: Path) -> None:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "발표 자료 테스트"
    slide.placeholders[1].text = "DocConvert Studio PPTX -> PDF 변환 확인"
    prs.save(str(path))


def _make_sample_image(path: Path) -> None:
    img = Image.new("RGB", (640, 480), color=(37, 99, 235))
    img.save(str(path))


def _make_sample_txt(path: Path) -> None:
    path.write_text("안녕하세요!\n텍스트 → PDF 변환 호환성 테스트입니다.\nLine 3: OK", encoding="utf-8")


def run_all_tests() -> None:
    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        out = tmp / "out"
        out.mkdir()

        pdf = tmp / "sample.pdf"
        docx = tmp / "sample.docx"
        xlsx = tmp / "sample.xlsx"
        pptx = tmp / "sample.pptx"
        img = tmp / "sample.png"
        txt = tmp / "sample.txt"

        _make_sample_pdf(pdf)
        _make_sample_docx(docx)
        _make_sample_xlsx(xlsx)
        _make_sample_pptx(pptx)
        _make_sample_image(img)
        _make_sample_txt(txt)

        # 1. PDF -> Other
        cases_from_pdf = [
            ("png", {"page_range": "1"}),
            ("jpg", {"page_range": "1-2"}),
            ("docx", {"detect_tables": True}),
            ("xlsx", {"detect_tables": True}),
            ("hwpx_2018", {"detect_tables": True}),
            ("hwpx_2020", {"detect_tables": True}),
            ("pdf", {"page_range": "1", "rotation": 90, "optimize": "small"}),
        ]
        hwpx_2020_path = None
        for fmt, opts in cases_from_pdf:
            res = convert_file(str(pdf), fmt, str(out), pdf.name, opts)
            assert os.path.exists(res["path"]) and res["size"] > 0, f"Failed PDF->{fmt}"
            if fmt == "hwpx_2018":
                with zipfile.ZipFile(res["path"], "r") as zf:
                    assert b'xmlVersion="1.2"' in zf.read("version.xml"), "HWPX 2018 must be XML 1.2"
            if fmt == "hwpx_2020":
                hwpx_2020_path = res["path"]
                with zipfile.ZipFile(res["path"], "r") as zf:
                    assert b'xmlVersion="1.5"' in zf.read("version.xml"), "HWPX 2020 must be XML 1.5"
                parsed = extract_hwpx_content(res["path"])
                assert parsed["xml_version"] == "1.5"
                assert len(parsed["paragraphs"]) > 0
            results.append((f"PDF -> {fmt}", "PASS", f"{res['size']} bytes"))

        # 2. Other -> PDF
        cases_to_pdf = [
            (Path(hwpx_2020_path), "HWPX -> PDF"),
            (docx, "DOCX -> PDF"),
            (xlsx, "XLSX -> PDF"),
            (pptx, "PPTX -> PDF"),
            (img, "PNG -> PDF"),
            (txt, "TXT -> PDF"),
        ]
        for src_path, label in cases_to_pdf:
            res = convert_file(str(src_path), "pdf", str(out), src_path.name, {"optimize": "balanced"})
            assert os.path.exists(res["path"]) and res["size"] > 0, f"Failed {label}"
            check = fitz.open(res["path"])
            assert len(check) >= 1
            check.close()
            results.append((label, "PASS", f"{res['size']} bytes"))

        # 3. PDF Merge
        merged_out = out / "merged.pdf"
        mres = merge_pdfs([str(pdf), str(pdf)], str(merged_out), optimize="balanced")
        assert mres["pages"] == 4 and mres["size"] > 0
        results.append(("PDF Merge (2x2p)", "PASS", f"{mres['pages']} pages, {mres['size']} bytes"))

    print("=== DocConvert Studio 형식별 호환성 테스트 결과 ===")
    for name, status, detail in results:
        print(f"  [{status}] {name:<20} ({detail})")
    print(f"\n총 {len(results)}/{len(results)} 테스트 통과!")


if __name__ == "__main__":
    run_all_tests()
