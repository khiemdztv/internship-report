"""Xuất báo cáo thực tập (Markdown → Word .docx) đúng mẫu trình bày của Trường ĐH Ngân hàng TP.HCM.

Cách dùng:
    python -W ignore project/tools/build_bao_cao.py                 # bao_cao/ → Bao_cao_thuc_tap_DoGiaKhiem.docx
    python -W ignore project/tools/build_bao_cao.py --pdf           # + cập nhật mục lục qua Word, xuất PDF, đếm trang
    python -W ignore project/tools/build_bao_cao.py --src <thư mục> --out <file.docx> [--pdf] [--png 1,3,5-8]

Cú pháp Markdown được hỗ trợ: xem bao_cao/QUY_UOC.md mục 3. Bổ sung:
    - Chỉ số trên / dưới (trong dòng `Công thức:` và cả văn bản thường): `x^{…}` → x mũ …, `t_{d}` → t chỉ số d.
      Nội dung trong {} không lồng ngoặc nhọn, được phép có *nghiêng*. Ví dụ:
          Công thức: s(x, n) = 2^{−E(h(x)) / c(n)},  c(n) = 2H(n − 1) − 2(n − 1)/n (3.2)
          Công thức: ΔT = (N × t_{d} − A × t_{c}) / 60 (3.6)
      Dấu ^ hoặc _ không kèm {} giữ nguyên là ký tự thường.
    - Bảng: cỡ chữ và độ rộng cột tự tính (đo font thật); bảng ≥ 7 cột hoặc ở phụ lục dùng 11pt (10pt nếu chật);
      ô số liệu không bị ngắt dòng; bảng dài được ngắt trang giữa các dòng, lặp hàng tiêu đề cột.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_LINE_SPACING, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]  # D:\Documents\Internship
TOOLS = Path(__file__).resolve().parent
LOGO = TOOLS / "assets" / "logo_hub.png"
TEMPLATE_DOCX = ROOT / "Báo cáo thực tập" / "Báo cáo thực tập" / "Mẫu báo cáo" / "Huong dan trinh bay bao cao thuc tap.docx"

FONT = "Times New Roman"
TEXT_W = 15.5  # cm = 21 - 3 - 2.5
BOOK_START, BOOK_END = "BC_ChinhBatDau", "BC_ChinhKetThuc"

META_DEFAULT = {
    "co_quan_chu_quan": "NGÂN HÀNG NHÀ NƯỚC VIỆT NAM",
    "bo": "BỘ GIÁO DỤC VÀ ĐÀO TẠO",
    "truong": "TRƯỜNG ĐẠI HỌC NGÂN HÀNG TP. HỒ CHÍ MINH",
    "don_vi": "CÔNG TY INTER-K",
    "ten_de_tai": "Ứng dụng quy tắc nghiệp vụ và học máy phát hiện bất thường trong dữ liệu đơn hàng trên hệ thống "
                  "DMS OneTech – nghiên cứu tại Công ty Inter-K",
    "svth": "Đỗ Gia Khiêm",
    "lop": "…",
    "mssv": "…",
    "gvhd": "TS. Nguyễn Khắc Cường",
    "nam": "2026",
    "noi": "TP. HỒ CHÍ MINH",
}

# --------------------------------------------------------------------------------------------- tiện ích in
WARN: list[str] = []


def warn(msg: str) -> None:
    WARN.append(msg)
    print(f"  [CẢNH BÁO] {msg}")


# ===================================================================================== 1. PHÂN TÍCH MARKDOWN
CAP_RE = re.compile(r"^(Bảng|Hình|Sơ đồ|Biểu đồ|Đồ thị)\s+((?:PL\s*\.?\s*)?\d+(?:\.\d+)*)\s*[.:]\s+(\S.*)$")
SRC_RE = re.compile(r"^(Nguồn|Ghi chú)\s*:", re.I)
EQ_RE = re.compile(r"^Công thức\s*:\s*(.+?)\s*(?:\(\s*((?:\d+|PL)(?:\.\d+)+)\s*\))?\s*$")
IMG_RE = re.compile(r"^\s*!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)\s*$")
LIST_RE = re.compile(r"^(\s*)([-*+•]|\d+[.)])\s+(.*)$")
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
MARKER_RE = re.compile(r"\[(CẦN XÁC NHẬN|ĐIỀN SAU)(?:\s*:[^\]]*)?\]")
SCRIPT_RE = re.compile(r"([\^_])\{([^{}]+)\}")  # x^{mũ} → chỉ số trên, t_{d} → chỉ số dưới


@dataclass
class Block:
    kind: str  # h p list table img cap src eq code quote
    text: str = ""
    level: int = 0
    items: list = field(default_factory=list)  # list: [(ordered, level, text, num)] ; table: rows
    aligns: list = field(default_factory=list)
    extra: str = ""  # cap: loại (Bảng/Hình…) ; eq: số ; img: đường dẫn
    num: str = ""
    line: int = 0


def strip_wrap(s: str) -> str:
    """Bỏ ** hoặc * bao toàn dòng (ví dụ **Bảng 2.1. ...**)."""
    s = s.strip()
    for w in ("***", "**", "*", "_"):
        if len(s) > 2 * len(w) and s.startswith(w) and s.endswith(w):
            inner = s[len(w):-len(w)]
            if w not in inner:
                return inner.strip()
    return s


def split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, buf, i = [], "", 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            buf += "|"
            i += 2
            continue
        if s[i] == "|":
            cells.append(buf.strip())
            buf = ""
        else:
            buf += s[i]
        i += 1
    cells.append(buf.strip())
    return cells


def parse_md(text: str) -> list[Block]:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    lines = text.splitlines()
    blocks: list[Block] = []
    i, n = 0, len(lines)
    cur_list: Block | None = None

    def next_nonblank(j):
        while j < n and not lines[j].strip():
            j += 1
        return lines[j] if j < n else ""

    while i < n:
        raw = lines[i].rstrip()
        s = raw.strip()
        ln = i + 1
        if not s:
            cur_list = None
            i += 1
            continue
        if s.startswith("```"):
            cur_list = None
            j = i + 1
            code = []
            while j < n and not lines[j].strip().startswith("```"):
                code.append(lines[j].rstrip())
                j += 1
            blocks.append(Block("code", "\n".join(code), line=ln))
            i = j + 1
            continue
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", s):
            i += 1
            continue
        m = HEAD_RE.match(s)
        if m:
            cur_list = None
            blocks.append(Block("h", m.group(2).strip(), level=min(len(m.group(1)), 4), line=ln))
            i += 1
            continue
        if s.startswith("|"):
            cur_list = None
            rows, aligns = [], []
            while i < n and lines[i].strip().startswith("|"):
                cells = split_row(lines[i])
                if all(re.match(r"^:?-{2,}:?$", c.replace(" ", "")) for c in cells if c) and any(cells):
                    aligns = ["c" if c.strip().startswith(":") and c.strip().endswith(":") else
                              "r" if c.strip().endswith(":") else "l" if c.strip().startswith(":") else ""
                              for c in cells]
                else:
                    rows.append(cells)
                i += 1
            blocks.append(Block("table", items=rows, aligns=aligns, line=ln))
            continue
        m = IMG_RE.match(s)
        if m:
            cur_list = None
            blocks.append(Block("img", m.group(1), extra=m.group(2), line=ln))
            i += 1
            continue
        t = strip_wrap(s)
        m = CAP_RE.match(t)
        if m:
            nxt = next_nonblank(i + 1).strip()
            follows = nxt.startswith("|") or bool(IMG_RE.match(nxt))
            if follows or len(t) < 200:
                cur_list = None
                num = re.sub(r"\s+", "", m.group(2))
                blocks.append(Block("cap", t, extra=m.group(1), num=num, line=ln))
                i += 1
                continue
        if SRC_RE.match(t):
            cur_list = None
            blocks.append(Block("src", t, line=ln))
            i += 1
            continue
        m = EQ_RE.match(t)
        if m and t.lower().startswith("công thức"):
            cur_list = None
            blocks.append(Block("eq", m.group(1).strip(), num=m.group(2) or "", line=ln))
            i += 1
            continue
        m = LIST_RE.match(raw)
        if m and not (m.group(2) in "*+" and m.group(3).startswith("*")):
            indent = len(m.group(1).replace("\t", "    "))
            ordered = m.group(2)[0].isdigit()
            num = int(re.match(r"\d+", m.group(2)).group(0)) if ordered else 0
            if cur_list is None:
                cur_list = Block("list", line=ln)
                blocks.append(cur_list)
            cur_list.items.append((ordered, min(indent // 2, 2), m.group(3).strip(), num))
            i += 1
            continue
        if s.startswith(">"):
            cur_list = None
            blocks.append(Block("quote", s.lstrip("> ").strip(), line=ln))
            i += 1
            continue
        # dòng tiếp nối của mục danh sách (thụt lề, không có dấu đầu dòng)
        if cur_list is not None and raw.startswith(("  ", "\t")):
            o, lv, tx, nm = cur_list.items[-1]
            cur_list.items[-1] = (o, lv, tx + " " + s, nm)
            i += 1
            continue
        cur_list = None
        blocks.append(Block("p", s, line=ln))
        i += 1
    return blocks


# ========================================================================================= 2. TIỆN ÍCH DOCX
def set_rfonts(rpr, name=FONT):
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), name)


def run_font(run, size=None, bold=None, italic=None):
    run.font.name = FONT
    set_rfonts(run._r.get_or_add_rPr())
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def add_field(paragraph, instr: str, placeholder: str = "", size=None, bold=None):
    def r(child):
        run = paragraph.add_run()
        run_font(run, size, bold)
        run._r.append(child)
        return run

    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "begin")
    fc.set(qn("w:dirty"), "true")
    r(fc)
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r(it)
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "separate")
    r(fc)
    if placeholder:
        run = paragraph.add_run(placeholder)
        run_font(run, size, bold)
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "end")
    r(fc)


def add_bookmark(paragraph, name: str, bid: int):
    st = OxmlElement("w:bookmarkStart")
    st.set(qn("w:id"), str(bid))
    st.set(qn("w:name"), name)
    en = OxmlElement("w:bookmarkEnd")
    en.set(qn("w:id"), str(bid))
    p = paragraph._p
    idx = 1 if p.pPr is not None else 0
    p.insert(idx, st)
    p.append(en)


def sect_insert(sectPr, el, before=("w:pgNumType", "w:cols", "w:formProt", "w:vAlign", "w:noEndnote", "w:titlePg",
                                     "w:textDirection", "w:bidi", "w:rtlGutter", "w:docGrid", "w:printerSettings")):
    for tag in before:
        ref = sectPr.find(qn(tag))
        if ref is not None:
            ref.addprevious(el)
            return
    sectPr.append(el)


def set_page_numbering(section, fmt: str | None, start: int | None = 1):
    sp = section._sectPr
    old = sp.find(qn("w:pgNumType"))
    if old is not None:
        sp.remove(old)
    if fmt is None:
        return
    el = OxmlElement("w:pgNumType")
    el.set(qn("w:fmt"), fmt)
    if start is not None:
        el.set(qn("w:start"), str(start))
    sect_insert(sp, el, before=("w:cols", "w:formProt", "w:vAlign", "w:noEndnote", "w:titlePg", "w:docGrid"))


def set_page_border(section, on: bool):
    sp = section._sectPr
    old = sp.find(qn("w:pgBorders"))
    if old is not None:
        sp.remove(old)
    if not on:
        return
    el = parse_xml(
        f'<w:pgBorders {nsdecls("w")} w:display="firstPage" w:offsetFrom="page">'
        + "".join(f'<w:{s} w:val="twistedLines1" w:sz="18" w:space="24" w:color="auto"/>'
                  for s in ("top", "left", "bottom", "right"))
        + "</w:pgBorders>")
    sect_insert(sp, el, before=("w:lnNumType", "w:pgNumType", "w:cols", "w:formProt", "w:vAlign", "w:titlePg",
                                "w:docGrid"))


def setup_page(section):
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    section.left_margin, section.right_margin = Cm(3.0), Cm(2.5)
    section.top_margin, section.bottom_margin = Cm(2.5), Cm(2.5)
    section.header_distance, section.footer_distance = Cm(1.5), Cm(1.5)


def footer_page_number(section):
    ft = section.footer
    ft.is_linked_to_previous = False
    p = ft.paragraphs[0]
    p.text = ""
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    add_field(p, "PAGE", "1", size=13, bold=True)
    hd = section.header
    hd.is_linked_to_previous = False


def footer_empty(section):
    section.footer.is_linked_to_previous = False
    section.header.is_linked_to_previous = False
    for p in section.footer.paragraphs:
        p.text = ""


def shade(cell, fill="D9D9D9"):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), fill)
    tcPr.append(sh)


# ------------------------------------------------------------------------------- đo chữ (bố cục bảng, bìa)
_FONTS: dict = {}


def text_cm(s: str, pt: float, bold=False) -> float:
    """Bề rộng (cm) của chuỗi s in bằng Times New Roman cỡ pt (đo bằng font thật; dự phòng: ước lượng)."""
    if bold not in _FONTS:
        try:
            from PIL import ImageFont
            _FONTS[bold] = ImageFont.truetype("timesbd.ttf" if bold else "times.ttf", 100)
        except Exception:  # noqa: BLE001
            _FONTS[bold] = None
    f = _FONTS[bold]
    if f is None:
        return len(s) * pt * (0.55 if bold else 0.5) / 72 * 2.54
    return f.getlength(s) * pt / 100 / 72 * 2.54


TITLE_BREAK_BEFORE = {"VÀ", "TRONG", "TRÊN", "TẠI", "CỦA", "CHO", "VỚI", "THEO", "ĐỂ", "TỪ", "BẰNG", "PHÁT"}


def balance_lines(text: str, pt: float, width_cm: float, bold=True, with_cost=False):
    """Ngắt dòng tên đề tài cho cân, ưu tiên ngắt sau '–' và trước giới từ (VÀ, TRONG, TRÊN, TẠI…) để không
    tách một từ ghép (ví dụ 'NGHIÊN / CỨU'). Quy hoạch động trên các điểm ngắt giữa các chữ."""
    words = text.split()
    n = len(words)
    INF = float("inf")
    best = [INF] * (n + 1)
    prev = [0] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            ln = " ".join(words[i:j])
            wcm = text_cm(ln, pt, bold)
            if wcm > width_cm:
                break
            slack = (width_cm - wcm) / width_cm
            cost = 100 * slack ** 2 + 60
            if j < n:
                if words[j - 1] in ("–", "-", ":") or words[j - 1].endswith((",", ";")):
                    cost -= 40
                elif words[j].upper() in TITLE_BREAK_BEFORE:
                    cost -= 25
                else:
                    cost += 30  # ngắt giữa hai âm tiết bất kỳ: có thể tách đôi một từ ghép
            else:
                cost = 100 * max(slack - 0.35, 0) ** 2 + 60  # dòng cuối được phép ngắn hơn
            if best[i] + cost < best[j]:
                best[j], prev[j] = best[i] + cost, i
    if best[n] == INF:
        return ([text], INF) if with_cost else [text]
    out, j = [], n
    while j > 0:
        out.append(" ".join(words[prev[j]:j]))
        j = prev[j]
    return (out[::-1], best[n]) if with_cost else out[::-1]


NUMCELL_RE = re.compile(r"^[\d\s.,/%−\-–+()≈×:<>≤≥]+$")


def is_numeric_cell(txt: str) -> bool:
    s = re.sub(r"[*`]", "", txt).strip()
    return bool(s) and len(s) <= 18 and bool(NUMCELL_RE.match(s)) and any(ch.isdigit() for ch in s)


def _cell_lines(txt: str) -> list[str]:
    s = re.sub(r"[*`]", "", txt).replace("\\|", "|")
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", s)
    return [x.strip() for x in re.split(r"<br\s*/?>", s)]


def table_layout(rows, plain=False, dense=False):
    """→ {'widths': [cm], 'size': pt, 'pad': cm lề trái/phải ô, 'height': cm ước tính}.

    - Bề rộng tối thiểu của cột = từ dài nhất (thân bảng: chữ thường; hàng tiêu đề: chữ đậm) hoặc cả ô số liệu
      (không ngắt) → tiêu đề cột chỉ xuống dòng ở khoảng trắng, không vỡ giữa từ.
    - Bảng thường: 12pt (11/10pt nếu không đủ chỗ). Bảng nhiều cột (≥ 7) / phụ lục: 11pt, hoặc 10pt nếu
      10pt làm bảng thấp hơn rõ rệt (> 12%) – tránh ô xuống dòng hàng loạt.
    - Phần dư chia dần (tham lam) cho cột / nhóm cột giảm được nhiều chiều cao bảng nhất (mô phỏng ngắt dòng).
    """
    if not dense:
        for size, pad in ((12, 0.19), (11, 0.12), (10, 0.08)):
            lay = _layout_at(rows, plain, size, pad)
            if lay["fits"]:
                return lay
        return lay
    a = _layout_at(rows, plain, 11, 0.12)
    b = _layout_at(rows, plain, 10, 0.08)
    if not a["fits"] or b["height"] < 0.88 * a["height"]:
        return b
    return a


def _layout_at(rows, plain, size, pad):
    ncol = len(rows[0])
    cells = [[_cell_lines(c) for c in r] for r in rows]
    hdr = 0 if plain else 1
    minw, natw = [], []
    for j in range(ncol):
        mn = nat = 0.0
        for i, r in enumerate(cells):
            bold = i < hdr
            for ln in r[j]:
                if not ln:
                    continue
                if not bold and is_numeric_cell(ln):
                    toks = [ln]
                else:
                    toks = ln.split()
                mn = max(mn, max(text_cm(t, size, bold) for t in toks))
                nat = max(nat, text_cm(ln, size, bold))
        extra = 2 * pad + 0.08  # lề ô + dung sai
        minw.append(max(mn + extra, 0.8))
        natw.append(max(nat + extra, 0.8))
    fits = sum(minw) <= TEXT_W
    # mô phỏng ngắt dòng (tham lam theo từ) để đếm số dòng mỗi ô
    toks = []  # toks[i][j] = [[độ rộng từng từ] cho mỗi dòng <br>]
    for i, r in enumerate(cells):
        bold = i < hdr
        row = []
        for c in r:
            row.append([[text_cm(ln, size, bold)] if (not bold and is_numeric_cell(ln)) else
                        [text_cm(t, size, bold) for t in ln.split()] for ln in c])
        toks.append(row)
    sp = {False: text_cm(" ", size), True: text_cm(" ", size, True)}

    def n_lines(i, j, width):
        usable = width - 2 * pad - 0.08
        tot = 0
        for ws in toks[i][j]:
            k, cur = 1, -1.0
            for x in ws:
                add = x if cur < 0 else sp[i < hdr] + x
                if cur >= 0 and cur + add > usable:
                    k, cur = k + 1, x
                else:
                    cur = x if cur < 0 else cur + add
            tot += k
        return tot

    nrow = len(cells)
    line_cm = size * 1.17 / 72 * 2.54

    def cost(lines):  # chiều cao bảng + phạt nhẹ tổng số dòng (để ô tiêu đề cũng được nới)
        return sum(max(r) for r in lines) + 0.15 * sum(map(sum, lines))

    w = list(minw)
    avail = TEXT_W - sum(w)
    if avail < 0:
        if size == 10:
            warn(f"bảng {ncol} cột quá rộng ({sum(minw):.1f} cm) – thu nhỏ đều")
        w = [x * TEXT_W / sum(w) for x in w]
        avail = 0
    lines = [[n_lines(i, j, w[j]) for j in range(ncol)] for i in range(nrow)]
    cur = cost(lines)
    step = 0.15

    def try_move(cols, inc):
        """Nới đồng thời các cột cols thêm inc mỗi cột → (lợi ích / cm, bảng số dòng mới)."""
        trial = [r[:] for r in lines]
        for j in cols:
            for i in range(nrow):
                trial[i][j] = n_lines(i, j, w[j] + inc)
        return (cur - cost(trial)) / (inc * len(cols)), trial

    while avail > 1e-6:
        # ứng viên: từng cột; hoặc nhóm các cột "nút cổ chai" của một hàng (ô nhiều dòng nhất, ví dụ hàng tiêu đề)
        groups = [[j] for j in range(ncol) if w[j] < natw[j]]
        for r in lines:
            mx = max(r)
            g = [j for j in range(ncol) if r[j] == mx and w[j] < natw[j]]
            if mx > 1 and len(g) > 1 and g not in groups:
                groups.append(g)
        best = None
        for inc in (step, 2 * step, 4 * step, 8 * step, 16 * step):
            for g in groups:
                d = min(inc, avail / len(g))
                if d <= 1e-6:
                    continue
                gain, trial = try_move(g, d)
                if gain > 1e-9 and (best is None or gain > best[0]):
                    best = (gain, g, d, trial)
            if best is not None or inc >= avail:
                break
        if best is None:
            break
        _, g, d, lines = best
        for j in g:
            w[j] += d
        avail -= d * len(g)
        cur = cost(lines)
    if avail > 0:  # không còn ô nào cần nới: trải phần dư theo tỷ lệ để bảng đủ bề rộng trang
        s = sum(w)
        w = [x + avail * x / s for x in w]
        lines = [[n_lines(i, j, w[j]) for j in range(ncol)] for i in range(nrow)]
    # ước tính chiều cao (cm) để quyết định có giữ trọn bảng trên một trang
    height = sum(max(r) * line_cm + 0.14 for r in lines)
    return {"widths": w, "size": size, "pad": pad, "height": height, "fits": fits}


# ============================================================================================= 3. STYLE
def make_style(doc, name, base="Normal", size=13, bold=False, italic=False, align=None, before=0, after=6,
               line=1.5, first=None, left=None, hanging=None, keep_next=False, page_break=False, char=False,
               tabs=()):
    styles = doc.styles
    try:
        st = styles[name]
    except KeyError:
        st = styles.add_style(name, WD_STYLE_TYPE.CHARACTER if char else WD_STYLE_TYPE.PARAGRAPH)
        if name.startswith("toc "):  # style dựng sẵn của Word: phải đúng styleId, không customStyle
            st.element.set(qn("w:styleId"), "TOC" + name[4:])
            if st.element.get(qn("w:customStyle")) is not None:
                del st.element.attrib[qn("w:customStyle")]
            for tag, val in (("w:uiPriority", "39"), ("w:unhideWhenUsed", None)):
                e = OxmlElement(tag)
                if val:
                    e.set(qn("w:val"), val)
                st.element.append(e)
    if base and not char:
        st.base_style = styles[base]
    f = st.font
    f.name, f.size, f.bold, f.italic = FONT, Pt(size), bold, italic
    f.color.rgb = RGBColor(0, 0, 0)
    set_rfonts(st.element.get_or_add_rPr())
    if char:
        return st
    pf = st.paragraph_format
    if align is not None:
        pf.alignment = align
    pf.space_before, pf.space_after = Pt(before), Pt(after)
    if line == 1.0:
        pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    else:
        pf.line_spacing = line
    if hanging is not None:
        pf.left_indent = Cm(left or hanging)
        pf.first_line_indent = Cm(-hanging)
    else:
        pf.left_indent = Cm(left or 0)
        pf.first_line_indent = Cm(first or 0)
    pf.keep_with_next = keep_next
    pf.page_break_before = page_break
    pf.widow_control = True
    for pos, al, lead in tabs:
        pf.tab_stops.add_tab_stop(Cm(pos), al, lead)
    return st


def setup_styles(doc):
    # docDefaults + Normal
    rpr_def = doc.styles.element.find(qn("w:docDefaults")).find(qn("w:rPrDefault")).find(qn("w:rPr"))
    set_rfonts(rpr_def)
    lang = rpr_def.find(qn("w:lang"))
    if lang is None:
        lang = OxmlElement("w:lang")
        rpr_def.append(lang)
    lang.set(qn("w:val"), "vi-VN")
    lang.set(qn("w:eastAsia"), "en-US")
    J, C, L = WD_ALIGN_PARAGRAPH.JUSTIFY, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT
    make_style(doc, "Normal", base=None, align=J, after=6)
    doc.styles["Normal"].element.get_or_add_rPr()  # đảm bảo rPr
    make_style(doc, "Van ban", align=J, first=1.0, after=6)
    make_style(doc, "Heading 1", align=C, bold=True, before=0, after=18, keep_next=True, page_break=True)
    make_style(doc, "Heading 2", align=L, bold=True, before=12, after=6, keep_next=True)
    make_style(doc, "Heading 3", align=L, bold=True, before=6, after=6, keep_next=True)
    make_style(doc, "Heading 4", align=L, bold=True, italic=True, before=6, after=6, keep_next=True)
    for k in range(1, 5):
        doc.styles[f"Heading {k}"].paragraph_format.keep_together = True
    # Tiêu đề không vào mục lục (Lời cảm ơn, Mục lục)
    make_style(doc, "Tieu de phu", align=C, bold=True, after=18, keep_next=True, page_break=True)
    make_style(doc, "Nhom TLTK", align=L, bold=True, before=6, after=6, keep_next=True)
    make_style(doc, "Ten bang", align=C, bold=True, before=6, after=6, keep_next=True, line=1.15)
    make_style(doc, "Ten hinh", align=C, bold=True, before=6, after=6, keep_next=True, line=1.15)
    make_style(doc, "Ten so do", align=C, bold=True, before=6, after=6, keep_next=True, line=1.15)
    make_style(doc, "Ten bang PL", align=C, bold=True, before=6, after=6, keep_next=True, line=1.15)
    make_style(doc, "Ten hinh PL", align=C, bold=True, before=6, after=6, keep_next=True, line=1.15)
    make_style(doc, "Nguon", align=L, italic=True, size=12, before=3, after=12, line=1.15)
    make_style(doc, "Hinh anh", align=C, before=3, after=3, line=1.0)
    make_style(doc, "Cong thuc", align=L, before=6, after=6,
               tabs=((TEXT_W / 2, WD_TAB_ALIGNMENT.CENTER, WD_TAB_LEADER.SPACES),
                     (TEXT_W, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.SPACES)))
    make_style(doc, "Danh sach", align=J, after=3)
    make_style(doc, "Trich dan", align=J, italic=True, left=1.0, after=6)
    make_style(doc, "Ma nguon", align=L, size=11, line=1.0, after=0, left=0.5)
    make_style(doc, "Noi dung bang", align=L, size=12, line=1.0, before=2, after=2)
    make_style(doc, "Tai lieu tham khao", align=L, hanging=1.0, after=6)  # canh trái: tránh giãn chữ ở dòng có URL
    make_style(doc, "Dong ke", align=L, line=1.0, before=0, after=0,
               tabs=((TEXT_W, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS),))
    make_style(doc, "Bia", align=C, bold=True, line=1.0, after=0)
    dots = ((TEXT_W, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS),)
    make_style(doc, "toc 1", align=L, bold=True, before=6, after=0, line=1.3, hanging=0.0, tabs=dots)
    make_style(doc, "toc 2", align=L, before=0, after=0, line=1.3, left=1.4, hanging=0.9, tabs=dots)
    make_style(doc, "toc 3", align=L, before=0, after=0, line=1.3, left=2.6, hanging=1.2, tabs=dots)
    make_style(doc, "toc 9", align=L, before=0, after=3, line=1.3, left=1.0, hanging=1.0, tabs=dots)
    for name in ("toc 1", "toc 2", "toc 3", "toc 9"):
        doc.styles[name].paragraph_format.right_indent = Cm(0.8)
    make_style(doc, "Footer", align=C, size=13, bold=True, line=1.0, after=0)
    make_style(doc, "Header", align=C, line=1.0, after=0)


def setup_theme_fonts(doc):
    """Font chủ đề (Calibri/Cambria của template python-docx) → Times New Roman, để mọi phần Word tự sinh
    (mục lục, dấu đoạn, tab dẫn) cũng dùng TNR."""
    for rel in doc.part.rels.values():
        if rel.reltype.endswith("/theme"):
            part = rel.target_part
            xml = part.blob.decode("utf-8")
            xml = re.sub(r'(<a:latin typeface=")[^"]*(")', rf"\g<1>{FONT}\g<2>", xml)
            xml = re.sub(r'(<a:font script="(?:Arab|Hebr|Thai|Viet)" typeface=")[^"]*(")', rf"\g<1>{FONT}\g<2>", xml)
            part._blob = xml.encode("utf-8")


def setup_settings(doc, update_on_open: bool):
    st = doc.settings.element
    compat = st.find(qn("w:compat"))
    if compat is not None:
        for cs in compat.findall(qn("w:compatSetting")):
            if cs.get(qn("w:name")) == "compatibilityMode":
                cs.set(qn("w:val"), "15")
    if update_on_open:
        el = OxmlElement("w:updateFields")
        el.set(qn("w:val"), "true")
        ref = None
        for tag in ("w:hdrShapeDefaults", "w:footnotePr", "w:endnotePr", "w:compat", "w:docVars", "w:rsids"):
            ref = st.find(qn(tag))
            if ref is not None:
                break
        if ref is not None:
            ref.addprevious(el)
        else:
            st.append(el)


# ========================================================================================= 4. DỰNG TÀI LIỆU
TOK_RE = re.compile(r"(`[^`]+`|\\[*_`\[\]\\|]|<br\s*/?>|!?\[[^\]]*\]\([^)]*\)|\[(?:CẦN XÁC NHẬN|ĐIỀN SAU)(?=\s*[:\]])"
                    r"|\]|\*\*\*|\*\*|\*)")


def inline_segments(text: str):
    """→ [(text, bold, italic, highlight)]; '\n' = ngắt dòng."""
    segs, buf = [], []
    b = it = h = False
    pos = 0

    def flush():
        if buf:
            segs.append(("".join(buf), b, it, h))
            buf.clear()

    for m in TOK_RE.finditer(text):
        buf.append(text[pos:m.start()])
        tok, pos = m.group(0), m.end()
        if tok.startswith("`"):
            buf.append(tok[1:-1])
        elif tok.startswith("\\"):
            buf.append(tok[1])
        elif tok.startswith("<br"):
            flush()
            segs.append(("\n", b, it, h))
        elif tok.startswith(("[", "![")) and "](" in tok:
            buf.append(re.match(r"!?\[([^\]]*)\]", tok).group(1))
        elif tok.startswith("["):
            flush()
            h = True
            buf.append(tok)
        elif tok == "]":
            buf.append("]")
            if h:
                flush()
                h = False
        else:  # *, **, ***
            prev = text[m.start() - 1] if m.start() > 0 else " "
            nxt = text[m.end()] if m.end() < len(text) else " "
            if prev.isspace() and nxt.isspace():
                buf.append(tok)
                continue
            flush()
            if tok == "***":
                b, it = not b, not it
            elif tok == "**":
                b = not b
            else:
                it = not it
    buf.append(text[pos:])
    flush()
    return segs


class Builder:
    def __init__(self, src: Path, meta: dict, update_on_open: bool):
        self.src = src
        self.meta = meta
        self.doc = Document()
        self.doc.core_properties.title = "Báo cáo thực tập tốt nghiệp"
        self.doc.core_properties.author = meta.get("svth", "")
        setup_page(self.doc.sections[0])
        setup_styles(self.doc)
        setup_settings(self.doc, update_on_open)
        setup_theme_fonts(self.doc)
        self._setup_numbering()
        self.fresh_page = True
        self.part = "front"
        self.bookmark_id = 100
        self.last_par = None
        self.stats = {"bang": 0, "bang_pl": 0, "hinh": 0, "so_do": 0, "hinh_pl": 0, "cong_thuc": 0,
                      "tltk": 0, "marker": 0}
        self.markers_by_file: dict[str, int] = {}
        self.cur_file = ""

    # ------------------------------------------------------------------ danh sách (numbering.xml)
    def _setup_numbering(self):
        numbering = self.doc.part.numbering_part.element
        self.numbering = numbering

        def abstract(aid, ordered):
            lv = ""
            for k in range(3):
                left = int((1.5 + 0.6 * k) * 567)
                hang = int(0.5 * 567) if not ordered else int(0.6 * 567)
                if ordered:
                    fmt, txt = (("decimal", "%1."), ("lowerLetter", "%2)"), ("lowerRoman", "%3."))[k]
                else:
                    fmt, txt = "bullet", ("–", "+", "•")[k]
                lv += (f'<w:lvl w:ilvl="{k}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/>'
                       f'<w:lvlText w:val="{txt}"/><w:lvlJc w:val="left"/><w:pPr>'
                       f'<w:tabs><w:tab w:val="num" w:pos="{left}"/></w:tabs>'
                       f'<w:ind w:left="{left}" w:hanging="{hang}"/></w:pPr>'
                       f'<w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}" w:hint="default"/>'
                       f'<w:b w:val="0"/><w:i w:val="0"/></w:rPr></w:lvl>')
            return parse_xml(f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{aid}">'
                             f'<w:multiLevelType w:val="hybridMultilevel"/>{lv}</w:abstractNum>')

        first_num = numbering.find(qn("w:num"))
        for aid, ordered in ((900, False), (901, True)):
            el = abstract(aid, ordered)
            if first_num is not None:
                first_num.addprevious(el)
            else:
                numbering.append(el)
        ids = [int(x.get(qn("w:numId"))) for x in numbering.findall(qn("w:num"))]
        self.next_num = max(ids + [0]) + 1
        self.bullet_num = self._new_num(900)

    def _new_num(self, aid, start=None):
        nid = self.next_num
        self.next_num += 1
        ov = (f'<w:lvlOverride w:ilvl="0"><w:startOverride w:val="{start}"/></w:lvlOverride>'
              if start is not None else "")
        self.numbering.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="{nid}">'
                                        f'<w:abstractNumId w:val="{aid}"/>{ov}</w:num>'))
        return nid

    # ------------------------------------------------------------------ đoạn văn cơ bản
    def para(self, text="", style="Van ban", align=None, size=None, bold=None, italic=None):
        p = self.doc.add_paragraph(style=style)
        if text:
            self.inline(p, text, size=size, bold=bold, italic=italic)
        if align is not None:
            p.alignment = align
        self.last_par = p
        self.fresh_page = False
        return p

    def inline(self, p, text, size=None, bold=None, italic=None):
        """Chữ trong đoạn; hỗ trợ chỉ số trên x^{...} và chỉ số dưới x_{...} (không lồng ngoặc nhọn)."""
        pos = 0
        for m in SCRIPT_RE.finditer(text):
            self._inline(p, text[pos:m.start()], size, bold, italic)
            self._inline(p, m.group(2), size, bold, italic, script="sup" if m.group(1) == "^" else "sub")
            pos = m.end()
        self._inline(p, text[pos:], size, bold, italic)

    def _inline(self, p, text, size=None, bold=None, italic=None, script=None):
        if not text:
            return
        for t, b, it, h in inline_segments(text):
            if t == "\n":
                p.add_run().add_break()
                continue
            r = p.add_run(t)
            if script == "sup":
                r.font.superscript = True
            elif script == "sub":
                r.font.subscript = True
            if b or bold:
                r.bold = True
            if it or italic:
                r.italic = True
            if size:
                r.font.size = Pt(size)
            if h:
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW

    def new_section(self, fmt: str | None, start: int | None = 1, footer=True):
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        setup_page(sec)
        set_page_border(sec, False)
        set_page_numbering(sec, fmt, start)
        if footer:
            footer_page_number(sec)
        else:
            footer_empty(sec)
        self.fresh_page = True
        return sec

    def heading(self, text, level=1, style=None):
        st = style or f"Heading {level}"
        p = self.doc.add_paragraph(style=st)
        if level == 1 and st in ("Heading 1", "Tieu de phu"):
            m = re.match(r"^(CHƯƠNG\s+\d+)\s*[.:\-–]?\s*(.*)$", text, re.I)
            if m and m.group(2):
                r = p.add_run(m.group(1).upper())
                p.add_run().add_break()
                self.inline(p, m.group(2).upper())
            else:
                self.inline(p, text.upper())
            if self.fresh_page:
                p.paragraph_format.page_break_before = False
        else:
            self.inline(p, text)
        self.fresh_page = False
        self.last_par = p
        return p

    # ------------------------------------------------------------------ bìa
    def cover(self, inner: bool):
        m = self.meta
        p = self.para(style="Bia")
        p.paragraph_format.tab_stops.add_tab_stop(Cm(3.6), WD_TAB_ALIGNMENT.CENTER)
        p.paragraph_format.tab_stops.add_tab_stop(Cm(11.9), WD_TAB_ALIGNMENT.CENTER)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(f"\t{m['co_quan_chu_quan']}\t{m['bo']}")
        r.font.size = Pt(12)
        if inner:
            p.paragraph_format.page_break_before = True
        p = self.para(style="Bia")
        p.paragraph_format.space_before = Pt(3)
        p.add_run(m["truong"]).font.size = Pt(14)
        # logo
        p = self.para(style="Bia")
        p.paragraph_format.space_before = Pt(36)
        p.paragraph_format.space_after = Pt(36)
        logo = LOGO if LOGO.exists() else None
        if logo is None and TEMPLATE_DOCX.exists():  # lấy logo trường từ file mẫu
            import zipfile
            try:
                LOGO.parent.mkdir(parents=True, exist_ok=True)
                LOGO.write_bytes(zipfile.ZipFile(TEMPLATE_DOCX).read("word/media/image1.png"))
                logo = LOGO
            except Exception:  # noqa: BLE001
                logo = None
        if logo:
            p.add_run().add_picture(str(logo), height=Cm(3.5))
        else:
            warn(f"Không thấy logo {LOGO} – bìa không có logo")
        for txt in ("BÁO CÁO THỰC TẬP TỐT NGHIỆP", f"TẠI {m['don_vi'].upper()}"):
            p = self.para(style="Bia")
            p.paragraph_format.line_spacing = 1.3
            p.add_run(txt).font.size = Pt(20)
        if m.get("chi_nhanh"):
            p = self.para(style="Bia")
            p.add_run(m["chi_nhanh"].upper()).font.size = Pt(20)
        p = self.para(style="Bia")
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(36)
        p.paragraph_format.space_after = Pt(6)
        p.add_run("Tên đề tài:").font.size = Pt(16)
        p = self.para(style="Bia")
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.left_indent = Cm(0.3)
        p.paragraph_format.right_indent = Cm(0.3)
        # tên đề tài: ngắt dòng chủ động (không tách đôi từ ghép như 'NGHIÊN / CỨU'); chọn cỡ 16 / 15,5 / 15
        title = m["ten_de_tai"].upper()
        cands = [(balance_lines(title, pt, TEXT_W - 0.7, with_cost=True), pt) for pt in (16, 15.5, 15)]
        (lines, _), pt = min(cands, key=lambda c: c[0][1] + (16 - c[1]) * 20)
        for k, ln in enumerate(lines):
            if k:
                p.add_run().add_break()
            p.add_run(ln).font.size = Pt(pt)
        if not inner:
            rows = (("SVTH", m["svth"]), ("LỚP", m["lop"]), ("MÃ SV", m["mssv"]), ("GVHD", m["gvhd"]))
            first = True
            for k, v in rows:
                p = self.para(style="Bia")
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.left_indent = Cm(7.5)
                p.paragraph_format.line_spacing = 1.5
                p.paragraph_format.tab_stops.add_tab_stop(Cm(9.6))
                if first:
                    p.paragraph_format.space_before = Pt(40)
                    first = False
                p.add_run(f"{k}\t: ")
                self.inline(p, v)
        else:
            p = self.para(style="Bia")
            p.paragraph_format.space_before = Pt(60)
            p.add_run(f"GIẢNG VIÊN HƯỚNG DẪN: {m['gvhd'].upper()}")
        self.fresh_page = False

    def cover_footer(self, section):
        """'TP. HỒ CHÍ MINH NĂM …' đặt ở chân trang section bìa → luôn ở cuối trang dù tên đề tài dài hay ngắn."""
        section.footer_distance = Cm(3.0)
        p = section.footer.paragraphs[0]
        p.style = self.doc.styles["Bia"]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run(f"{self.meta['noi']} NĂM {self.meta['nam']}")

    # ------------------------------------------------------------------ mục lục / danh mục
    def toc(self, title, instr, notoc_title=False):
        self.heading(title, 1, style="Tieu de phu" if notoc_title else "Heading 1")
        p = self.doc.add_paragraph(style="Normal")
        add_field(p, instr, "[Mở trong Word và nhấn F9 (Update Field) để cập nhật danh mục]")
        self.last_par = p

    # ------------------------------------------------------------------ bảng
    def table(self, rows, aligns, plain=False, src_next=False):
        """Bảng: cỡ chữ/độ rộng cột tự tính theo nội dung (đo bằng font TNR thật) để không vỡ chữ giữa từ.

        Giữ trang: tiêu đề bảng (keep-with-next) dính hàng tiêu đề cột + dòng đầu; bảng ngắn (ước tính
        < 5 cm) giữ trọn một trang, bảng dài hơn được ngắt giữa các dòng (lặp hàng tiêu đề cột); hai dòng
        cuối giữ liền với dòng 'Nguồn' (src_next=True).
        """
        ncol = max(len(r) for r in rows)
        rows = [r + [""] * (ncol - len(r)) for r in rows]
        aligns = (aligns + [""] * ncol)[:ncol]
        # cột số → canh phải (nếu markdown không chỉ định)
        num_re = re.compile(r"^[−\-+]?[\d.,]+\s*%?$|^[\d.,]+\s*[–-]\s*[\d.,]+%?$")
        for j in range(ncol):
            body = [r[j] for r in rows[1:] if r[j].strip() not in ("", "–", "-")]
            if not aligns[j] and body and sum(bool(num_re.match(c.replace("*", "").strip())) for c in body) \
                    >= 0.8 * len(body):
                # số ngắn (STT, mức 1–3) canh giữa; số liệu canh phải
                aligns[j] = "c" if max(len(c.strip()) for c in body) <= 3 else "r"
        dense = ncol >= 7 or self.part == "pl"
        lay = table_layout(rows, plain, dense)
        widths, size, pad = lay["widths"], lay["size"], lay["pad"]
        t = self.doc.add_table(rows=len(rows), cols=ncol)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = t._tbl.tblPr
        borders = parse_xml(f'<w:tblBorders {nsdecls("w")}>' + "".join(
            f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
            for s in ("top", "left", "bottom", "right", "insideH", "insideV")) + "</w:tblBorders>")
        tblPr.append(borders)
        layout = OxmlElement("w:tblLayout")
        layout.set(qn("w:type"), "fixed")
        tblPr.append(layout)
        mar = int(pad * 567)
        tblPr.append(parse_xml(f'<w:tblCellMar {nsdecls("w")}><w:left w:w="{mar}" w:type="dxa"/>'
                               f'<w:right w:w="{mar}" w:type="dxa"/></w:tblCellMar>'))
        tblW = tblPr.find(qn("w:tblW"))
        if tblW is None:
            tblW = OxmlElement("w:tblW")
            tblPr.append(tblW)
        tblW.set(qn("w:type"), "dxa")
        tblW.set(qn("w:w"), str(int(sum(widths) * 567)))
        grid = t._tbl.tblGrid
        for j, gc in enumerate(grid.findall(qn("w:gridCol"))):
            gc.set(qn("w:w"), str(int(widths[j] * 567)))
        n = len(rows)
        keep_all = lay["height"] < 5.0  # bảng rất ngắn: không tách trang; bảng dài hơn được ngắt giữa dòng
        hdr_rows = 0 if plain else 1
        AL = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER, "r": WD_ALIGN_PARAGRAPH.RIGHT,
              "": WD_ALIGN_PARAGRAPH.LEFT}
        for i, row in enumerate(rows):
            tr = t.rows[i]
            trPr = tr._tr.get_or_add_trPr()
            cs = OxmlElement("w:cantSplit")
            trPr.append(cs)
            if i == 0 and not plain:
                th = OxmlElement("w:tblHeader")
                trPr.append(th)
            if keep_all:
                kwn = i < n - 1 or src_next
            else:  # tiêu đề cột + dòng đầu; hai dòng cuối + dòng Nguồn
                kwn = i < hdr_rows + 1 or (i >= n - 2 and (i < n - 1 or src_next))
            for j, txt in enumerate(row):
                cell = tr.cells[j]
                cell.width = Cm(widths[j])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p = cell.paragraphs[0]
                p.style = self.doc.styles["Noi dung bang"]
                if i == 0 and not plain:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    shade(cell)
                    self.inline(p, txt, bold=True, size=size)
                else:
                    p.alignment = AL[aligns[j]]
                    if is_numeric_cell(txt):  # số liệu ("0,85 / 0,26") không bị ngắt dòng
                        txt = txt.strip().replace(" ", " ")
                    self.inline(p, txt, size=size)
                p.paragraph_format.keep_with_next = kwn
        self.fresh_page = False
        self.last_par = None
        return t

    # ------------------------------------------------------------------ hình
    def image(self, rel):
        path = (self.src / rel).resolve()
        if not path.exists():
            warn(f"{self.cur_file}: không thấy ảnh {rel}")
            p = self.para(f"[THIẾU ẢNH: {rel}]", style="Hinh anh")
            for r in p.runs:
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW
            return
        try:
            from PIL import Image
            with Image.open(path) as im:
                wpx, hpx = im.size
                dpi = im.info.get("dpi", (200, 200))[0] or 200
            w_cm = wpx / float(dpi) * 2.54
        except Exception:
            wpx = hpx = 1
            w_cm = TEXT_W
        w_cm = min(w_cm, TEXT_W)
        h_cm = w_cm * hpx / wpx
        if h_cm > 20.0:  # hình quá cao: giới hạn chiều cao để không tràn trang
            w_cm *= 20.0 / h_cm
        p = self.doc.add_paragraph(style="Hinh anh")
        p.add_run().add_picture(str(path), width=Cm(w_cm))
        self.fresh_page = False
        self.last_par = p

    # ------------------------------------------------------------------ dòng kẻ chấm (nhận xét)
    def comment_page(self, title, signer, note):
        self.heading(title, 1)
        for _ in range(19):
            p = self.doc.add_paragraph(style="Dong ke")
            p.paragraph_format.line_spacing = Pt(25)
            p.add_run("\t")
        p = self.para("Điểm đánh giá: ………………… (bằng chữ: ……………………………………)", style="Normal")
        p.paragraph_format.space_before = Pt(12)
        p = self.para("TP. Hồ Chí Minh, ngày … tháng … năm …", style="Normal",
                      align=WD_ALIGN_PARAGRAPH.CENTER, italic=True)
        p.paragraph_format.left_indent = Cm(6.0)
        p.paragraph_format.space_after = Pt(0)
        p = self.para(signer, style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True)
        p.paragraph_format.left_indent = Cm(6.0)
        p.paragraph_format.space_after = Pt(0)
        p = self.para(note, style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, italic=True)
        p.paragraph_format.left_indent = Cm(6.0)

    def divider_page(self, title, lines):
        """Trang tiêu đề có số trang (hiện trong mục lục) đặt trước các phiếu bản cứng đóng kèm."""
        self.heading(title, 1)
        for i, t in enumerate(lines):
            p = self.para(t, style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, italic=(i == 0))
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.space_before = Pt(60 if i == 0 else 6)

    # ------------------------------------------------------------------ render khối
    def render(self, blocks, part, default_title=None, title_style=None):
        """part: front | main | tltk | pl. default_title: chèn nếu file không mở đầu bằng #."""
        self.part = part
        if default_title and not (blocks and blocks[0].kind == "h" and blocks[0].level == 1):
            self.heading(default_title, 1, style=title_style)
        prev = None
        for bi, b in enumerate(blocks):
            k = b.kind
            if k == "h":
                if b.level == 1:
                    st = title_style if (title_style and bi == 0) else "Heading 1"
                    self.heading(b.text, 1, style=st)
                elif part == "tltk":
                    self.heading(b.text, b.level, style="Nhom TLTK")
                else:
                    self.heading(b.text, b.level)
            elif k == "p":
                if part == "tltk" and len(b.text) < 60 and strip_wrap(b.text) != b.text.strip():
                    self.heading(strip_wrap(b.text), 2, style="Nhom TLTK")  # **Tiếng Việt** → tiêu đề nhóm
                elif part == "tltk":
                    self.para(b.text, style="Tai lieu tham khao")
                    if re.search(r"\d{4}", b.text) and len(b.text) > 30:
                        self.stats["tltk"] += 1
                else:
                    self.para(b.text)
            elif k == "list":
                if part == "tltk":
                    for o, lv, tx, nm in b.items:
                        self.para((f"{nm}. " if o else "") + tx, style="Tai lieu tham khao")
                        self.stats["tltk"] += 1
                else:
                    self.list_block(b)
            elif k == "table":
                if not b.items:
                    continue
                nxt = blocks[bi + 1] if bi + 1 < len(blocks) else None
                self.table(b.items, b.aligns, src_next=bool(nxt and nxt.kind == "src"))
                if not (prev and prev.kind == "cap") and part in ("main",):
                    warn(f"{self.cur_file}:{b.line}: bảng không có dòng tên 'Bảng X.Y. ...' ngay phía trên")
                if part in ("main", "pl") and prev and prev.kind == "cap" and not (nxt and nxt.kind == "src"):
                    warn(f"{self.cur_file}:{b.line}: bảng thiếu dòng 'Nguồn: ...' ngay dưới")
            elif k == "img":
                self.image(b.extra)
                nxt = blocks[bi + 1] if bi + 1 < len(blocks) else None
                if nxt and nxt.kind == "src" and self.last_par is not None:
                    self.last_par.paragraph_format.keep_with_next = True
                if not (prev and prev.kind == "cap"):
                    warn(f"{self.cur_file}:{b.line}: hình không có dòng 'Hình X.Y. ...' ngay phía trên")
                if not (nxt and nxt.kind == "src"):
                    warn(f"{self.cur_file}:{b.line}: hình thiếu dòng 'Nguồn: ...' ngay dưới")
            elif k == "cap":
                self.caption(b)
            elif k == "src":
                p = self.para(b.text, style="Nguon")
                if prev and prev.kind == "table":
                    p.paragraph_format.space_before = Pt(4)
            elif k == "eq":
                p = self.doc.add_paragraph(style="Cong thuc")
                if b.num:
                    p.add_run("\t")
                    self.inline(p, b.text)
                    p.add_run(f"\t({b.num})")
                else:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    self.inline(p, b.text)
                self.stats["cong_thuc"] += 1
                self.fresh_page = False
                self.last_par = p
            elif k == "code":
                for ln in (b.text.splitlines() or [""]):
                    p = self.doc.add_paragraph(style="Ma nguon")
                    r = p.add_run(ln)
                    r.font.name = "Courier New"
                    rf = r._r.get_or_add_rPr()
                    set_rfonts(rf, "Courier New")
                    self.last_par = p
            elif k == "quote":
                self.para(b.text, style="Trich dan")
            prev = b

    def caption(self, b: Block):
        kind, num = b.extra, b.num
        is_pl = self.part == "pl" or num.upper().startswith("PL")
        if kind == "Bảng":
            st = "Ten bang PL" if is_pl else "Ten bang"
            self.stats["bang_pl" if is_pl else "bang"] += 1
        elif kind == "Sơ đồ":
            st = "Ten hinh PL" if is_pl else "Ten so do"
            self.stats["hinh_pl" if is_pl else "so_do"] += 1
        else:
            st = "Ten hinh PL" if is_pl else "Ten hinh"
            self.stats["hinh_pl" if is_pl else "hinh"] += 1
        p = self.doc.add_paragraph(style=st)
        self.inline(p, b.text)
        self.fresh_page = False
        self.last_par = p

    def list_block(self, b: Block):
        num_ids = {}
        for o, lv, tx, nm in b.items:
            if o:
                key = ("o", lv)
                if key not in num_ids:
                    num_ids[key] = self._new_num(901, start=nm or 1) if lv == 0 else self._new_num(901)
                nid = num_ids[key]
            else:
                nid = self.bullet_num
            # mức con mới → mở lại đánh số mức con
            for kk in list(num_ids):
                if kk[1] > lv:
                    del num_ids[kk]
            p = self.doc.add_paragraph(style="Danh sach")
            numPr = p._p.get_or_add_pPr().get_or_add_numPr()
            numPr.get_or_add_ilvl().val = lv
            numPr.get_or_add_numId().val = nid
            self.inline(p, tx)
            self.last_par = p
        self.fresh_page = False

    def bookmark_last(self, name):
        if self.last_par is not None:
            add_bookmark(self.last_par, name, self.bookmark_id)
            self.bookmark_id += 1
            return True
        return False


