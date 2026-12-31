"""HWPX (OWPML XML) builder and reader supporting Hancom 2018 (XML 1.2) and 2020 (XML 1.5).

Note: Generates open-standard .hwpx (ZIP + XML) files only, never legacy binary .hwp.
"""

from __future__ import annotations

import io
import re
import zipfile
from typing import List, Dict, Any, Optional
from xml.sax.saxutils import escape as _xml_escape
from lxml import etree

_XML_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")


def escape(text: Any) -> str:
    return _xml_escape(_XML_ILLEGAL_RE.sub("", str(text or "")))


HWPX_NS = {
    "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
    "hs": "http://www.hancom.co.kr/hwpml/2011/section",
    "hh": "http://www.hancom.co.kr/hwpml/2011/head",
    "hc": "http://www.hancom.co.kr/hwpml/2011/core",
    "ha": "http://www.hancom.co.kr/hwpml/2011/app",
    "hv": "http://www.hancom.co.kr/hwpml/2011/version",
}

VERSION_META = {
    "1.2": {
        "label": "한글 2018 (XML 1.2)",
        "xml_version": "1.2",
        "application": "Hancom Office Hangul 2018",
        "app_version": "10.0.0.0",
        "major": "1",
        "minor": "2",
        "micro": "0",
        "build": "0",
    },
    "1.5": {
        "label": "한글 2020 (XML 1.5)",
        "xml_version": "1.5",
        "application": "Hancom Office Hangul 2020",
        "app_version": "11.0.0.0",
        "major": "1",
        "minor": "5",
        "micro": "0",
        "build": "0",
    },
}


def _build_mimetype() -> bytes:
    return b"application/hwp+zip"


def _build_container_xml() -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf">'
        "<ocf:rootfiles>"
        '<ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
        "</ocf:rootfiles>"
        "</ocf:container>"
    ).encode("utf-8")


def _build_version_xml(meta: Dict[str, str]) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" '
        'tagetApplication="WORDPROCESSOR" '
        f'major="{meta["major"]}" minor="{meta["minor"]}" micro="{meta["micro"]}" '
        f'buildNumber="{meta["build"]}" os="1" xmlVersion="{meta["xml_version"]}" '
        f'application="{escape(meta["application"])}" appVersion="{meta["app_version"]}"/>'
    ).encode("utf-8")


def _build_content_hpf(title: str, meta: Dict[str, str], image_items: Optional[List[Dict[str, Any]]] = None) -> bytes:
    safe_title = escape(title or "Converted Document")
    img_manifest = ""
    for item in image_items or []:
        img_manifest += (
            f'<opf:item id="{item["id"]}" href="BinData/{item["filename"]}" '
            f'media-type="{item.get("mime", "image/png")}" isEmbeded="1"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<opf:package xmlns:opf="http://www.idpf.org/2007/opf/" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
        'xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" '
        f'version="{meta["xml_version"]}" unique-identifier="" id="">'
        "<opf:metadata>"
        f"<opf:title>{safe_title}</opf:title>"
        "<opf:language>ko</opf:language>"
        f'<opf:meta name="creator" content="text">DocConvert Studio</opf:meta>'
        f'<opf:meta name="description" content="text">{escape(meta["label"])}</opf:meta>'
        "</opf:metadata>"
        "<opf:manifest>"
        '<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
        '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
        + img_manifest
        + "</opf:manifest>"
        "<opf:spine>"
        '<opf:itemref idref="header" linear="yes"/>'
        '<opf:itemref idref="section0" linear="yes"/>'
        "</opf:spine>"
        "</opf:package>"
    ).encode("utf-8")


