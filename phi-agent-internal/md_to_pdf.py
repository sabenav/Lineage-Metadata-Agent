"""
md_to_pdf.py  — fixed version

"""

import argparse
import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Flowable, Frame, HRFlowable,
    KeepTogether, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.lib.colors import HexColor

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
P_NAVY       = HexColor("#1B2A4A")
P_INDIGO     = HexColor("#3D52A0")
P_SLATE      = HexColor("#4A5568")
P_SLATE_MID  = HexColor("#718096")
P_SLATE_LITE = HexColor("#EDF2F7")
P_WHITE      = colors.white
P_RULE       = HexColor("#CBD5E0")

B_HIGH_FG    = HexColor("#7B1A1A")   # dark crimson text on light rose
B_HIGH_BG    = HexColor("#FED7D7")   # light rose tint
B_MED_FG     = HexColor("#744210")   # dark amber text on light yellow
B_MED_BG     = HexColor("#FEFCBF")   # light yellow tint
B_LOW_FG     = HexColor("#1C4532")   # dark green text on light mint
B_LOW_BG     = HexColor("#C6F6D5")   # light mint tint
B_DEF_FG     = P_SLATE
B_DEF_BG     = HexColor("#E2E8F0")

CODE_BG      = HexColor("#1A202C")
CODE_FG      = HexColor("#E2E8F0")
CODE_BORDER  = HexColor("#2D3748")

GCP_BG       = HexColor("#EBF4FF")
GCP_FG       = HexColor("#2B6CB0")

PAGE_W, PAGE_H = A4
MARGIN = 2.0 * cm
CONTENT_W  = PAGE_W - 2 * MARGIN

# Canonical map: lowercase token → (fg, bg)
SEV_MAP = {
    "high":     (B_HIGH_FG, B_HIGH_BG),
    "critical": (B_HIGH_FG, B_HIGH_BG),
    "p1":       (B_HIGH_FG, B_HIGH_BG),
    "medium":   (B_MED_FG,  B_MED_BG),
    "at risk":  (B_MED_FG,  B_MED_BG),
    "p2":       (B_MED_FG,  B_MED_BG),
    "low":      (B_LOW_FG,  B_LOW_BG),
    "healthy":  (B_LOW_FG,  B_LOW_BG),
    "p3":       (B_LOW_FG,  B_LOW_BG),
}