# ========================================================================================= 5. KIỂM TRA NỘI DUNG
def lint(fname: str, blocks: list[Block], chap_no: str | None):
    # mỗi cấp ≥ 2 tiểu mục
    stack = []  # (level, text, children)
    def close(upto):
        while stack and stack[-1][0] >= upto:
            lvl, txt, ch = stack.pop()
            if ch == 1:
                warn(f"{fname}: mục '{txt[:50]}' chỉ có 1 tiểu mục cấp {lvl + 1} (quy định: ≥ 2)")
    for b in blocks:
        if b.kind == "h":
            close(b.level)
            if stack and b.level == stack[-1][0] + 1:
                stack[-1][2] += 1
            stack.append([b.level, b.text, 0])
    close(0)
    # số bảng/hình khớp chương, không trùng
    seen = {}
    for b in blocks:
        if b.kind == "cap":
            key = (b.extra, b.num)
            if key in seen:
                warn(f"{fname}:{b.line}: trùng số '{b.extra} {b.num}'")
            seen[key] = 1
            if chap_no and not b.num.upper().startswith("PL") and b.num.split(".")[0] != chap_no:
                warn(f"{fname}:{b.line}: '{b.extra} {b.num}' không khớp số chương {chap_no}")
        if b.kind == "eq" and chap_no and b.num and b.num.split(".")[0] != chap_no:
            warn(f"{fname}:{b.line}: công thức ({b.num}) không khớp số chương {chap_no}")