def _build_header_xml(meta: Dict[str, str]) -> bytes:
    v = meta["xml_version"]
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" '
        'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core" '
        f'version="{v}" secCnt="1">'
        '<hh:beginNum page="1" footnote="1" endnote="1" pic="1" tbl="1" equation="1"/>'
        "<hh:refList>"
        '<hh:fontfaces itemCnt="1">'
        '<hh:fontface lang="HANGUL" fontCnt="1">'
        '<hh:font id="0" face="맑은 고딕" type="TTF" isEmbedded="0"/>'
        "</hh:fontface>"
        "</hh:fontfaces>"
        '<hh:charProperties itemCnt="2">'
        '<hh:charPr id="0" height="1000" textColor="#000000" shadeColor="none" '
        'useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="0">'
        '<hh:fontRef hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        "</hh:charPr>"
        '<hh:charPr id="1" height="1200" textColor="#1E293B" shadeColor="none" '
        'useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="0">'
        '<hh:fontRef hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        "<hh:bold/>"
        "</hh:charPr>"
        "</hh:charProperties>"
        '<hh:paraProperties itemCnt="1">'
        '<hh:paraPr id="0" tabPrIDRef="0" condense="0" fontLineHeight="0" snapToGrid="1" '
        'suppressLineNumbers="0" checked="0">'
        '<hh:align horizontal="LEFT" vertical="BASELINE"/>'
        '<hh:lineSpacing type="PERCENT" value="160" unit="HWPUNIT"/>'
        "</hh:paraPr>"
        "</hh:paraProperties>"
        '<hh:borderFills itemCnt="1">'
        '<hh:borderFill id="1" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
        '<hh:leftBorder type="SOLID" width="0.12 mm" color="#CBD5E1"/>'
        '<hh:rightBorder type="SOLID" width="0.12 mm" color="#CBD5E1"/>'
        '<hh:topBorder type="SOLID" width="0.12 mm" color="#CBD5E1"/>'
        '<hh:bottomBorder type="SOLID" width="0.12 mm" color="#CBD5E1"/>'
        "</hh:borderFill>"
        "</hh:borderFills>"
        "</hh:refList>"
        "</hh:head>"
    ).encode("utf-8")


def _paragraph_xml(text: str, pid: int, char_pr: int = 0, page_break: int = 0) -> str:
    safe_text = escape(text)
    return (
        f'<hp:p id="{pid}" paraPrIDRef="0" styleIDRef="0" '
        f'pageBreak="{page_break}" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="{char_pr}"><hp:t>{safe_text}</hp:t></hp:run>'
        "</hp:p>"
    )


def _table_xml(rows: List[List[str]], tid: int, pid: int) -> str:
    if not rows:
        return ""
    col_cnt = max(len(r) for r in rows)
    row_cnt = len(rows)
    cell_width = max(4000, int(42000 / max(1, col_cnt)))
    total_width = cell_width * col_cnt
    row_xmls: List[str] = []

    for r_idx, row in enumerate(rows):
        cells_xml: List[str] = []
        for c_idx in range(col_cnt):
            val = row[c_idx] if c_idx < len(row) and row[c_idx] is not None else ""
            safe_val = escape(str(val).strip())
            char_pr = 1 if r_idx == 0 else 0
            cells_xml.append(
                f'<hp:tc name="" header="{1 if r_idx == 0 else 0}" hasMargin="0" '
                'protect="0" editable="0" dirty="0" borderFillIDRef="1">'
                f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" '
                'linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" '
                'hasTextRef="0" hasNumRef="0">'
                f'<hp:p id="{pid + 1000 + r_idx * 100 + c_idx}" paraPrIDRef="0" styleIDRef="0" '
                'pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="{char_pr}"><hp:t>{safe_val}</hp:t></hp:run>'
                "</hp:p></hp:subList>"
                f'<hp:cellAddr colAddr="{c_idx}" rowAddr="{r_idx}"/>'
                '<hp:cellSpan colSpan="1" rowSpan="1"/>'
                f'<hp:cellSz width="{cell_width}" height="2200"/>'
                '<hp:cellMargin left="400" right="400" top="200" bottom="200"/>'
                "</hp:tc>"
            )
        row_xmls.append("<hp:tr>" + "".join(cells_xml) + "</hp:tr>")

    return (
        f'<hp:p id="{pid}" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        '<hp:run charPrIDRef="0">'
        f'<hp:tbl id="{tid}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" '
        f'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" '
        f'repeatHeader="1" rowCnt="{row_cnt}" colCnt="{col_cnt}" cellSpacing="0" '
        'borderFillIDRef="1" noAdjust="0">'
        f'<hp:sz width="{total_width}" widthRelTo="ABSOLUTE" height="{row_cnt * 2200}" '
        'heightRelTo="ABSOLUTE" protect="0"/>'
        "<hp:pos treatAsChar=\"1\" affectLSpacing=\"0\" flowWithText=\"1\" allowOverlap=\"0\" "
        "holdAnchorAndSO=\"0\" vertRelTo=\"PARA\" horzRelTo=\"PARA\" vertAlign=\"TOP\" "
        "horzAlign=\"LEFT\" vertOffset=\"0\" horzOffset=\"0\"/>"
        + "".join(row_xmls)
        + "</hp:tbl></hp:run></hp:p>"
    )