# Matches [HIGH], [MEDIUM], [AT RISK], etc. in raw markdown text
_BADGE_RE = re.compile(
    r"\[(HIGH|MEDIUM|LOW|HEALTHY|AT RISK|CRITICAL|P1|P2|P3)\]", re.IGNORECASE
)
_GCP_RE = re.compile(r"(bigquery:[^\s,|`\"<>]+)", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _hex(c) -> str:
    return "#%02x%02x%02x" % (int(c.red * 255), int(c.green * 255), int(c.blue * 255))


def _severity_for_cell(raw_text: str):
    """
    Detect severity from RAW (pre-inline_md) cell text.
    Returns (fg_color, bg_color) or None.

    Two matching modes:
      1. Bracketed badge anywhere in cell:  "[HIGH] High"  →  match
      2. Bare word is the ENTIRE cell:      "High"         →  match
         (covers recommendation tables where Effort/Impact columns use
          plain words like Medium, High, Low with no brackets)
    Multi-word keys checked first so 'at risk' beats 'at'.
    """
    lower = raw_text.strip().lower()
    # Mode 1: bracketed badge token present anywhere
    for key in sorted(SEV_MAP, key=lambda k: -len(k)):
        if f"[{key}]" in lower:
            return SEV_MAP[key]
    # Mode 2: the whole cell IS a severity word (no brackets)
    for key in sorted(SEV_MAP, key=lambda k: -len(k)):
        if lower == key:
            return SEV_MAP[key]
    return None


def _strip_badges(text: str) -> str:
    """Remove [HIGH] / [P1] etc. tokens, leaving only the label text."""
    return _BADGE_RE.sub(lambda m: m.group(1), text).strip()


def _colourise_gcp(text: str) -> str:
    def _rep(m):
        val = m.group(1)
        return f'<font color="{_hex(GCP_FG)}"><b>{val}</b></font>'
    return _GCP_RE.sub(_rep, text)


def _colourise_gcp_cell(text: str) -> str:
    """
    Table-cell variant: strip bigquery:project. prefix, show dataset.table only,
    then break at the dataset/table dot so each part is on its own line.
    This keeps every line short enough to fit in even narrow columns.
    """
    def _rep(m):
        val = m.group(1)
        colon_idx = val.find(':')
        if colon_idx > 0:
            rest = val[colon_idx + 1:]   # project.dataset.table
            first_dot = rest.find('.')
            if first_dot > 0:
                short = rest[first_dot + 1:]  # dataset.table
            else:
                short = rest
        else:
            short = val
        # Break at the remaining dot (dataset . table)
        short = short.replace('.', '.<br/>', 1)
        return f'<font size="6.5" color="{_hex(GCP_FG)}">{short}</font>'

    result = _GCP_RE.sub(_rep, text)
    # Multiple FQNs per cell: separate each FQN onto its own line
    result = re.sub(r',\s*(<font)', r',<br/>\1', result)
    return result


def _inline_md(text: str, colorise_badges: bool = True, table_cell: bool = False) -> str:
    """
    Bold, italic, inline-code, GCP resource colours.
    colorise_badges=False skips badge colouring for table cells.
    table_cell=True uses smaller GCP font with line-break wrapping.
    """
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", text)
    text = re.sub(r"\*\*(.+?)\*\*",     r"<b>\1</b>",         text)
    text = re.sub(r"\*(.+?)\*",          r"<i>\1</i>",         text)
    text = re.sub(
        r"`([^`]+)`",
        lambda m: f'<font name="Courier" size="7.5" color="{_hex(GCP_FG)}">{m.group(1)}</font>',
        text,
    )
    if colorise_badges:
        _BADGE_TOKENS_INLINE = ['AT RISK', 'CRITICAL', 'HEALTHY', 'MEDIUM', 'HIGH', 'LOW', 'P1', 'P2', 'P3']
        import re as _re2
        for _tok in _BADGE_TOKENS_INLINE:
            _esc = _re2.escape('[' + _tok + ']')
            text = _re2.sub(rf'({_esc})(?:\s+\1)+', r'\1', text, flags=_re2.IGNORECASE)
        def _rep(m):
            label = m.group(1).upper()
            fg, bg = SEV_MAP.get(label.lower(), (B_DEF_FG, B_DEF_BG))
            return f'<font color="{_hex(bg)}"><b>[{label}]</b></font>'
        text = _BADGE_RE.sub(_rep, text)
    else:
        text = _badge_strip_for_table(text)
    if table_cell:
        text = _colourise_gcp_cell(text)
    else:
        text = _colourise_gcp(text)
    return text


def _badge_strip_for_table(text: str) -> str:
    """
    In table cells the background conveys severity.
    Markdown writes '[TOKEN] Label' where Label echoes the token
    (e.g. [HIGH] High, [AT RISK] At Risk) and recommendations double the
    badge ([P1] [P1] Title...).
    Steps:
      1. Collapse duplicate badges: [P1] [P1] -> [P1]
      2. Replace [TOKEN] + its exact label word(s) -> <b>TOKEN</b>
         Using per-token patterns to avoid eating unrelated words.
    """
    _BADGE_TOKENS = ['AT RISK', 'CRITICAL', 'HEALTHY', 'MEDIUM', 'HIGH', 'LOW', 'P1', 'P2', 'P3']
    import re as _re

    # Step 1: collapse consecutive duplicate badges e.g. [P1] [P1] -> [P1]
    for tok in _BADGE_TOKENS:
        esc = _re.escape('[' + tok + ']')
        text = _re.sub(rf'({esc})(?:\s+\1)+', r'\1', text, flags=_re.IGNORECASE)

    # Step 2: per-token exact replacement
    # Match [TOKEN] followed optionally by the same token words in title-case
    for tok in _BADGE_TOKENS:
        words = tok.split()
        label_pat = r'\s+' + r'\s+'.join(_re.escape(w) for w in words)
        pattern = _re.compile(
            r'\[' + _re.escape(tok) + r'\]' + r'(?:' + label_pat + r')?',
            _re.IGNORECASE,
        )
        text = pattern.sub('<b>' + tok + '</b>', text)
    return text.strip()


# ---------------------------------------------------------------------------
# Custom Flowables
# ---------------------------------------------------------------------------

class CoverBanner(Flowable):
    def __init__(self, title: str, subtitle: str, width: float):
        super().__init__()
        self.title    = title
        self.subtitle = subtitle
        self.width    = width
        self.height   = 5 * cm

    def draw(self):
        c = self.canv
        c.setFillColor(P_NAVY)
        c.roundRect(0, 0, self.width, self.height, 6, fill=1, stroke=0)
        c.setFillColor(P_INDIGO)
        c.rect(0, 0, 5 * mm, self.height, fill=1, stroke=0)
        c.setFillColor(P_WHITE)
        c.setFont("Helvetica-Bold", 28)
        c.drawString(10 * mm, self.height - 1.6 * cm, self.title)
        c.setFont("Helvetica", 12)
        c.setFillColor(HexColor("#A0AEC0"))
        c.drawString(10 * mm, self.height - 2.8 * cm, self.subtitle)
        c.setStrokeColor(P_INDIGO)
        c.setLineWidth(1)
        c.line(10 * mm, 8 * mm, self.width - 4 * mm, 8 * mm)
        c.setFillColor(HexColor("#E53E3E"))
        c.roundRect(self.width - 3.6 * cm, self.height - 1.2 * cm, 3.2 * cm, 0.7 * cm, 3, fill=1, stroke=0)
        c.setFillColor(P_WHITE)
        c.setFont("Helvetica-Bold", 7)
        c.drawCentredString(self.width - 2.0 * cm, self.height - 0.85 * cm, "CONFIDENTIAL")


# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------

def build_styles() -> dict:
    def s(name, **kw):
        return ParagraphStyle(name, **kw)

    return {
        "h1": s("h1",
            fontName="Helvetica-Bold", fontSize=17, textColor=P_NAVY,
            spaceBefore=16, spaceAfter=2, leading=22),
        "h2": s("h2",
            fontName="Helvetica-Bold", fontSize=13, textColor=P_INDIGO,
            spaceBefore=14, spaceAfter=2, leading=18),
        "h3": s("h3",
            fontName="Helvetica-Bold", fontSize=10.5, textColor=P_SLATE,
            spaceBefore=8, spaceAfter=2, leading=15),
        "body": s("body",
            fontName="Helvetica", fontSize=9, textColor=P_SLATE,
            leading=14, spaceAfter=3),
        "blockquote": s("blockquote",
            fontName="Helvetica-Oblique", fontSize=9, textColor=P_SLATE_MID,
            leading=13, leftIndent=4),
        "bullet": s("bullet",
            fontName="Helvetica", fontSize=9, textColor=P_SLATE,
            leading=13, leftIndent=16, bulletIndent=4, spaceAfter=2),
        "code": s("code",
            fontName="Courier", fontSize=7.2, textColor=CODE_FG,
            leading=11, leftIndent=0, rightIndent=0),
        "toc_title": s("toc_title",
            fontName="Helvetica-Bold", fontSize=15, textColor=P_NAVY,
            spaceBefore=0, spaceAfter=8),
        "confidential": s("confidential",
            fontName="Helvetica-Oblique", fontSize=8,
            textColor=P_SLATE_MID, alignment=TA_CENTER),
    }


# ---------------------------------------------------------------------------
# Document template
# ---------------------------------------------------------------------------

class AttestationDoc(BaseDocTemplate):
    def __init__(self, filename, **kw):
        super().__init__(filename, **kw)
        self.toc = TableOfContents()
        self.toc.levelStyles = [
            ParagraphStyle("toc1", fontName="Helvetica-Bold", fontSize=10.5,
                           textColor=P_INDIGO, leading=18, leftIndent=0),
            ParagraphStyle("toc2", fontName="Helvetica", fontSize=9,
                           textColor=P_SLATE, leading=14, leftIndent=14),
        ]

    def afterFlowable(self, flowable):
        if not isinstance(flowable, Paragraph):
            return
        style = flowable.style.name
        text  = flowable.getPlainText()
        if style == "h1":
            key = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=0, closed=False)
            self.notify("TOCEntry", (0, text, self.page, key))
            self._h1_seen = True
        elif style == "h2":
            key = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
            self.canv.bookmarkPage(key)
            if getattr(self, "_h1_seen", False):
                self.canv.addOutlineEntry(text, key, level=1, closed=True)
                self.notify("TOCEntry", (1, text, self.page, key))
            else:
                self.canv.addOutlineEntry(text, key, level=0, closed=True)
                self.notify("TOCEntry", (0, text, self.page, key))