# ========================================================================================= 6. QUY TRÌNH
FRONT_FILES = [("loi_cam_on", ["00a_loi_cam_on.md"]), ("viet_tat", ["viet_tat.md"]),
               ("mo_dau", ["00_loi_mo_dau.md"])]
MAIN_FILES = [("c1", ["01_chuong1.md", "01_*.md"]), ("c2", ["02_chuong2.md", "02_*.md"]),
              ("c3", ["03_chuong3.md", "03_*.md"]), ("c4", ["04_chuong4.md", "04_*.md"]),
              ("ket_luan", ["05_ket_luan.md", "05_*.md"])]
BACK_FILES = [("tltk", ["06_tai_lieu_tham_khao.md", "06_*.md"]), ("phu_luc", ["07_phu_luc.md", "07_*.md"]),
              ("phu_luc_qt", ["phu_luc_quy_tac.md"])]


def find_file(src: Path, patterns):
    for pat in patterns:
        hits = sorted(src.glob(pat))
        if hits:
            return hits[0]
    return None


def load_meta(src: Path) -> dict:
    meta = dict(META_DEFAULT)
    f = src / "meta.yaml"
    if f.exists():
        try:
            data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            meta.update({k: str(v) for k, v in data.items() if v is not None and str(v).strip()})
        except Exception as e:  # noqa: BLE001
            warn(f"meta.yaml lỗi ({e}) – dùng giá trị mặc định")
    else:
        warn("chưa có meta.yaml – dùng thông tin bìa mặc định")
    for k in ("svth", "lop", "mssv", "gvhd", "nam", "don_vi", "ten_de_tai"):
        v = meta.get(k, "")
        if v.strip(" .…") == "" or MARKER_RE.search(v):
            warn(f"meta.yaml: '{k}' chưa điền (bìa đang ghi '{v}')")
    return meta