def _pic_xml(bin_id: str, pic_id: int, pid: int, width_px: int, height_px: int) -> str:
    # A4 usable width ~ 48000 hwpunits
    max_w = 47000
    scale = max_w / max(1, width_px)
    w_hu = int(width_px * scale)
    h_hu = min(68000, int(height_px * scale))
    if h_hu == 68000 and height_px > 0:
        w_hu = int(width_px * (68000 / height_px))
    return (
        f'<hp:p id="{pid}" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        '<hp:run charPrIDRef="0">'
        f'<hp:pic id="{pic_id}" zOrder="0" numberingType="PICTURE" textWrap="TOP_AND_BOTTOM" '
        'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" href="" groupLevel="0" instid="'
        f'{pic_id}" reverse="0">'
        '<hp:offset x="0" y="0"/>'
        f'<hp:orgSz width="{w_hu}" height="{h_hu}"/>'
        f'<hp:curSz width="{w_hu}" height="{h_hu}"/>'
        '<hp:flip horizontal="0" vertical="0"/>'
        '<hp:rotationInfo angle="0" centerX="0" centerY="0" rotateimage="1"/>'
        '<hp:renderingInfo>'
        '<hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        '<hc:scaMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        '<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        '</hp:renderingInfo>'
        f'<hc:img binaryItemIDRef="{bin_id}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/>'
        '<hp:imgRect>'
        '<hc:pt0 x="0" y="0"/>'
        f'<hc:pt1 x="{w_hu}" y="0"/>'
        f'<hc:pt2 x="{w_hu}" y="{h_hu}"/>'
        f'<hc:pt3 x="0" y="{h_hu}"/>'
        '</hp:imgRect>'
        f'<hp:imgClip left="0" right="{width_px * 75}" top="0" bottom="{height_px * 75}"/>'
        '<hp:inMargin left="0" right="0" top="0" bottom="0"/>'
        f'<hp:imgDim dimwidth="{width_px * 75}" dimheight="{height_px * 75}"/>'
        f'<hp:sz width="{w_hu}" widthRelTo="ABSOLUTE" height="{h_hu}" heightRelTo="ABSOLUTE" protect="0"/>'
        '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" '
        'holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="PARA" vertAlign="TOP" '
        'horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
        '</hp:pic></hp:run></hp:p>'
    )