def _header_footer(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setStrokeColor(P_RULE)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, h - MARGIN + 5 * mm, w - MARGIN, h - MARGIN + 5 * mm)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(P_SLATE_MID)
    canvas.drawString(MARGIN, h - MARGIN + 7 * mm,
                      "Attestation Pack  ·  Data Engineering Lineage Intelligence")
    canvas.drawRightString(w - MARGIN, h - MARGIN + 7 * mm, "CONFIDENTIAL")
    canvas.line(MARGIN, MARGIN - 5 * mm, w - MARGIN, MARGIN - 5 * mm)
    canvas.drawString(MARGIN, MARGIN - 9 * mm, "Generated by Attestation Pipeline")
    canvas.drawRightString(w - MARGIN, MARGIN - 9 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_doc(output_path: str) -> AttestationDoc:
    doc = AttestationDoc(
        output_path,
        pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN + 8 * mm, bottomMargin=MARGIN + 8 * mm,
        title="Attestation Pack",
        author="Attestation Pipeline",
    )
    frame = Frame(
        MARGIN, MARGIN + 8 * mm,
        CONTENT_W, PAGE_H - 2 * MARGIN - 16 * mm,
        id="main",
    )
    doc.addPageTemplates([
        PageTemplate(id="main", frames=[frame], onPage=_header_footer),
    ])
    return doc


# ---------------------------------------------------------------------------
# Table builder  — FIXED
# ---------------------------------------------------------------------------

def _smart_col_widths(
    header_cells: list, total_w: float, data_rows: list | None = None
) -> list:
    """
    Distribute column widths based on semantic header keywords.
    WIDE is checked first so 'Affected Nodes' wins over 'nodes' (NARROW).
    After weight-based sizing, enforces minimums from both header and data cell
    content so no word (header or data) breaks mid-character.
    """
    _WIDE   = {'name', 'affected', 'depend', 'source', 'rational', 'mitig',
               'resolut', 'descri', 'logic', 'summar', 'benefit', 'consumer'}
    _NARROW = {'id', 'sev', 'count', 'effort', 'impact', 'stage', 'scope',
               'nodes', 'upstream', 'downstream', 'linked', 'priority', 'health'}
    _MED    = {'level', 'location', 'chain'}  # 'type'/'risk' → default 1.0 weight

    n = len(header_cells)
    if n <= 2:
        return [total_w / n] * n

    weights = []
    for h in header_cells:
        hl = h.lower()
        if any(k in hl for k in _WIDE):
            weights.append(1.8)
        elif any(k in hl for k in _NARROW):
            weights.append(0.4)
        elif any(k in hl for k in _MED):
            weights.append(0.85)
        else:
            weights.append(1.0)

    total_weight = sum(weights) or n
    widths = [w / total_weight * total_w for w in weights]

    # Header minimum: each column must fit its longest header word.
    # Helvetica-Bold 8.5pt ≈ 5.5pt/char average; cell has 14pt left+right padding.
    CHAR_W  = 5.5
    PADDING = 14
    ABS_MIN = 40
    minimums = []
    for h in header_cells:
        words = h.split() if h.split() else [h]
        longest = max(len(w) for w in words)
        minimums.append(max(longest * CHAR_W + PADDING, ABS_MIN))

    # Data minimum: scan actual cell content so long English words (e.g. "Inaccurate")
    # in narrow columns don't force a mid-character break.
    # Tokenise by spaces AND structural chars so FQN table names split at _ . / ,
    # rather than counting as one enormous token.
    if data_rows:
        _SPLIT_RE = re.compile(r'[\s_./,;:()\[\]]+')
        DATA_CHAR_W = 5.5
        for row in data_rows:
            for ci, cell in enumerate(row):
                if ci >= n:
                    continue
                plain = re.sub(r'<[^>]+>', '', str(cell))
                plain = re.sub(r'\*{1,2}|_{1,2}|`', '', plain)
                tokens = [t for t in _SPLIT_RE.split(plain) if t]
                if tokens:
                    longest_tok = max(len(t) for t in tokens)
                    minimums[ci] = max(minimums[ci], longest_tok * DATA_CHAR_W + PADDING)

    # Bump columns below their minimum; scale down wide columns to compensate.
    widths = [max(w, m) for w, m in zip(widths, minimums)]
    deficit = sum(widths) - total_w
    if deficit > 0:
        scalable = [i for i in range(n) if widths[i] > minimums[i]]
        scalable_sum = sum(widths[i] for i in scalable)
        if scalable_sum > 0:
            scale = 1.0 - deficit / scalable_sum
            for i in scalable:
                widths[i] = max(widths[i] * scale, minimums[i])

    # Normalize to exactly total_w
    s = sum(widths)
    return [w / s * total_w for w in widths] if s else [total_w / n] * n


def _parse_md_table(lines: list) -> list:
    rows = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if re.match(r"^\|[\s\-:|]+\|$", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        rows.append(cells)
    return rows


def _build_table(rows: list, styles: dict):
    if not rows:
        return None

    col_count = max(len(r) for r in rows)
    rows = [r + [""] * (col_count - len(r)) for r in rows]

    th_style = ParagraphStyle("th",
        fontName="Helvetica-Bold", fontSize=8.5,
        textColor=P_WHITE, leading=12)
    td_style = styles["body"]

    # FIX-1: Detect severity for every data cell using RAW text BEFORE _inline_md.
    # Build a parallel grid: sev_grid[ri][ci] = (fg, bg) or None
    sev_grid = []
    for ri, row in enumerate(rows):
        row_sevs = []
        for cell in row:
            row_sevs.append(_severity_for_cell(cell) if ri > 0 else None)
        sev_grid.append(row_sevs)

    # FIX-3: Per-cell styles — white text for colored cells, normal otherwise
    def _cell_style(ri, ci):
        sev = sev_grid[ri][ci]
        if sev:
            fg, _ = sev
            return ParagraphStyle(
                f"td_sev_{ri}_{ci}",
                fontName="Helvetica-Bold",
                fontSize=8.5,
                textColor=fg,   # white for HIGH/MED/LOW
                leading=12,
            )
        return th_style if ri == 0 else td_style

    # FIX-2: Build cell paragraphs — table cells skip badge inline colouring
    table_data = []
    for ri, row in enumerate(rows):
        para_row = []
        for ci, cell in enumerate(row):
            st = _cell_style(ri, ci)
            if ri == 0:
                para_row.append(Paragraph(_inline_md(cell, colorise_badges=False), st))
            else:
                para_row.append(Paragraph(_inline_md(cell, colorise_badges=False, table_cell=True), st))
        table_data.append(para_row)

    col_widths = _smart_col_widths(rows[0], CONTENT_W, data_rows=rows[1:])
    tbl = Table(table_data, colWidths=col_widths, repeatRows=1)

    ts = [
        ("BACKGROUND",     (0, 0), (-1, 0),  P_NAVY),
        ("TEXTCOLOR",      (0, 0), (-1, 0),  P_WHITE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [P_WHITE, P_SLATE_LITE]),
        ("GRID",           (0, 0), (-1, -1), 0.35, P_RULE),
        ("VALIGN",         (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING",     (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING",  (0, 0), (-1, -1), 5),
        ("LEFTPADDING",    (0, 0), (-1, -1), 6),
        ("RIGHTPADDING",   (0, 0), (-1, -1), 6),
        ("ROUNDEDCORNERS", [3, 3, 3, 3]),
    ]

    # FIX-3: Apply background to severity cells (sev_grid already computed from raw text)
    for ri in range(1, len(rows)):
        for ci in range(col_count):
            sev = sev_grid[ri][ci]
            if sev:
                _, bg = sev
                ts.append(("BACKGROUND", (ci, ri), (ci, ri), bg))
                # TEXTCOLOR via TableStyle is overridden by Paragraph textColor,
                # but set it for consistency / any plain-text fallback
                fg, _ = sev
                ts.append(("TEXTCOLOR", (ci, ri), (ci, ri), fg))

    tbl.setStyle(TableStyle(ts))
    return tbl


# ---------------------------------------------------------------------------
# Code block builder
# ---------------------------------------------------------------------------

def _build_code_block(lines: list, lang_hint: str = "") -> Table:
    label = lang_hint.strip().upper() or "CODE"

    label_style = ParagraphStyle("code_label",
        fontName="Helvetica-Bold", fontSize=6.5,
        textColor=HexColor("#718096"), leading=10, alignment=TA_LEFT)
    code_style = ParagraphStyle("code_inner",
        fontName="Courier", fontSize=7.2,
        textColor=CODE_FG, leading=11)

    # One row per line so ReportLab can split large blocks across pages.
    rows = [[Paragraph(label, label_style)]]
    for line in lines:
        safe = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        # Preserve leading indentation using non-breaking spaces.
        stripped = safe.lstrip(" ")
        indent = len(safe) - len(stripped)
        if indent:
            safe = "&#160;" * indent + stripped
        rows.append([Paragraph(safe if safe.strip() else "&#160;", code_style)])

    table = Table(
        rows,
        colWidths=[CONTENT_W],
        splitByRow=True,
        style=[
            ("BACKGROUND",    (0, 0), (-1, -1), CODE_BG),
            ("BOX",           (0, 0), (-1, -1), 1,   CODE_BORDER),
            ("TOPPADDING",    (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("LEFTPADDING",   (0, 0), (-1, -1), 8),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
            ("TOPPADDING",    (0, 0), (-1, 0),  5),
            ("BOTTOMPADDING", (0, 0), (-1, 0),  5),
            ("LINEBELOW",     (0, 0), (-1, 0),  0.5, HexColor("#4A5568")),
        ],
    )
    return table


# ---------------------------------------------------------------------------
# Markdown → flowables
# ---------------------------------------------------------------------------

def parse_markdown(md_text: str, styles: dict,
                   skip_cover_title: str = "",
                   skip_cover_subtitle: str = "") -> list:
    flowables = []
    lines     = md_text.splitlines()
    i         = 0
    in_code   = False
    code_buf  = []
    lang_hint = ""

    _skip_h1  = skip_cover_title.strip().lower()
    _skip_bq  = skip_cover_subtitle.strip().lower()
    _bq_done  = False

    def flush_code():
        nonlocal code_buf, lang_hint
        if code_buf:
            flowables.append(_build_code_block(code_buf, lang_hint))
            flowables.append(Spacer(1, 6))
        code_buf  = []
        lang_hint = ""

    while i < len(lines):
        line = lines[i]

        fence = re.match(r"^```(\w*)", line.strip())
        if fence:
            if in_code:
                flush_code()
                in_code = False
            else:
                in_code   = True
                lang_hint = fence.group(1)
            i += 1
            continue

        if in_code:
            code_buf.append(line)
            i += 1
            continue

        if re.match(r"^-{3,}$", line.strip()):
            # Skip HR if the next non-blank line is a heading (heading has its own divider)
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and re.match(r"^#{1,3}\s+", lines[j].strip()):
                i += 1
                continue
            flowables.append(Spacer(1, 6))
            flowables.append(HRFlowable(width="100%", thickness=0.5,
                                        color=P_RULE, spaceAfter=6))
            i += 1
            continue

        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            level = len(m.group(1))
            raw   = m.group(2).strip()
            if level == 1 and raw.lower() == _skip_h1:
                i += 1
                continue
            if level == 2 and raw.lower() == "table of contents":
                i += 1
                while i < len(lines) and (
                    re.match(r"^\d+\.", lines[i].strip()) or not lines[i].strip()
                ):
                    i += 1
                continue

            text = _inline_md(raw)  # body headings: full badge colouring
            if level == 1:
                flowables.append(CondPageBreak(400))
                flowables.append(KeepTogether([
                    Spacer(1, 8),
                    Paragraph(text, styles["h1"]),
                    HRFlowable(width="100%", thickness=1.5, color=P_INDIGO, spaceAfter=4),
                ]))
            elif level == 2:
                flowables.append(CondPageBreak(280))
                flowables.append(KeepTogether([
                    Spacer(1, 6),
                    Paragraph(text, styles["h2"]),
                    HRFlowable(width="35%", thickness=0.8, color=P_INDIGO, spaceAfter=3),
                ]))
            else:
                flowables.append(CondPageBreak(200))
                flowables.append(KeepTogether([
                    Spacer(1, 4),
                    Paragraph(text, styles["h3"]),
                ]))
            i += 1
            continue

        if line.startswith(">"):
            raw_bq = line.lstrip("> ").strip()
            if not _bq_done and raw_bq.lower() == _skip_bq:
                _bq_done = True
                i += 1
                continue
            _bq_done = True
            text  = _inline_md(raw_bq)
            inner = Paragraph(text, styles["blockquote"])
            box   = Table(
                [[inner]],
                colWidths=[CONTENT_W],
                style=[
                    ("BACKGROUND",    (0, 0), (-1, -1), P_SLATE_LITE),
                    ("LEFTPADDING",   (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
                    ("TOPPADDING",    (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("LINEBEFORE",    (0, 0), (0, -1),  3, P_INDIGO),
                ],
            )
            flowables.append(box)
            flowables.append(Spacer(1, 4))
            i += 1
            continue

        if re.match(r"^[-*]\s+", line):
            text = _inline_md(re.sub(r'^[-*]\s+', '', line).strip())
            flowables.append(Paragraph(f"• {text}", styles["bullet"]))
            i += 1
            continue

        if re.match(r"^\d+\.\s+", line):
            text = _inline_md(re.sub(r"^\d+\.\s+", "", line).strip())
            flowables.append(Paragraph(f"• {text}", styles["bullet"]))
            i += 1
            continue

        if "|" in line and line.strip().startswith("|"):
            tbl_lines = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i])
                i += 1
            rows = _parse_md_table(tbl_lines)
            tbl  = _build_table(rows, styles)
            if tbl:
                flowables.append(tbl)
                flowables.append(Spacer(1, 8))
            continue

        if not line.strip():
            flowables.append(Spacer(1, 4))
            i += 1
            continue

        # Skip standalone italic-only lines used as document footers (e.g. _Confidential_)
        if re.match(r'^_[^_]+_\s*$', line.strip()):
            i += 1
            continue

        flowables.append(Paragraph(_inline_md(line.strip()), styles["body"]))
        i += 1

    flush_code()
    return flowables


# ---------------------------------------------------------------------------
# TOC page
# ---------------------------------------------------------------------------

def build_toc_page(doc: AttestationDoc, styles: dict) -> list:
    toc = doc.toc
    toc.dotsMinLevel = 0
    return [
        Paragraph("Table of Contents", styles["toc_title"]),
        HRFlowable(width="100%", thickness=1, color=P_INDIGO, spaceAfter=8),
        toc,
        PageBreak(),
    ]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def convert(input_md: str, output_pdf: str):
    md_path  = Path(input_md)
    pdf_path = Path(output_pdf)

    if not md_path.exists():
        sys.exit(f"Error: input file not found: {md_path}")

    md_text = md_path.read_text(encoding="utf-8")
    styles  = build_styles()
    doc     = build_doc(str(pdf_path))

    title_m    = re.search(r"^#\s+(.+)$",  md_text, re.MULTILINE)
    sub_m      = re.search(r"^>\s+(.+)$",  md_text, re.MULTILINE)
    cover_title    = title_m.group(1).strip() if title_m else "Attestation Pack"
    cover_subtitle = sub_m.group(1).strip()   if sub_m  else "Data Engineering — Lineage Intelligence"

    story = []
    story.append(CoverBanner(cover_title, cover_subtitle, CONTENT_W))
    story.append(Spacer(1, 14))
    story += build_toc_page(doc, styles)
    story += parse_markdown(
        md_text, styles,
        skip_cover_title=cover_title,
        skip_cover_subtitle=cover_subtitle,
    )
    story.append(Spacer(1, 16))
    story.append(HRFlowable(width="100%", thickness=0.5, color=P_RULE))
    story.append(Spacer(1, 6))
    story.append(Paragraph("Attestation Pack — Confidential", styles["confidential"]))

    doc.multiBuild(story)
    print(f"PDF saved → {pdf_path.resolve()}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Convert Attestation_Pack.md to a styled PDF."
    )
    parser.add_argument("--input",  default="Attestation_Pack.md")
    parser.add_argument("--output", default="Attestation_Pack.pdf")
    args = parser.parse_args()
    convert(args.input, args.output)