def build(src: Path, out: Path, update_on_open: bool):
    print(f"Nguồn : {src}\nĐích  : {out}")
    meta = load_meta(src)
    files = {}
    for key, pats in FRONT_FILES + MAIN_FILES + BACK_FILES:
        f = find_file(src, pats)
        if f is None:
            if key != "phu_luc_qt":
                warn(f"thiếu file {pats[0]} – bỏ qua")
            continue
        text = f.read_text(encoding="utf-8-sig")
        files[key] = (f, parse_md(text), text)

    # thống kê caption trước để biết có cần danh mục bảng / hình / sơ đồ
    def caps(kind_set):
        return [b for k in ("mo_dau", "c1", "c2", "c3", "c4", "ket_luan") if k in files
                for b in files[k][1] if b.kind == "cap" and b.extra in kind_set and not b.num.upper().startswith("PL")]

    has_tab, has_fig, has_sd = caps({"Bảng"}), caps({"Hình", "Biểu đồ", "Đồ thị"}), caps({"Sơ đồ"})

    for key, (f, blocks, _) in files.items():
        chap = key[1] if key in ("c1", "c2", "c3", "c4") else None
        lint(f.name, blocks, chap)

    B = Builder(src, meta, update_on_open)

    def go(key, part, title=None, title_style=None):
        if key not in files:
            return False
        f, blocks, text = files[key]
        B.cur_file = f.name
        B.render(blocks, part, default_title=title, title_style=title_style)
        cnt = len(MARKER_RE.findall(re.sub(r"<!--.*?-->", "", text, flags=re.S)))
        if cnt:
            B.markers_by_file[f.name] = cnt
            B.stats["marker"] += cnt
        return True

    # Bìa ngoài + bìa lót (section 1, không đánh số; viền trang chỉ ở trang đầu)
    sec1 = B.doc.sections[0]
    set_page_border(sec1, True)
    B.cover(inner=False)
    B.cover(inner=True)
    B.cover_footer(sec1)
    mc = sum(len(MARKER_RE.findall(str(meta.get(k, "")))) for k in
             ("truong", "don_vi", "ten_de_tai", "svth", "lop", "mssv", "gvhd", "nam"))
    if mc:
        B.markers_by_file["meta.yaml (bìa)"] = mc
        B.stats["marker"] += mc

    # Phần đầu – số La Mã
    B.new_section("lowerRoman", 1)
    go("loi_cam_on", "front", "LỜI CẢM ƠN")  # Heading 1 → có trong mục lục (trang i), đúng thứ tự đóng cuốn
    B.toc("MỤC LỤC", r'TOC \o "1-3" \h \z \u', notoc_title=True)
    go("viet_tat", "front", "DANH MỤC CÁC TỪ VIẾT TẮT")
    if has_tab:
        B.toc("DANH MỤC BẢNG", r'TOC \h \z \t "Ten bang,9"')
    if has_fig:
        B.toc("DANH MỤC HÌNH", r'TOC \h \z \t "Ten hinh,9"')
    if has_sd:
        B.toc("DANH MỤC SƠ ĐỒ", r'TOC \h \z \t "Ten so do,9"')
    go("mo_dau", "front", "LỜI MỞ ĐẦU")

    # Phần chính – số Ả Rập từ 1 tại Chương 1
    B.new_section("decimal", 1)
    started = False
    for key in ("c1", "c2", "c3", "c4", "ket_luan"):
        if key not in files:
            continue
        before = len(B.doc.paragraphs)
        go(key, "main", "KẾT LUẬN" if key == "ket_luan" else None)
        if not started and len(B.doc.paragraphs) > before:
            add_bookmark(B.doc.paragraphs[before], BOOK_START, 1)
            started = True
    if started:
        B.bookmark_last(BOOK_END)
    go("tltk", "tltk", "TÀI LIỆU THAM KHẢO")
    if "tltk" in files and B.stats["tltk"] == 0:
        warn("không đếm được mục tài liệu tham khảo nào (mỗi tài liệu cần năm xuất bản)")

    # Nhận xét (để trống viết tay; phiếu điểm TT03/TT04A/TT04B đóng kèm ngay sau mỗi trang).
    # meta.yaml `vi_tri_nhan_xet`: "cuoi" = sau Phụ lục (theo "Yêu cầu nộp báo cáo thực tập": các phiếu đóng
    # sau cùng cuốn báo cáo); "sau_tltk" = ngay sau Tài liệu tham khảo (theo thứ tự đóng cuốn trong
    # "Hướng dẫn trình bày báo cáo thực tập").
    # Mỗi phần nhận xét = một trang tiêu đề có số trang (hiện trong mục lục) + phiếu theo mẫu của Khoa đóng ngay
    # sau (PHIEU; chèn vào PDF ở bước chen_phieu, không đánh số trang). meta.yaml `nhan_xet_bo`: các phần bỏ hẳn
    # (cách nhau dấu phẩy: co_quan, gvhd, phan_bien).
    bo = {x.strip().lower() for x in meta.get("nhan_xet_bo", "").split(",") if x.strip()}

    def nhan_xet():
        for khoa, tieu_de, mo_ta, _ in PHIEU:
            if khoa not in bo:
                B.divider_page(tieu_de, [f"({mo_ta} được đóng kèm ngay sau trang này)"])

    nx_cuoi = meta.get("vi_tri_nhan_xet", "sau_tltk").strip().lower() == "cuoi"
    if not nx_cuoi:
        nhan_xet()
    go("phu_luc", "pl", "PHỤ LỤC")
    go("phu_luc_qt", "pl", "PHỤ LỤC" if "phu_luc" not in files else None)
    if nx_cuoi:
        nhan_xet()

    # Bìa cuối – trang trắng, không số trang
    B.new_section(None, None, footer=False)
    B.doc.add_paragraph(style="Normal")

    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        B.doc.save(str(out))
    except PermissionError:
        sys.exit(f"LỖI: không ghi được {out} – file đang mở trong Word? Đóng file rồi chạy lại.")
    return B, files