def build_hwpx_bytes(
    pages: List[Dict[str, Any]],
    title: str = "Converted Document",
    xml_version: str = "1.5",
) -> bytes:
    """Create a valid HWPX ZIP container from extracted PDF pages.

    pages: [{"number": 1, "paragraphs": [...], "tables": [[[...], ...]], "image": {...}}, ...]
    xml_version: "1.2" (한글 2018) or "1.5" (한글 2020+)
    """
    if xml_version not in VERSION_META:
        xml_version = "1.5"
    meta = VERSION_META[xml_version]

    parts: List[str] = []
    image_items: List[Dict[str, Any]] = []
    pid = 1
    tid = 1
    pic_id = 1

    # Section property on first paragraph (A4 Portrait)
    sec_pr = (
        '<hp:secPr textDirection="HORIZONTAL" spaceColumns="1134" tabStop="8000" '
        'outlineShapeIDRef="1" memoShapeIDRef="0" textVerticalWidthHead="0" masterPageCnt="0">'
        '<hp:pagePr landscape="WIDELY" width="59528" height="84188" gutterType="LEFT_ONLY">'
        '<hp:margin header="4252" footer="4252" gutter="0" left="5669" right="5669" top="5669" bottom="4252"/>'
        "</hp:pagePr>"
        "</hp:secPr>"
    )

    parts.append(
        f'<hp:p id="{pid}" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="1">{sec_pr}<hp:t>{escape(title)} — {escape(meta["label"])}</hp:t></hp:run>'
        "</hp:p>"
    )
    pid += 1

    for idx, page in enumerate(pages):
        page_num = page.get("number", idx + 1)
        if idx > 0:
            parts.append(_paragraph_xml(f"[페이지 {page_num}]", pid, char_pr=1, page_break=1))
            pid += 1
        else:
            parts.append(_paragraph_xml(f"[페이지 {page_num}]", pid, char_pr=1, page_break=0))
            pid += 1

        img = page.get("image")
        if img and img.get("bytes"):
            bin_id = f"image{pic_id}"
            fname = f"page_{page_num}.png"
            image_items.append({
                "id": bin_id,
                "filename": fname,
                "mime": "image/png",
                "bytes": img["bytes"],
            })
            parts.append(_pic_xml(bin_id, pic_id, pid, img.get("width", 1200), img.get("height", 1700)))
            pic_id += 1
            pid += 1

        for para in page.get("paragraphs", []):
            text = str(para).strip()
            if text:
                parts.append(_paragraph_xml(text, pid, char_pr=0))
                pid += 1

        for table in page.get("tables", []):
            if table:
                parts.append(_table_xml(table, tid, pid))
                tid += 1
                pid += 1

    section_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
        'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core" '
        f'version="{meta["xml_version"]}">'
        + "".join(parts)
        + "</hs:sec>"
    ).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        # Per OCF/HWPX spec, mimetype must be first and stored uncompressed
        info = zipfile.ZipInfo("mimetype")
        info.compress_type = zipfile.ZIP_STORED
        zf.writestr(info, _build_mimetype())
        zf.writestr("version.xml", _build_version_xml(meta), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("META-INF/container.xml", _build_container_xml(), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("Contents/content.hpf", _build_content_hpf(title, meta, image_items), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("Contents/header.xml", _build_header_xml(meta), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("Contents/section0.xml", section_xml, compress_type=zipfile.ZIP_DEFLATED)
        for item in image_items:
            zf.writestr(f"BinData/{item['filename']}", item["bytes"], compress_type=zipfile.ZIP_STORED)

    return buf.getvalue()


def extract_hwpx_content(hwpx_path: str) -> Dict[str, Any]:
    """Extract paragraphs, tables, and metadata from an HWPX file."""
    paragraphs: List[str] = []
    tables: List[List[List[str]]] = []
    xml_version: Optional[str] = None

    with zipfile.ZipFile(hwpx_path, "r") as zf:
        names = zf.namelist()
        if "version.xml" in names:
            try:
                vroot = etree.fromstring(zf.read("version.xml"))
                xml_version = vroot.get("xmlVersion")
            except Exception:
                pass

        section_files = sorted(
            n for n in names if n.startswith("Contents/section") and n.endswith(".xml")
        )
        for sf in section_files:
            root = etree.fromstring(zf.read(sf))
            # Extract tables first
            for tbl in root.xpath(".//hp:tbl", namespaces=HWPX_NS):
                t_rows: List[List[str]] = []
                for tr in tbl.xpath("./hp:tr", namespaces=HWPX_NS):
                    row: List[str] = []
                    for tc in tr.xpath("./hp:tc", namespaces=HWPX_NS):
                        texts = [
                            t.text or ""
                            for t in tc.xpath(".//hp:t", namespaces=HWPX_NS)
                        ]
                        row.append(" ".join(x.strip() for x in texts if x.strip()))
                    if any(row):
                        t_rows.append(row)
                if t_rows:
                    tables.append(t_rows)

            # Extract top-level paragraphs outside tables
            for p in root.xpath("./hp:p", namespaces=HWPX_NS):
                if p.xpath(".//hp:tbl", namespaces=HWPX_NS):
                    continue
                texts = [t.text or "" for t in p.xpath(".//hp:t", namespaces=HWPX_NS)]
                joined = "".join(texts).strip()
                if joined:
                    paragraphs.append(joined)

    return {
        "xml_version": xml_version or "unknown",
        "paragraphs": paragraphs,
        "tables": tables,
    }


def convert_hwpx_version(input_path: str, output_path: str, target_xml_version: str = "1.2") -> Dict[str, Any]:
    """Convert an HWPX package between XML versions (e.g. 2020 XML 1.5 -> 2018 XML 1.2) preserving layout/media."""
    if target_xml_version not in VERSION_META:
        target_xml_version = "1.2"
    meta = VERSION_META[target_xml_version]
    source_version = "unknown"
    rewritten_xml_count = 0

    with zipfile.ZipFile(input_path, "r") as zin:
        names = zin.namelist()
        if "version.xml" in names:
            try:
                vroot = etree.fromstring(zin.read("version.xml"))
                source_version = vroot.get("xmlVersion") or "unknown"
            except Exception:
                pass

        with zipfile.ZipFile(output_path, "w") as zout:
            # Per OCF/HWPX spec, mimetype must be first and stored uncompressed
            mime_bytes = zin.read("mimetype") if "mimetype" in names else _build_mimetype()
            mime_info = zipfile.ZipInfo("mimetype")
            mime_info.compress_type = zipfile.ZIP_STORED
            zout.writestr(mime_info, mime_bytes)

            for name in names:
                if name == "mimetype":
                    continue
                data = zin.read(name)

                if name == "version.xml":
                    data = _build_version_xml(meta)
                    rewritten_xml_count += 1
                elif name == "Contents/content.hpf" or (
                    name.startswith("Contents/header") and name.endswith(".xml")
                ) or (
                    name.startswith("Contents/section") and name.endswith(".xml")
                ):
                    try:
                        root = etree.fromstring(data)
                        if "version" in root.attrib:
                            root.attrib["version"] = meta["xml_version"]
                        # Remove cached line-layout arrays (2020 -> 2018 overlap/corruption fix)
                        if name.startswith("Contents/section") and target_xml_version == "1.2":
                            for lsa in root.xpath(".//hp:linesegarray", namespaces=HWPX_NS):
                                parent = lsa.getparent()
                                if parent is not None:
                                    parent.remove(lsa)
                        data = etree.tostring(root, encoding="utf-8", xml_declaration=True, standalone=True)
                        rewritten_xml_count += 1
                    except Exception:
                        # Fallback regex replacement on raw UTF-8 XML text
                        text = data.decode("utf-8", errors="replace")
                        text = re.sub(r'version="1\.[0-9]+"', f'version="{meta["xml_version"]}"', text, count=1)
                        if name.startswith("Contents/section") and target_xml_version == "1.2":
                            text = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", text, flags=re.DOTALL)
                        data = text.encode("utf-8")

                ctype = zipfile.ZIP_STORED if name.startswith("BinData/") else zipfile.ZIP_DEFLATED
                zout.writestr(name, data, compress_type=ctype)

    return {
        "source_version": source_version,
        "target_version": meta["xml_version"],
        "label": meta["label"],
        "rewritten_xml": rewritten_xml_count,
    }


def rebuild_hwpx_clean(input_path: str, title: str = "Converted Document", xml_version: str = "1.2") -> bytes:
    """Extract paragraphs and tables from any HWPX and rebuild a pure XML 1.2/1.5 HWPX.

    Guarantees zero incompatible Hangul 2020/2022/2024 XML tags remain when opening in Hangul 2018.
    """
    extracted = extract_hwpx_content(input_path)
    pages = [
        {
            "number": 1,
            "paragraphs": extracted.get("paragraphs", []),
            "tables": extracted.get("tables", []),
        }
    ]
    return build_hwpx_bytes(pages, title=title, xml_version=xml_version)
