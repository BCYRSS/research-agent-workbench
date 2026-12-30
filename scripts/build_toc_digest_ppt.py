#!/usr/bin/env python3
"""Build a Journal TOC Share PPTX strictly from toc_digest_template.pptx."""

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
from pptx.util import Inches, Pt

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
    ap = argparse.ArgumentParser(description="Generate Journal TOC PPTX using faithful SUT EnvChem template")
    ap.add_argument("--input", default="", help="Local JSON file (articles list or data.json payload)")
    ap.add_argument("--url", default="", help="Remote data.json URL if --input is omitted")
    ap.add_argument("--journal", default="", help="Optional journal_key filter (e.g. NComms, WR, CEJ)")
    ap.add_argument("--journal-title", default="", help="Display journal title on cover slide")
    ap.add_argument("--period", default="", help="Issue period string, e.g. （2026 年 11 月）")
    ap.add_argument("--presenter", default="白 云 杉")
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

    prs = Presentation(ph.TOC_TEMPLATE_BASE)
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
            ph.add_fitted_pic(sl_cover, args.cover, 8.48, 1.66, 4.15, 4.84)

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

            en_title = art.get("title", "")
            en_len = len(en_title)
            en_size = 18.5 if en_len <= 82 else (17.0 if en_len <= 135 else 15.8)
            is_two_line_en = en_len > 82
            is_three_line_en = en_len > 215

            tb_en = sl.shapes.add_textbox(Inches(0.55), Inches(0.68), Inches(12.25), Inches(0.82))
            tb_en.text_frame.word_wrap = True
            ph.add_run(tb_en.text_frame.paragraphs[0], en_title, size=en_size, bold=True, color=ph.C_DARK)

            zh_title = z.get("title") or "（待补中文译名）"
            zh_top = 1.46 if is_three_line_en else (1.33 if is_two_line_en else 1.07)
            zh_len = len(zh_title)
            zh_size = 17.5 if zh_len <= 34 else (15.8 if zh_len <= 42 else 14.2)
            is_two_line_zh = zh_len > 48
            tb_zh = sl.shapes.add_textbox(Inches(0.55), Inches(zh_top), Inches(12.25), Inches(0.58 if is_two_line_zh else 0.42))
            tb_zh.text_frame.word_wrap = True
            ph.add_run(tb_zh.text_frame.paragraphs[0], zh_title, size=zh_size, bold=True, color=RGBColor(0xFF, 0x00, 0x00))

            au_top = zh_top + (0.62 if is_two_line_zh else 0.38)
            tb_au = sl.shapes.add_textbox(Inches(0.55), Inches(au_top), Inches(12.20), Inches(0.30))
            tb_au.text_frame.word_wrap = True
            ph.add_run(tb_au.text_frame.paragraphs[0], art.get("authors") or "", size=13.0, color=ph.C_GRAY)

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
            bg_out = bg_txt or "见正文摘要。"
            content_out = body_txt or "见正文摘要。"
            txt_len = len(bg_out) + len(content_out)
            body_size = 14.5 if txt_len < 360 else 13.8
            body_est = 2.22 if txt_len >= 390 else (2.00 if txt_len >= 340 else (1.82 if txt_len >= 290 else 1.64))
            fig_top = au_top + 0.32
            fig_max_h = min(3.15, max(2.45, 6.84 - body_est - 0.10 - fig_top))
            if has_fig:
                ph.add_fitted_pic(sl, str(fig_local), 0.35, fig_top, 12.60, fig_max_h)

            body_top = (fig_top + fig_max_h + 0.10) if has_fig else (au_top + 0.38)
            body_h = max(1.85, 6.88 - body_top)
            tb_body = sl.shapes.add_textbox(Inches(0.35), Inches(body_top), Inches(12.60), Inches(body_h))
            tb_body.text_frame.word_wrap = True
            p0 = tb_body.text_frame.paragraphs[0]; p0.alignment = PP_ALIGN.JUSTIFY
            p0.space_after = Pt(5)
            ph.add_run(p0, "研究背景：", size=body_size, bold=True, color=ph.C_DARK)
            ph.add_run(p0, bg_out, size=body_size, color=ph.C_DARK)
            p1 = tb_body.text_frame.add_paragraph(); p1.alignment = PP_ALIGN.JUSTIFY
            ph.add_run(p1, "研究内容：", size=body_size, bold=True, color=ph.C_DARK)
            ph.add_run(p1, content_out, size=body_size, color=ph.C_DARK)

        # Pack remaining articles tightly by estimated height (~2 lines clear of y=6.95" page num)
        def est_entry_height(no: int, title_en: str, title_zh: str) -> float:
            en_full = f"{no}、{title_en}"
            en_lines = max(1, (len(en_full) + 117) // 118)
            if title_zh:
                zh_units = sum(1.0 if ord(ch) > 127 else 0.54 for ch in title_zh)
                zh_lines = max(1, int((zh_units + 69.0) // 70.0))
            else:
                zh_lines = 0
            return (en_lines + zh_lines) * 0.200 + 0.048

        batches = []
        cur_batch = []
        cur_h = 0.14
        max_content_h = 5.96
        for k, art in enumerate(rest, 1):
            z = art.get("zh") or {}
            eh = est_entry_height(k, art.get("title", ""), z.get("title", ""))
            if cur_batch and cur_h + eh > max_content_h:
                batches.append(cur_batch)
                cur_batch = [(k, art)]
                cur_h = 0.14 + eh
            else:
                cur_batch.append((k, art))
                cur_h += eh
        if cur_batch:
            batches.append(cur_batch)

        for batch in batches:
            sl = prs.slides.add_slide(toc_layout)
            for sh in sl.placeholders:
                if sh.placeholder_format.idx == 10 and sh.has_text_frame:
                    tf = sh.text_frame; tf.clear()
                    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
                    ph.add_run(p, "其他文献", size=20, bold=True, color=ph.C_DARK)
            tb_list = sl.shapes.add_textbox(Inches(0.36), Inches(0.78), Inches(12.60), Inches(6.15))
            tb_list.text_frame.word_wrap = True
            for k, (no, art) in enumerate(batch):
                z = art.get("zh") or {}
                p_en = tb_list.text_frame.paragraphs[0] if k == 0 else tb_list.text_frame.add_paragraph()
                p_en.space_before = Pt(1.5 if k > 0 else 0)
                p_en.space_after = Pt(0.5)
                ph.add_run(p_en, f"{no}、{art.get('title', '')}", size=12.5, bold=True, color=ph.C_DARK)
                if z.get("title"):
                    p_zh = tb_list.text_frame.add_paragraph()
                    p_zh.space_after = Pt(2.0)
                    ph.add_run(p_zh, z["title"], size=12.5, bold=True, color=RGBColor(0xFF, 0x00, 0x00))

    ph.finalize_and_save(prs, args.out, include_last_page_num=True)
    print(f"Generated {len(prs.slides)} slides ({len(feat)} featured, {len(rest)} listed) -> {args.out}")


if __name__ == "__main__":
    main()