# ========================================================================================= 7. WORD COM
def _word_mo():
    """Mở Word qua COM. Nếu COM trả về chính phiên Word người dùng đang mở tài liệu thì KHÔNG ẩn cửa sổ đó."""
    import win32com.client
    word = win32com.client.DispatchEx("Word.Application")
    cua_nguoi_dung = word.Documents.Count > 0
    if not cua_nguoi_dung:
        word.Visible = False
    word.DisplayAlerts = 0
    return word, cua_nguoi_dung


def _word_dong(word, cua_nguoi_dung):
    """Chỉ thoát Word khi không còn tài liệu nào khác đang mở (không đóng tài liệu của người dùng)."""
    try:
        if cua_nguoi_dung or word.Documents.Count > 0:
            word.DisplayAlerts = -1
            word.Visible = True
        else:
            word.Quit(0)
    except Exception:  # noqa: BLE001
        pass


def word_finalize(docx: Path, pdf: Path | None):
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    word, cua_nd = _word_mo()
    res = {}
    doc = None
    try:
        doc = word.Documents.Open(str(docx), False, False, False)
        for _ in range(3):  # lặp: độ dài mục lục làm dịch số trang La Mã của danh mục phía sau
            doc.Fields.Update()
            for i in range(1, doc.TablesOfContents.Count + 1):
                doc.TablesOfContents(i).Update()
            doc.Repaginate()
        if doc.TablesOfContents.Count:  # "CHƯƠNG 1<ngắt dòng>TÊN" → mục lục ghi "CHƯƠNG 1. TÊN"
            for n in range(1, 13):
                f = doc.TablesOfContents(1).Range.Find
                f.ClearFormatting()
                f.Replacement.ClearFormatting()
                # đối số theo vị trí (pywin32 bỏ qua đối số tên ở Find.Execute): FindText, MatchCase,
                # WholeWord, Wildcards, SoundsLike, AllForms, Forward, Wrap, Format, ReplaceWith, Replace
                f.Execute(f"CHƯƠNG {n} ", True, False, False, False, False, True, 0, False, f"CHƯƠNG {n}. ", 2)
        if doc.TablesOfContents.Count:
            toc_no_orphan(doc.TablesOfContents(1).Range)
            doc.Repaginate()
        res["tong_trang"] = doc.ComputeStatistics(2)
        if doc.Bookmarks.Exists(BOOK_START) and doc.Bookmarks.Exists(BOOK_END):
            a = doc.Bookmarks(BOOK_START).Range.Information(3)
            b = doc.Bookmarks(BOOK_END).Range.Information(3)
            res["trang_chinh"] = b - a + 1
            res["trang_chuong1_tuyet_doi"] = a
            res["so_trang_hien_thi_chuong1"] = doc.Bookmarks(BOOK_START).Range.Information(1)
        res["so_muc_luc"] = doc.TablesOfContents.Count
        doc.Save()
        if pdf is not None:
            # SaveAs2 (wdFormatPDF = 17) thay cho ExportAsFixedFormat: ExportAsFixedFormat từ phiên Word ẩn làm
            # đóng luôn cửa sổ Word người dùng đang mở (đã kiểm chứng 26/11/2026); SaveAs2 thì không.
            doc.SaveAs2(str(pdf), 17)
    finally:
        if doc is not None:
            doc.Close(0)
        _word_dong(word, cua_nd)
        del word
        pythoncom.CoUninitialize()
    return res


