#!/usr/bin/env python3
"""Generate a Journal TOC Share PPTX from a 3-slide master template (cover, featured, other list)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ppt_helper as ph  # noqa: E402


def fetch_bytes(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def remove_shape_by_text(slide, needle: str) -> tuple[float, float, float, float] | None:
    for sh in list(slide.shapes):
        if sh.has_text_frame and needle in sh.text_frame.text:
            box = (sh.left.inches, sh.top.inches, sh.width.inches, sh.height.inches)
            sp = sh._element
            sp.getparent().remove(sp)
            return box
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate Journal TOC PPTX from a 3-slide master template")
    ap.add_argument("--input", default="", help="Local JSON file (articles list or data.json payload)")
    ap.add_argument("--url", default="", help="Remote data.json URL if --input is omitted")
    ap.add_argument("--template", default=ph.TOC_TEMPLATE_BASE, help="3-slide TOC master .pptx path")
    ap.add_argument("--journal", default="", help="Optional journal_key filter (e.g. NComms, WR, CEJ)")
    ap.add_argument("--journal-title", default="", help="Display journal title on cover slide")
    ap.add_argument("--period", default="", help="Issue period string, e.g. （2026 年 11 月）")
    ap.add_argument("--presenter", default=os.environ.get("WORKBENCH_AUTHOR", "Presenter"))
    ap.add_argument("--date", default=dt.date.today().strftime("%Y 年 %m 月 %d 日"))
    ap.add_argument("--cover", default="", help="Optional journal cover image file path")
    ap.add_argument("--featured", type=int, default=8, help="Max detailed P2-style slides")
    ap.add_argument("--max-other", type=int, default=18, help="Max articles in 其他文献 list")
    ap.add_argument("--out", required=True, help="Output .pptx path")
    args = ap.parse_args()

    if args.input:
        raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    elif args.url:
        raw = json.loads(fetch_bytes(args.url).decode("utf-8"))
    else:
        raise SystemExit("Provide either --input or --url")

    articles = raw["articles"] if isinstance(raw, dict) and "articles" in raw else raw
    if args.journal:
        articles = [a for a in articles if a.get("journal_key", "").lower() == args.journal.lower()]
    if not articles:
        raise SystemExit("No matching articles found.")

    jtitle = args.journal_title or articles[0].get("journal_name") or articles[0].get("journal_short") or "Journal TOC"
    period_str = args.period or dt.date.today().strftime("（%Y 年 %m 月）")
    base_url = args.url.rsplit("/", 1)[0] + "/" if args.url else ""

    prs = Presentation(args.template)
    sl_cover = prs.slides[0]
    for sh in sl_cover.shapes:
        if sh.name == "文本框 4" and sh.has_text_frame:
            tf = sh.text_frame
            tf.clear()
            p0 = tf.paragraphs[0]; p0.alignment = PP_ALIGN.CENTER
            ph.add_run(p0, "期刊交流", size=28, bold=True, color=ph.C_DARK)
            p1 = tf.add_paragraph(); p1.alignment = PP_ALIGN.CENTER
            ph.add_run(p1, jtitle, size=34 if len(jtitle) < 24 else 28, bold=True, color=RGBColor(0x00, 0x00, 0xCC))
            p2 = tf.add_paragraph(); p2.alignment = PP_ALIGN.CENTER
            ph.add_run(p2, period_str, size=28, bold=True, color=ph.C_DARK)
        elif sh.name == "文本框 2" and sh.has_text_frame:
            tf = sh.text_frame
            tf.clear()
            p0 = tf.paragraphs[0]; p0.alignment = PP_ALIGN.CENTER
            ph.add_run(p0, f"汇报人：{args.presenter}", size=24, bold=True, color=ph.C_DARK)
            p1 = tf.add_paragraph(); p1.alignment = PP_ALIGN.CENTER
            ph.add_run(p1, args.date, size=24, bold=True, color=ph.C_DARK)

    if args.cover and Path(args.cover).is_file():
        box = remove_shape_by_text(sl_cover, "当期期刊封面图片占位区")
        if box:
            ph.add_fitted_pic(sl_cover, args.cover, *box)

    # Sort with figured/starred articles first for featured pages
    ordered = sorted(articles, key=lambda a: (0 if a.get("fig") else 1, -(a.get("score") or 0)))
    feat = ordered[: max(0, args.featured)]
    rest = ordered[len(feat) : len(feat) + max(0, args.max_other)]

    toc_layout = prs.slide_layouts[12]

    # Clear template example slides BEFORE adding native generated slides
    ph.delete_slide(prs, 2)
    ph.delete_slide(prs, 1)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_p = Path(tmpdir)
        for idx, art in enumerate(feat, 1):
            sl = prs.slides.add_slide(toc_layout)
            for sh in sl.placeholders:
                if sh.placeholder_format.idx == 10 and sh.has_text_frame:
                    tf = sh.text_frame; tf.clear()
                    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
                    ph.add_run(p, str(idx), size=20, bold=True, color=ph.C_DARK)
            z = art.get("zh") or {}
            g = art.get("glance") or {}
            bg_txt = re.sub(r"^(?:摘要|Abstract)[:：\s]*", "", (z.get("problem") or g.get("problem") or "").strip())
            body_txt = re.sub(
                r"^(?:摘要|Abstract)[:：\s]*",
                "",
                (" ".join(x for x in (z.get("method"), z.get("result")) if x) or z.get("abstract") or (art.get("abstract") or "")[:360]).strip(),
            )

            # Layout coordinates calibrated to 16:9 slide frame
            tb_en = sl.shapes.add_textbox(Inches(0.55), Inches(0.72), Inches(12.25), Inches(0.77))
            tb_en.text_frame.word_wrap = True
            ph.add_run(tb_en.text_frame.paragraphs[0], art.get("title", ""), size=18 if len(art.get("title", "")) > 95 else 20, bold=True, color=ph.C_DARK)

            tb_zh = sl.shapes.add_textbox(Inches(0.55), Inches(1.34), Inches(12.25), Inches(0.44))
            tb_zh.text_frame.word_wrap = True
            ph.add_run(tb_zh.text_frame.paragraphs[0], z.get("title") or "（待补中文译名）", size=19, bold=True, color=RGBColor(0xFF, 0x00, 0x00))

            tb_au = sl.shapes.add_textbox(Inches(0.55), Inches(1.76), Inches(12.20), Inches(0.32))
            tb_au.text_frame.word_wrap = True
            ph.add_run(tb_au.text_frame.paragraphs[0], art.get("authors") or "", size=13.5, color=ph.C_DARK)

            fig_rel = art.get("fig") or ""
            fig_local = None
            if fig_rel:
                if Path(fig_rel).is_file():
                    fig_local = Path(fig_rel)
                elif base_url:
                    try:
                        fig_url = urllib.parse.urljoin(base_url, fig_rel)
                        ext = Path(urllib.parse.urlparse(fig_url).path).suffix or ".jpg"
                        fp = tmp_p / f"fig_{idx}{ext}"
                        fp.write_bytes(fetch_bytes(fig_url))
                        fig_local = fp
                    except Exception:
                        fig_local = None
            has_fig = fig_local is not None and fig_local.is_file()
            if has_fig:
                ph.add_fitted_pic(sl, str(fig_local), 0.45, 2.12, 12.40, 2.42)

            body_top = 4.60 if has_fig else 2.25
            body_h = 2.65 if has_fig else 4.90
            tb_body = sl.shapes.add_textbox(Inches(0.30), Inches(body_top), Inches(12.70), Inches(body_h))
            tb_body.text_frame.word_wrap = True
            p0 = tb_body.text_frame.paragraphs[0]; p0.alignment = PP_ALIGN.JUSTIFY
            ph.add_run(p0, "研究背景：", size=15, bold=True, color=ph.C_DARK)
            ph.add_run(p0, bg_txt or "见正文摘要。", size=15, color=ph.C_DARK)
            p1 = tb_body.text_frame.add_paragraph(); p1.alignment = PP_ALIGN.JUSTIFY
            ph.add_run(p1, "研究内容：", size=15, bold=True, color=ph.C_DARK)
            ph.add_run(p1, body_txt or "见正文摘要。", size=15, color=ph.C_DARK)

        # Render rest in chunks of 6 per slide matching P16 layout
        chunk_size = 6
        start_no = 1
        for i in range(0, len(rest), chunk_size):
            batch = rest[i : i + chunk_size]
            sl = prs.slides.add_slide(toc_layout)
            for sh in sl.placeholders:
                if sh.placeholder_format.idx == 10 and sh.has_text_frame:
                    tf = sh.text_frame; tf.clear()
                    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
                    ph.add_run(p, "其他文献", size=20, bold=True, color=ph.C_DARK)
            tb_list = sl.shapes.add_textbox(Inches(0.30), Inches(0.82), Inches(12.75), Inches(6.16))
            tb_list.text_frame.word_wrap = True
            for k, art in enumerate(batch):
                no = start_no + i + k
                z = art.get("zh") or {}
                p_en = tb_list.text_frame.paragraphs[0] if k == 0 else tb_list.text_frame.add_paragraph()
                ph.add_run(p_en, f"{no}、{art.get('title', '')}", size=14, bold=True, color=ph.C_DARK)
                if z.get("title"):
                    p_zh = tb_list.text_frame.add_paragraph()
                    ph.add_run(p_zh, z["title"], size=14, bold=True, color=RGBColor(0xFF, 0x00, 0x00))

    ph.finalize_and_save(prs, args.out, include_last_page_num=True)
    print(f"Generated {len(prs.slides)} slides ({len(feat)} featured, {len(rest)} listed) -> {args.out}")


if __name__ == "__main__":
    main()
