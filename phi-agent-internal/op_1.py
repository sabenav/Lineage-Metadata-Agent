"""
lineage_opt1.py  —  Critical Chains as horizontal flow diagrams
================================================================
Drop-in replacement for parse_markdown that intercepts CC-* lines
and renders each chain as a row of coloured pill nodes connected
by arrows, instead of plain text.

Usage (standalone):
    python lineage_opt1.py
    python lineage_opt1.py --input Attestation_Pack.md --output out_opt1.pdf

How it works:
  - parse_markdown detects lines matching  **CC-NN**: `...nodes...`
  - Extracts node list by splitting on  →
  - Passes them to ChainFlowDiagram, a custom Flowable
  - ChainFlowDiagram.draw() computes layout and paints boxes + arrows
    using ReportLab's canvas API directly (no Table nesting)
  - The blockquote line that follows is rendered normally as a caption

Layer colouring  (matched on dataset name):
  raw_layer    →  coral  (#D85A30 fill, #FAECE7 bg)
  silver_layer →  teal   (#0F6E56 fill, #E1F5EE bg)
  gold_layer   →  indigo (#3D52A0 fill, #EEEDFE bg)
  unknown      →  slate  (#4A5568 fill, #EDF2F7 bg)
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
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Flowable, Frame, HRFlowable,
    KeepTogether, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.lib.colors import HexColor

# ── reuse all palette / style / doc helpers from md_to_pdf ──────────────────
# (copy-free: we import the shared module if available, else inline what we need)
try:
    from md_to_pdf import (
        P_NAVY, P_INDIGO, P_SLATE, P_SLATE_MID, P_SLATE_LITE, P_WHITE, P_RULE,
        CODE_BG, CODE_FG, CODE_BORDER, GCP_FG,
        B_HIGH_FG, B_HIGH_BG, B_MED_FG, B_MED_BG, B_LOW_FG, B_LOW_BG,
        B_DEF_FG, B_DEF_BG, SEV_MAP,
        PAGE_W, PAGE_H, MARGIN, CONTENT_W,
        CoverBanner, AttestationDoc,
        build_styles, build_doc, build_toc_page,
        _inline_md, _build_table, _parse_md_table, _build_code_block,
        _severity_for_cell, _badge_strip_for_table,
        _header_footer,
    )
    _SHARED = True
except ImportError:
    _SHARED = False
    # ── inline palette (identical values) ───────────────────────────────────
    P_NAVY       = HexColor("#1B2A4A")
    P_INDIGO     = HexColor("#3D52A0")
    P_SLATE      = HexColor("#4A5568")
    P_SLATE_MID  = HexColor("#718096")
    P_SLATE_LITE = HexColor("#EDF2F7")
    P_WHITE      = colors.white
    P_RULE       = HexColor("#CBD5E0")
    CODE_BG      = HexColor("#1A202C")
    CODE_FG      = HexColor("#E2E8F0")
    CODE_BORDER  = HexColor("#2D3748")
    GCP_FG       = HexColor("#2B6CB0")
    PAGE_W, PAGE_H = A4
    MARGIN     = 2.0 * cm
    CONTENT_W  = PAGE_W - 2 * MARGIN


# ── layer colour map ─────────────────────────────────────────────────────────
# Each entry: (label, text_color, fill_color, badge_fill)
_LAYER = {
    # Generic medallion names
    "raw_layer":      ("RAW",       HexColor("#712B13"), HexColor("#FAECE7"), HexColor("#F0997B")),
    "silver_layer":   ("SILVER",    HexColor("#085041"), HexColor("#E1F5EE"), HexColor("#5DCAA5")),
    "gold_layer":     ("GOLD",      HexColor("#26215C"), HexColor("#EEEDFE"), HexColor("#AFA9EC")),
    # Project-specific layer names
    "landing_layer":  ("LAND",      HexColor("#712B13"), HexColor("#FAECE7"), HexColor("#F0997B")),
    "trusted_layer":  ("TRUSTED",   HexColor("#085041"), HexColor("#E1F5EE"), HexColor("#5DCAA5")),
    "analytics_layer":("ANALYTICS", HexColor("#26215C"), HexColor("#EEEDFE"), HexColor("#AFA9EC")),
    "bronze":         ("BRONZE",    HexColor("#712B13"), HexColor("#FAECE7"), HexColor("#F0997B")),
    "silver":         ("SILVER",    HexColor("#085041"), HexColor("#E1F5EE"), HexColor("#5DCAA5")),
    "gold":           ("GOLD",      HexColor("#26215C"), HexColor("#EEEDFE"), HexColor("#AFA9EC")),
}
_DEFAULT_LAYER = ("NODE", HexColor("#444441"), HexColor("#F1EFE8"), HexColor("#B4B2A9"))


def _layer_for(fqn: str):
    """Return (label, text, fill, badge_fill) for a bigquery:project.dataset.table string."""
    for key, val in _LAYER.items():
        if key in fqn:
            return val
    return _DEFAULT_LAYER


def _short_name(fqn: str) -> tuple[str, str]:
    """
    Split 'bigquery:project.dataset.table' into (dataset, table).
    Falls back gracefully for non-standard strings.
    """
    clean = re.sub(r"^bigquery:[^.]+\.", "", fqn.strip())
    parts = clean.split(".", 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return "", clean


# ── Flowable ─────────────────────────────────────────────────────────────────

class ChainFlowDiagram(Flowable):
    """
    Renders one critical chain as node-arrow rows.
    Chains with > 4 nodes automatically wrap onto two rows with a return connector.

    nodes   : list of fully-qualified node strings (already split on →)
    label   : chain identifier, e.g. "CC-01"
    width   : available width (CONTENT_W)
    """

    # layout constants
    NODE_H      = 58          # node box height
    BADGE_H     = 15          # layer badge pill height inside box
    PADDING_X   = 6           # horizontal text padding inside box (tight for narrow nodes)
    PADDING_Y   = 9           # vertical padding inside box
    ARROW_W     = 22          # default inter-node arrow gap
    ROW_GAP     = 22          # vertical gap between two rows
    LABEL_W     = 42          # width of "CC-01" label
    LABEL_GAP   = 8
    CONN_MARGIN = 14          # extra right margin reserved for the return connector
    FONT_BADGE  = 7.5
    FONT_TABLE  = 9
    FONT_DS     = 7.5
    FONT_LABEL  = 8.5
    MIN_NODE_W  = 52

    def __init__(self, nodes: list, label: str, width: float):
        super().__init__()
        self.nodes  = nodes
        self.label  = label
        self.width  = width
        self._compute_layout()

    def _compute_layout(self):
        n = len(self.nodes)
        self._two_rows = n > 4
        if self._two_rows:
            self._n_row1 = (n + 1) // 2   # ceil — row 1 gets the extra node if odd
            self._n_row2 = n - self._n_row1
        else:
            self._n_row1 = n
            self._n_row2 = 0

        usable = self.width - self.LABEL_W - self.LABEL_GAP
        if self._two_rows:
            usable -= self.CONN_MARGIN  # reserve right margin for the return connector

        n1 = self._n_row1
        arrow_w = self.ARROW_W
        while n1 > 1 and arrow_w >= 8:
            node_total = usable - arrow_w * (n1 - 1)
            if node_total / n1 >= self.MIN_NODE_W:
                break
            arrow_w -= 2
        node_total  = usable - arrow_w * (n1 - 1)
        self.node_w = max(node_total / n1, 45)
        self._arrow_w = arrow_w
        self.height = (2 * self.NODE_H + self.ROW_GAP + 4) if self._two_rows else (self.NODE_H + 4)

    @staticmethod
    def _fit_mid_text(text: str, font_name: str, start_size: float,
                      min_size: float, max_width: float) -> tuple[float, str]:
        """Shrink font first; if still too wide, apply middle truncation."""
        size = start_size
        while size > min_size and stringWidth(text, font_name, size) > max_width:
            size -= 0.3
        if stringWidth(text, font_name, size) <= max_width:
            return size, text
        ell = "…"
        for total in range(len(text) - 1, 0, -1):
            k = max(1, (total * 6) // 10)
            m = total - k
            cand = text[:k] + ell + (text[-m:] if m > 0 else "")
            if stringWidth(cand, font_name, size) <= max_width:
                return size, cand
        return size, ell

    def _draw_node(self, c, x: float, y0: float, fqn: str) -> None:
        lbl, txt_col, fill_col, badge_col = _layer_for(fqn)
        dataset, table = _short_name(fqn)
        nw  = self.node_w

        c.saveState()
        c.setFillColor(fill_col)
        c.setStrokeColor(badge_col)
        c.setLineWidth(0.6)
        c.roundRect(x, y0, nw, self.NODE_H, 5, fill=1, stroke=1)

        row_badge = y0 + self.NODE_H - self.PADDING_Y - self.BADGE_H
        row_ds    = y0 + self.NODE_H - self.PADDING_Y - self.BADGE_H - self.FONT_DS - 4
        row_table = y0 + self.PADDING_Y + 1

        # Badge pill — centered
        badge_w = stringWidth(lbl, "Helvetica-Bold", self.FONT_BADGE) + 14
        bx      = x + (nw - badge_w) / 2
        c.setFillColor(badge_col)
        c.setLineWidth(0)
        c.roundRect(bx, row_badge, badge_w, self.BADGE_H, self.BADGE_H / 2, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", self.FONT_BADGE)
        c.setFillColor(txt_col)
        c.drawCentredString(bx + badge_w / 2, row_badge + 4, lbl)

        inner_w = nw - 2 * self.PADDING_X
        cx      = x + nw / 2

        # Dataset row — font shrinks then middle-truncates
        if dataset:
            c.setFillColor(txt_col)
            ds_size, ds_text = self._fit_mid_text(
                dataset, "Helvetica", self.FONT_DS, 5.0, inner_w)
            c.setFont("Helvetica", ds_size)
            c.drawCentredString(cx, row_ds, ds_text)

        # Table row — font shrinks then middle-truncates
        tbl_size, tbl_text = self._fit_mid_text(
            table, "Helvetica-Bold", self.FONT_TABLE, 5.0, inner_w)
        c.setFont("Helvetica-Bold", tbl_size)
        c.setFillColor(txt_col)
        c.drawCentredString(cx, row_table, tbl_text)

        c.restoreState()

    def _draw_h_arrow(self, c, x: float, yc: float) -> None:
        """Draw a right-pointing arrow in the gap after the node at x."""
        ax1 = x + self.node_w + 1
        ax2 = x + self.node_w + self._arrow_w - 1
        c.saveState()
        c.setStrokeColor(P_SLATE_MID)
        c.setLineWidth(0.8)
        c.line(ax1, yc, ax2 - 5, yc)
        c.setFillColor(P_SLATE_MID)
        p = c.beginPath()
        p.moveTo(ax2,     yc)
        p.lineTo(ax2 - 5, yc + 3)
        p.lineTo(ax2 - 5, yc - 3)
        p.close()
        c.drawPath(p, fill=1, stroke=0)
        c.restoreState()

    def _draw_return_connector(self, c, x_end: float, yc_top: float, yc_bot: float) -> None:
        """
        Return connector routed through the ROW_GAP between rows so it is never
        covered by row-2 nodes.  x_end = right edge of last node in row 1.
        Path: right → down into gap → left → drop into top of node 5 (↓ arrowhead).
        Draw this AFTER row-2 nodes so the arrowhead sits on top of node 5.
        """
        x_r        = x_end + self.CONN_MARGIN - 2
        y_row2_top = yc_bot + self.NODE_H / 2             # top edge of row-2 nodes
        y_gap      = y_row2_top + self.ROW_GAP * 0.55     # ~midpoint of the gap
        cx5        = self.LABEL_W + self.LABEL_GAP + self.node_w / 2  # centre-x of node 5
        AH         = 5

        c.saveState()
        c.setStrokeColor(P_SLATE_MID)
        c.setLineWidth(0.8)
        p = c.beginPath()
        p.moveTo(x_end + 1, yc_top)           # right edge of last row-1 node
        p.lineTo(x_r, yc_top)                  # go right
        p.lineTo(x_r, y_gap)                    # drop into gap
        p.lineTo(cx5, y_gap)                    # traverse gap leftward to above node 5
        p.lineTo(cx5, y_row2_top + AH + 1)     # short drop to just above node-5 top
        c.drawPath(p, fill=0, stroke=1)
        # Downward arrowhead entering node 5 from above
        c.setFillColor(P_SLATE_MID)
        p2 = c.beginPath()
        p2.moveTo(cx5 - 3, y_row2_top + AH + 1)
        p2.lineTo(cx5 + 3, y_row2_top + AH + 1)
        p2.lineTo(cx5,     y_row2_top)
        p2.close()
        c.drawPath(p2, fill=1, stroke=0)
        c.restoreState()

    def wrap(self, availW, availH):
        return self.width, self.height

    def draw(self):
        c = self.canv

        if self._two_rows:
            y0_r1 = 2 + self.NODE_H + self.ROW_GAP
            y0_r2 = 2
        else:
            y0_r1 = 2
            y0_r2 = None

        yc_r1 = y0_r1 + self.NODE_H / 2

        # CC-xx label aligned to row 1
        c.saveState()
        c.setFont("Helvetica-Bold", self.FONT_LABEL)
        c.setFillColor(P_SLATE_MID)
        c.drawString(0, yc_r1 - self.FONT_LABEL / 2, self.label)
        c.restoreState()

        # ── Row 1 ────────────────────────────────────────────────────────────
        x = self.LABEL_W + self.LABEL_GAP
        for i in range(self._n_row1):
            self._draw_node(c, x, y0_r1, self.nodes[i])
            if i < self._n_row1 - 1:
                self._draw_h_arrow(c, x, yc_r1)
            x += self.node_w + self._arrow_w
        x -= self._arrow_w   # x = right edge of last node in row 1

        # ── Row 2 then return connector (connector drawn last so arrowhead is on top) ──
        if self._two_rows:
            yc_r2 = y0_r2 + self.NODE_H / 2
            x2 = self.LABEL_W + self.LABEL_GAP
            for i in range(self._n_row2):
                node_idx = self._n_row1 + i
                self._draw_node(c, x2, y0_r2, self.nodes[node_idx])
                if i < self._n_row2 - 1:
                    self._draw_h_arrow(c, x2, yc_r2)
                x2 += self.node_w + self._arrow_w
            self._draw_return_connector(c, x, yc_r1, yc_r2)


# ── chain parser ─────────────────────────────────────────────────────────────

_CC_LINE = re.compile(
    r"^\*\*(?P<id>[\w-]+)\*\*\s*:\s*`(?P<chain>[^`]+)`\s*$"
)


def _parse_chain_line(line: str):
    """
    If the line is a CC-* definition, return (label, [node, ...]).
    Otherwise return None.
    """
    m = _CC_LINE.match(line.strip())
    if not m:
        return None
    label = m.group("id")
    raw   = m.group("chain")
    nodes = [n.strip() for n in raw.split("→") if n.strip()]
    return label, nodes


# ── parse_markdown (overrides the one in md_to_pdf) ──────────────────────────

def parse_markdown(md_text: str, styles: dict,
                   skip_cover_title: str = "",
                   skip_cover_subtitle: str = "") -> list:
    """
    Full markdown parser with Critical Chain lines replaced by
    ChainFlowDiagram flowables (Option 1 — horizontal flow).
    """
    from md_to_pdf import (
        _inline_md, _build_table, _parse_md_table,
        _build_code_block, P_RULE, P_INDIGO, P_SLATE_LITE,
    )

    flowables = []
    lines     = md_text.splitlines()
    i         = 0
    in_code   = False
    code_buf  = []
    lang_hint = ""

    _skip_h1  = skip_cover_title.strip().lower()
    _skip_bq  = skip_cover_subtitle.strip().lower()
    _bq_done  = False

    def _next_is_code_fence(at: int) -> bool:
        """Return True if the next non-blank line after `at` is a code fence."""
        j = at + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        return j < len(lines) and lines[j].strip().startswith("```")

    def flush_code():
        nonlocal code_buf, lang_hint
        if code_buf:
            flowables.append(_build_code_block(code_buf, lang_hint))
            flowables.append(Spacer(1, 6))
        code_buf  = []
        lang_hint = ""

    while i < len(lines):
        line = lines[i]

        # ── code fence ───────────────────────────────────────────────────────
        fence = re.match(r"^```(\w*)", line.strip())
        if fence:
            if in_code:
                flush_code(); in_code = False
            else:
                in_code = True; lang_hint = fence.group(1)
            i += 1; continue

        if in_code:
            code_buf.append(line); i += 1; continue

        # ── CC-* chain line ──────────────────────────────────────────────────
        chain = _parse_chain_line(line)
        if chain:
            label, nodes = chain
            flowables.append(Spacer(1, 4))
            flowables.append(ChainFlowDiagram(nodes, label, CONTENT_W))
            # consume optional blank line + blockquote caption
            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1
            if i < len(lines) and lines[i].strip().startswith(">"):
                caption = lines[i].lstrip("> ").strip()
                cap_style = ParagraphStyle(
                    "chain_caption",
                    fontName="Helvetica-Oblique", fontSize=8,
                    textColor=P_SLATE_MID, leading=12,
                    leftIndent=CONTENT_W * 0.0,
                )
                flowables.append(Spacer(1, 3))
                flowables.append(Paragraph(caption, cap_style))
                i += 1
            # text representation of the chain below the diagram
            short_nodes = [
                ".".join(filter(None, _short_name(n))) or n
                for n in nodes
            ]
            chain_text = " -> ".join(short_nodes)
            text_style = ParagraphStyle(
                "chain_text",
                fontName="Helvetica", fontSize=7.5,
                textColor=P_SLATE, leading=11,
            )
            flowables.append(Spacer(1, 4))
            flowables.append(Paragraph(f"<b>{label}:</b> {chain_text}", text_style))
            flowables.append(Spacer(1, 8))
            continue

        # ── horizontal rule ──────────────────────────────────────────────────
        if re.match(r"^-{3,}$", line.strip()):
            # Skip HR if followed by a heading — heading already has its own divider
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and re.match(r"^#{1,3}\s+", lines[j].strip()):
                i += 1; continue
            flowables.append(Spacer(1, 6))
            flowables.append(HRFlowable(width="100%", thickness=0.5,
                                        color=P_RULE, spaceAfter=6))
            i += 1; continue

        # ── headings ─────────────────────────────────────────────────────────
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            level = len(m.group(1))
            raw   = m.group(2).strip()
            if level == 1 and raw.lower() == _skip_h1:
                i += 1; continue
            if level == 2 and raw.lower() == "table of contents":
                i += 1
                while i < len(lines) and (
                    re.match(r"^\d+\.", lines[i].strip()) or not lines[i].strip()
                ):
                    i += 1
                continue
            text = _inline_md(raw)
            code_follows = _next_is_code_fence(i)
            if level == 1:
                flowables.append(CondPageBreak(450 if code_follows else 400))
                flowables.append(KeepTogether([
                    Spacer(1, 8),
                    Paragraph(text, styles["h1"]),
                    HRFlowable(width="100%", thickness=1.5, color=P_INDIGO, spaceAfter=4),
                ]))
            elif level == 2:
                flowables.append(CondPageBreak(320 if code_follows else 280))
                flowables.append(KeepTogether([
                    Spacer(1, 6),
                    Paragraph(text, styles["h2"]),
                    HRFlowable(width="35%", thickness=0.8, color=P_INDIGO, spaceAfter=3),
                ]))
            else:
                flowables.append(CondPageBreak(220 if code_follows else 200))
                flowables.append(KeepTogether([
                    Spacer(1, 4),
                    Paragraph(text, styles["h3"]),
                ]))
            i += 1; continue

        # ── blockquote ───────────────────────────────────────────────────────
        if line.startswith(">"):
            raw_bq = line.lstrip("> ").strip()
            if not _bq_done and raw_bq.lower() == _skip_bq:
                _bq_done = True; i += 1; continue
            _bq_done = True
            text  = _inline_md(raw_bq)
            inner = Paragraph(text, styles["blockquote"])
            box   = Table([[inner]], colWidths=[CONTENT_W], style=[
                ("BACKGROUND",    (0,0),(-1,-1), P_SLATE_LITE),
                ("LEFTPADDING",   (0,0),(-1,-1), 12),
                ("RIGHTPADDING",  (0,0),(-1,-1), 8),
                ("TOPPADDING",    (0,0),(-1,-1), 6),
                ("BOTTOMPADDING", (0,0),(-1,-1), 6),
                ("LINEBEFORE",    (0,0),(0,-1),  3, P_INDIGO),
            ])
            flowables.append(box); flowables.append(Spacer(1, 4))
            i += 1; continue

        # ── bullet list ──────────────────────────────────────────────────────
        if re.match(r"^[-*]\s+", line):
            text = _inline_md(re.sub(r'^[-*]\s+', '', line).strip())
            flowables.append(Paragraph(f"• {text}", styles["bullet"]))
            i += 1; continue

        # ── numbered list ────────────────────────────────────────────────────
        if re.match(r"^\d+\.\s+", line):
            text = _inline_md(re.sub(r"^\d+\.\s+", "", line).strip())
            flowables.append(Paragraph(f"• {text}", styles["bullet"]))
            i += 1; continue

        # ── markdown table ───────────────────────────────────────────────────
        if "|" in line and line.strip().startswith("|"):
            tbl_lines = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i]); i += 1
            rows = _parse_md_table(tbl_lines)
            tbl  = _build_table(rows, styles)
            if tbl:
                flowables.append(tbl); flowables.append(Spacer(1, 8))
            continue

        # ── blank line ───────────────────────────────────────────────────────
        if not line.strip():
            flowables.append(Spacer(1, 4)); i += 1; continue

        # Skip standalone italic-only lines (document footer signatures)
        if re.match(r'^_[^_]+_\s*$', line.strip()):
            i += 1; continue

        # ── plain paragraph ──────────────────────────────────────────────────
        flowables.append(Paragraph(_inline_md(line.strip()), styles["body"]))
        i += 1

    flush_code()
    return flowables


# ── entry point ───────────────────────────────────────────────────────────────

def convert(input_md: str, output_pdf: str):
    from md_to_pdf import build_styles, build_doc, build_toc_page, CoverBanner

    md_path  = Path(input_md)
    pdf_path = Path(output_pdf)
    if not md_path.exists():
        sys.exit(f"Error: input file not found: {md_path}")

    md_text = md_path.read_text(encoding="utf-8")
    styles  = build_styles()
    doc     = build_doc(str(pdf_path))

    title_m = re.search(r"^#\s+(.+)$", md_text, re.MULTILINE)
    sub_m   = re.search(r"^>\s+(.+)$", md_text, re.MULTILINE)
    cover_title    = title_m.group(1).strip() if title_m else "Attestation Pack"
    cover_subtitle = sub_m.group(1).strip()   if sub_m  else "Data Engineering — Lineage Intelligence"

    story = []
    story.append(CoverBanner(cover_title, cover_subtitle, CONTENT_W))
    story.append(Spacer(1, 14))
    story += build_toc_page(doc, styles)
    story += parse_markdown(md_text, styles,
                            skip_cover_title=cover_title,
                            skip_cover_subtitle=cover_subtitle)
    story.append(Spacer(1, 16))
    from md_to_pdf import P_RULE
    story.append(HRFlowable(width="100%", thickness=0.5, color=P_RULE))
    story.append(Spacer(1, 6))
    story.append(Paragraph("Attestation Pack — Confidential", styles["confidential"]))

    doc.multiBuild(story)
    print(f"PDF saved: {pdf_path.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Attestation Pack PDF — Option 1: horizontal flow chains."
    )
    parser.add_argument("--input",  default="Attestation_Pack.md")
    parser.add_argument("--output", default="Attestation_Pack_opt1.pdf")
    args = parser.parse_args()
    convert(args.input, args.output)