def toc_no_orphan(rng, width_cm=TEXT_W - 0.8 - 1.3):
    """Dòng mục lục cấp 1 (in đậm 13pt) dài hơn một dòng mà dòng 2 chỉ còn 1–2 chữ → chèn ngắt dòng (^l) tại
    điểm cân (ưu tiên trước 'VÀ', sau '–'). width_cm: bề rộng dòng trừ thụt phải và chỗ cho dấu chấm + số trang."""
    for k in range(1, rng.Paragraphs.Count + 1):
        para = rng.Paragraphs(k)
        if para.Range.Font.Bold != -1:
            continue
        title = para.Range.Text.split("	")[0].strip()
        if len(title.split()) < 4 or text_cm(title, 13, True) <= width_cm:
            continue
        # dòng cuối khi Word tự ngắt (tham lam)
        line, last = [], []
        for w in title.split():
            if line and text_cm(" ".join(line + [w]), 13, True) > width_cm + 1.3:
                line = []
            line.append(w)
        last = line
        if len(last) > 2:
            continue
        lines = balance_lines(title, 13, width_cm)
        if len(lines) != 2:
            continue
        a, b = lines[0].split()[-1], lines[1].split()[0]
        f = para.Range.Find
        f.ClearFormatting()
        f.Replacement.ClearFormatting()
        f.Execute(f"{a} {b}", True, False, False, False, False, True, 0, False, f"{a}^l{b}", 1)


PHIEU = [  # (khóa, tiêu đề trang, mô tả phiếu, tên file mẫu)
    ("co_quan", "NHẬN XÉT CỦA CƠ QUAN THỰC TẬP",
     "Phiếu nhận xét và đánh giá thực tập tốt nghiệp – mẫu TT03, có chữ ký và đóng dấu của đơn vị thực tập,",
     "TT03-Phieu cham diem-Thuc tap_CQ.doc"),
    ("gvhd", "NHẬN XÉT CỦA GIẢNG VIÊN HƯỚNG DẪN",
     "Phiếu chấm điểm báo cáo thực tập tốt nghiệp dùng cho người hướng dẫn – mẫu TT04A",
     "TT04A-Phieu cham diem-Thuc tap_HD.doc"),
    ("phan_bien", "NHẬN XÉT CỦA GIẢNG VIÊN PHẢN BIỆN",
     "Phiếu chấm điểm báo cáo thực tập tốt nghiệp dùng cho người phản biện – mẫu TT04B",
     "TT04B-Phieu cham diem-Thuc tap_PB.doc"),
]
THU_MUC_PHIEU = ROOT / "Báo cáo thực tập" / "Báo cáo thực tập" / "Mẫu báo cáo"
DAU_PHIEU = "được đóng kèm ngay sau trang này"


def chen_phieu(pdf: Path, meta: dict):
    """Chèn các phiếu mẫu của Khoa (đổi .doc → PDF bằng Word, giữ nguyên trình bày, không đánh số trang) vào PDF,
    ngay sau trang tiêu đề tương ứng. Trả về {khóa: số trang đã chèn}."""
    import shutil
    import tempfile

    import fitz
    import pythoncom
    import win32com.client

    bo = {x.strip().lower() for x in meta.get("nhan_xet_bo", "").split(",") if x.strip()}
    thu_muc = Path(meta.get("thu_muc_phieu", "") or THU_MUC_PHIEU)
    can = [(k, t, f) for k, t, _, f in PHIEU if k not in bo]
    tmp = Path(tempfile.mkdtemp(prefix="phieu_"))
    pdfs = {}
    pythoncom.CoInitialize()
    word, cua_nd = _word_mo()
    try:
        for k, _, f in can:
            goc = thu_muc / f
            if not goc.exists():
                warn(f"thiếu phiếu mẫu {goc} – không chèn")
                continue
            ban_sao = tmp / f"{k}{goc.suffix}"          # làm trên bản sao: không đụng file mẫu (có thể đang mở)
            shutil.copyfile(goc, ban_sao)
            doc = word.Documents.Open(str(ban_sao), False, True, False)
            try:
                doc.SaveAs2(str(tmp / f"{k}.pdf"), 17)       # không dùng ExportAsFixedFormat (xem word_finalize)
                pdfs[k] = tmp / f"{k}.pdf"
            finally:
                doc.Close(0)
    finally:
        _word_dong(word, cua_nd)
        del word
        pythoncom.CoUninitialize()

    d = fitz.open(str(pdf))
    kq = {}
    for k, tieu_de, _ in reversed(can):                  # chèn từ cuối lên để chỉ số trang phía trước không đổi
        if k not in pdfs:
            continue
        vt = [i for i in range(d.page_count) if tieu_de in d[i].get_text() and DAU_PHIEU in
              " ".join(d[i].get_text().split())]
        if not vt:
            warn(f"không thấy trang tiêu đề '{tieu_de}' trong PDF – không chèn phiếu")
            continue
        with fitz.open(str(pdfs[k])) as ph:
            d.insert_pdf(ph, start_at=vt[-1] + 1)
            kq[k] = ph.page_count
    moi = pdf.with_suffix(".tmp.pdf")
    d.save(str(moi), garbage=3, deflate=True)
    tong = d.page_count
    d.close()
    moi.replace(pdf)
    shutil.rmtree(tmp, ignore_errors=True)
    return kq, tong


def render_png(pdf: Path, pages: str, outdir: Path, dpi=70):
    import fitz

    outdir.mkdir(parents=True, exist_ok=True)
    d = fitz.open(str(pdf))
    sel = set()
    for part in pages.split(","):
        part = part.strip()
        if not part:
            continue
        if part == "all":
            sel = set(range(1, len(d) + 1))
            break
        if "-" in part:
            a, b = part.split("-")
            sel.update(range(int(a), int(b) + 1))
        else:
            sel.add(int(part))
    paths = []
    for k in sorted(sel):
        if 1 <= k <= len(d):
            pth = outdir / f"trang_{k:02d}.png"
            d[k - 1].get_pixmap(dpi=dpi).save(str(pth))
            paths.append(pth)
    d.close()
    return paths


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=str(ROOT / "bao_cao"), help="thư mục chứa các file .md (mặc định bao_cao/)")
    ap.add_argument("--out", default=str(ROOT / "Bao_cao_thuc_tap_DoGiaKhiem.docx"), help="file .docx đầu ra")
    ap.add_argument("--pdf", action="store_true", help="dùng Word cập nhật mục lục, lưu docx, xuất PDF, đếm trang")
    ap.add_argument("--png", default="", help="(kèm --pdf) render các trang PDF ra PNG, ví dụ '1-5,9' hoặc 'all'")
    ap.add_argument("--dpi", type=int, default=70)
    a = ap.parse_args()
    src, out = Path(a.src).resolve(), Path(a.out).resolve()
    if not src.is_dir():
        sys.exit(f"Không thấy thư mục nguồn {src}")
    B, files = build(src, out, update_on_open=not a.pdf)
    s = B.stats
    print("\n=== THỐNG KÊ ===")
    print(f"File đã ghép     : {', '.join(f.name for f, _, _ in files.values()) or '(không có)'}")
    print(f"Bảng (phần chính): {s['bang']}   | bảng phụ lục: {s['bang_pl']}")
    print(f"Hình (phần chính): {s['hinh']}   | sơ đồ: {s['so_do']} | hình phụ lục: {s['hinh_pl']}")
    print(f"Công thức        : {s['cong_thuc']}")
    print(f"Tài liệu tham khảo: {s['tltk']}")
    print(f"Marker còn lại   : {s['marker']}" + (
        "  (" + ", ".join(f"{k}: {v}" for k, v in B.markers_by_file.items()) + ")" if s["marker"] else ""))
    if s["marker"]:
        print("  [CẢNH BÁO] còn marker [CẦN XÁC NHẬN]/[ĐIỀN SAU] (được tô vàng trong file Word)")
    if a.pdf:
        pdf = out.with_suffix(".pdf")
        try:
            res = word_finalize(out, pdf)
        except Exception as e:  # noqa: BLE001
            sys.exit(f"LỖI Word COM: {e}\n(Đóng file {out.name} nếu đang mở trong Word rồi chạy lại.)")
        print(f"Tổng số trang    : {res.get('tong_trang')}")
        if "trang_chinh" in res:
            print(f"Trang phần chính : {res['trang_chinh']} (Chương 1 → Kết luận; Chương 1 ở trang PDF "
                  f"{res['trang_chuong1_tuyet_doi']}, đánh số {res['so_trang_hien_thi_chuong1']})")
            if res["trang_chinh"] > 27:
                print("  [CẢNH BÁO] phần chính vượt 27 trang (QUY_UOC)")
        try:
            kq, tong = chen_phieu(pdf, B.meta)
            print(f"Phiếu đã chèn    : {', '.join(f'{k} ({n} trang)' for k, n in kq.items()) or '(không)'} "
                  f"→ PDF {tong} trang (phiếu không đánh số trang; file Word không chứa phiếu)")
        except Exception as e:  # noqa: BLE001
            warn(f"không chèn được phiếu vào PDF: {e}")
        print(f"PDF              : {pdf}")
        if a.png:
            outdir = out.parent / (out.stem + "_png")
            ps = render_png(pdf, a.png, outdir, a.dpi)
            print(f"PNG              : {len(ps)} trang → {outdir}")
    else:
        print("(Chưa cập nhật mục lục: chạy kèm --pdf, hoặc mở bằng Word và đồng ý cập nhật field)")
    print(f"DOCX             : {out}")
    if WARN:
        print(f"Tổng cảnh báo    : {len(WARN)}")


if __name__ == "__main__":
    main()
