import os, shutil, copy, uuid
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn

TEMPLATE_BASE = r'<WORKSPACE_DIR>\shared\templates\ppt\master_template.pptx'
TEMPLATE_EXAMPLE = r'<WORKSPACE_DIR>\shared\templates\ppt\example_template.pptx'
TOC_TEMPLATE_BASE = r'<WORKSPACE_DIR>\shared\templates\ppt\toc_digest_template.pptx'

FONT = '微软雅黑'
C_GREEN = RGBColor(0x00, 0x7A, 0x37)
C_RED = RGBColor(0xC0, 0x00, 0x00)
C_BLUE = RGBColor(0x00, 0x33, 0xCC)
C_SUT_NAVY = RGBColor(0x03, 0x41, 0x7E)
C_SUT_BLUE = RGBColor(0x1E, 0x56, 0xA0)
C_DARK = RGBColor(0x26, 0x26, 0x26)
C_GRAY = RGBColor(0x59, 0x59, 0x59)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

TOP_NAV_THEMES = {
    'blue': {
        'accent': RGBColor(0x15, 0x3F, 0x82),
        'nav_bg': RGBColor(0xEE, 0xF2, 0xF7),
        'border': RGBColor(0xCB, 0xD5, 0xE1),
        'nav_off': RGBColor(0x47, 0x55, 0x69),
    },
    'green': {
        'accent': RGBColor(0x18, 0x65, 0x26),
        'nav_bg': RGBColor(0xEE, 0xF5, 0xF0),
        'border': RGBColor(0xC8, 0xD9, 0xCE),
        'nav_off': RGBColor(0x47, 0x5A, 0x4E),
    },
}


def _resolve_top_nav_palette(theme='blue', palette=None):
    if palette is not None:
        return palette
    if theme not in TOP_NAV_THEMES:
        raise ValueError(f"Unknown top-nav theme: {theme!r}. Expected one of {sorted(TOP_NAV_THEMES)}")
    return TOP_NAV_THEMES[theme]


def draw_top_nav_static_chrome(target_shapes, theme='blue', palette=None):
    """在 slide.shapes 或 layout.shapes 上绘制顶栏静态底带、分隔线、页眉竖块与双色细线。"""
    pal = _resolve_top_nav_palette(theme=theme, palette=palette)
    accent = pal['accent']
    nav_bg = pal['nav_bg']
    border = pal['border']

    rects = [
        ('顶栏底带', 0.0, 0.0, 13.333, 0.44, nav_bg),
        ('顶栏分隔线', 0.0, 0.44, 13.333, 0.015, border),
        ('页眉竖块', 0.42, 0.585, 0.085, 0.33, accent),
        ('页眉主色短线', 0.42, 1.02, 2.20, 0.022, accent),
        ('页眉浅灰长线', 2.62, 1.027, 10.29, 0.012, border),
    ]
    created = []
    if hasattr(target_shapes, 'add_shape'):
        for name, l, t, w, h, color in rects:
            sh = target_shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(l), Inches(t), Inches(w), Inches(h))
            sh.name = name
            sh.fill.solid()
            sh.fill.fore_color.rgb = color
            sh.line.fill.background()
            created.append(sh)
    else:
        sp_tree = target_shapes._spTree
        existing_ids = []
        for c_nv in sp_tree.findall('.//' + qn('p:cNvPr')):
            val = c_nv.get('id')
            if val and val.isdigit():
                existing_ids.append(int(val))
        next_id = max(existing_ids, default=1) + 1
        for name, l, t, w, h, color in rects:
            x, y, cx, cy = int(Inches(l)), int(Inches(t)), int(Inches(w)), int(Inches(h))
            hex_clr = str(color)
            sp_xml = (
                f'<p:sp {nsdecls("a", "p")}>'
                f'<p:nvSpPr>'
                f'<p:cNvPr id="{next_id}" name="{name}"/>'
                f'<p:cNvSpPr/>'
                f'<p:nvPr userDrawn="1"/>'
                f'</p:nvSpPr>'
                f'<p:spPr>'
                f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                f'<a:solidFill><a:srgbClr val="{hex_clr}"/></a:solidFill>'
                f'<a:ln w="0"><a:noFill/></a:ln>'
                f'<a:effectLst/>'
                f'</p:spPr>'
                f'<p:txBody>'
                f'<a:bodyPr rtlCol="0" anchor="ctr"/>'
                f'<a:lstStyle/>'
                f'<a:p><a:pPr algn="ctr"/><a:endParaRPr lang="zh-CN" altLang="zh-CN" noProof="1" dirty="0"/></a:p>'
                f'</p:txBody>'
                f'</p:sp>'
            )
            sp_el = parse_xml(sp_xml)
            sp_tree.insert_element_before(sp_el, 'p:extLst')
            created.append(sp_el)
            next_id += 1
    return created


def setup_top_nav_chrome(
    slide,
    nav_labels,
    active_idx,
    header_text='',
    theme='blue',
    palette=None,
    draw_static_chrome=True,
    header_size=19.5,
):
    """绘制顶栏横向导航与简洁页眉（无左侧边栏，内容区满宽 12.49 in）。"""
    pal = _resolve_top_nav_palette(theme=theme, palette=palette)
    accent = pal['accent']
    nav_off = pal['nav_off']

    if draw_static_chrome:
        draw_top_nav_static_chrome(slide.shapes, palette=pal)

    n = len(nav_labels)
    if n == 0:
        return
    if n == 6:
        item_w = 2.00
        gap = 0.098
    else:
        gap = 0.10
        item_w = (12.493 - gap * (n - 1)) / n
    start_x = 0.42

    for i, label in enumerate(nav_labels):
        lx = start_x + i * (item_w + gap)
        display_text = f"{i + 1:02d}  {label}"
        if i == active_idx:
            pill = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(lx), Inches(0.06), Inches(item_w), Inches(0.32)
            )
            pill.adjustments[0] = 0.22
            pill.fill.solid()
            pill.fill.fore_color.rgb = accent
            pill.line.fill.background()
            tf = pill.text_frame
            tf.word_wrap = False
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            add_run(p, display_text, size=11.3, bold=True, color=C_WHITE)
        else:
            tb = slide.shapes.add_textbox(Inches(lx), Inches(0.06), Inches(item_w), Inches(0.32))
            tf = tb.text_frame
            tf.word_wrap = False
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            add_run(p, display_text, size=11.0, bold=False, color=nav_off)

    if header_text:
        eff_size = 17.5 if (len(header_text) > 38 and header_size >= 19.5) else header_size
        htb = slide.shapes.add_textbox(Inches(0.59), Inches(0.52), Inches(12.32), Inches(0.46))
        htf = htb.text_frame
        htf.word_wrap = False
        htf.vertical_anchor = MSO_ANCHOR.MIDDLE
        htf.margin_left = htf.margin_right = htf.margin_top = htf.margin_bottom = 0
        hp = htf.paragraphs[0]
        add_run(hp, header_text, size=eff_size, bold=True, color=accent)

def add_run(p, text, size=14, bold=False, color=C_DARK):
    r = p.add_run()
    r.text = text
    r.font.name = FONT
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    rPr = r._r.get_or_add_rPr()
    rPr.set('lang', 'zh-CN')
    rPr.set('altLang', 'zh-CN')
    rPr.set('noProof', '1')
    rPr.set('dirty', '0')
    if 'err' in rPr.attrib:
        del rPr.attrib['err']
    for tag in ('a:latin', 'a:ea', 'a:cs'):
        el = rPr.find(qn(tag))
        if el is not None:
            rPr.remove(el)
    rPr.append(rPr.makeelement(qn('a:latin'), {'typeface': FONT}))
    rPr.append(rPr.makeelement(qn('a:ea'), {'typeface': FONT}))
    return r

def add_rich_line(p, prefix, body, hi='', size=12.5):
    if prefix:
        add_run(p, prefix, size=size, bold=True, color=C_DARK)
    if hi and hi in body:
        parts = body.split(hi, 1)
        if parts[0]:
            add_run(p, parts[0], size=size, color=C_DARK)
        add_run(p, hi, size=size, bold=True, color=C_RED)
        if parts[1]:
            add_run(p, parts[1], size=size, color=C_DARK)
    else:
        add_run(p, body, size=size, color=C_DARK)

def add_fitted_pic(slide, path, box_l, box_t, max_w, max_h):
    with Image.open(path) as img:
        iw, ih = img.size
    ratio = iw / ih
    if max_w / max_h > ratio:
        h = max_h
        w = h * ratio
    else:
        w = max_w
        h = w / ratio
    l = box_l + (max_w - w) / 2
    t = box_t + (max_h - h) / 2
    return slide.shapes.add_picture(path, Inches(l), Inches(t), Inches(w), Inches(h))

def add_bottom_bar(slide, text, l=0.34, t=6.84, w=12.64, h=0.40, size=13.5):
    bar = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    bar.fill.solid()
    bar.fill.fore_color.rgb = C_GREEN
    bar.line.color.rgb = C_GREEN
    tf = bar.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    add_run(p, text, size=size, bold=True, color=C_WHITE)
    return bar

def strip_red_wavy_and_bullets(prs):
    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.has_text_frame:
                for para in sh.text_frame.paragraphs:
                    for run in para.runs:
                        if '• ' in run.text:
                            run.text = run.text.replace('• ', '')
    roots = [sl._element for sl in prs.slides] + [sm._element for sm in prs.slide_masters] + [ly._element for sm in prs.slide_masters for ly in sm.slide_layouts]
    for root_el in roots:
        for r in root_el.findall('.//' + qn('a:r')):
            if r.find(qn('a:rPr')) is None:
                r.insert(0, r.makeelement(qn('a:rPr'), {}))
        for tag in ('a:rPr', 'a:endParaRPr', 'a:defRPr'):
            for el in root_el.findall('.//' + qn(tag)):
                el.set('lang', 'zh-CN')
                el.set('altLang', 'zh-CN')
                el.set('noProof', '1')
                el.set('dirty', '0')
                if 'err' in el.attrib:
                    del el.attrib['err']
                if 'smtClean' in el.attrib:
                    del el.attrib['smtClean']

def delete_slide(prs, slide_idx):
    rId = prs.slides._sldIdLst[slide_idx].rId
    prs.part.drop_rel(rId)
    del prs.slides._sldIdLst[slide_idx]


def clone_slide(prs, src_slide_idx):
    src = prs.slides[src_slide_idx]
    dst = prs.slides.add_slide(src.slide_layout)
    for sh in list(dst.shapes):
        sp = sh._element
        sp.getparent().remove(sp)
    for sh in src.shapes:
        el = copy.deepcopy(sh._element)
        for node in el.iter():
            if node.tag.endswith('}creationId') or node.tag == qn('a:fld'):
                if 'id' in node.attrib:
                    node.set('id', '{' + str(uuid.uuid4()).upper() + '}')
        dst.shapes._spTree.insert_element_before(el, 'p:extLst')
    for rel in src.part.rels.values():
        if any(skip in rel.reltype for skip in ('slideLayout', 'notesSlide', 'slideMaster', 'themeOverride', 'tags')):
            continue
        if rel.is_external:
            new_rid = dst.part.relate_to(rel.target_ref, rel.reltype, is_external=True)
        else:
            new_rid = dst.part.relate_to(rel.target_part, rel.reltype)
        if new_rid != rel.rId:
            for attr_name in ('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed',
                              '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}link',
                              '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'):
                for node in dst.shapes._spTree.iter():
                    if node.attrib.get(attr_name) == rel.rId:
                        node.set(attr_name, new_rid)
    return dst


def add_three_line_table(slide, headers, rows, l=0.55, t=1.65, w=12.23, row_h=0.44,
                         col_widths=None, accent_color=C_SUT_NAVY, font_size=12.5):
    nrows = len(rows) + 1
    ncols = len(headers)
    tbl_shape = slide.shapes.add_table(nrows, ncols, Inches(l), Inches(t), Inches(w), Inches(row_h * nrows))
    tbl = tbl_shape.table
    if col_widths:
        for j, cw in enumerate(col_widths):
            tbl.columns[j].width = Inches(cw)
    else:
        for j in range(ncols):
            tbl.columns[j].width = Inches(w / ncols)

    hex_acc = str(accent_color)
    for r_i in range(nrows):
        tbl.rows[r_i].height = Inches(row_h)
        is_head = r_i == 0
        is_last = r_i == nrows - 1
        vals = headers if is_head else rows[r_i - 1]
        for c_i in range(ncols):
            cell = tbl.cell(r_i, c_i)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor(0xF2, 0xF5, 0xFA) if is_head else (RGBColor(0xFA, 0xFB, 0xFC) if r_i % 2 == 0 else C_WHITE)
            tcPr = cell._tc.get_or_add_tcPr()
            for btag in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB'):
                old = tcPr.find(qn(btag))
                if old is not None:
                    tcPr.remove(old)
            tcPr.append(parse_xml(f'<a:lnL {nsdecls("a")} w="0"><a:noFill/></a:lnL>'))
            tcPr.append(parse_xml(f'<a:lnR {nsdecls("a")} w="0"><a:noFill/></a:lnR>'))
            if is_head:
                tcPr.append(parse_xml(f'<a:lnT {nsdecls("a")} w="19050"><a:solidFill><a:srgbClr val="{hex_acc}"/></a:solidFill></a:lnT>'))
                tcPr.append(parse_xml(f'<a:lnB {nsdecls("a")} w="12700"><a:solidFill><a:srgbClr val="{hex_acc}"/></a:solidFill></a:lnB>'))
            elif is_last:
                tcPr.append(parse_xml(f'<a:lnT {nsdecls("a")} w="0"><a:noFill/></a:lnT>'))
                tcPr.append(parse_xml(f'<a:lnB {nsdecls("a")} w="19050"><a:solidFill><a:srgbClr val="{hex_acc}"/></a:solidFill></a:lnB>'))
            else:
                tcPr.append(parse_xml(f'<a:lnT {nsdecls("a")} w="0"><a:noFill/></a:lnT>'))
                tcPr.append(parse_xml(f'<a:lnB {nsdecls("a")} w="6350"><a:solidFill><a:srgbClr val="D9E0EA"/></a:solidFill></a:lnB>'))
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if is_head else PP_ALIGN.LEFT
            add_run(p, str(vals[c_i]), size=font_size, bold=is_head, color=accent_color if is_head else C_DARK)
    return tbl_shape


def fix_slide_numbers(prs, include_last=False):
    if len(prs.slides) < 2:
        return
    num_idxs = (12, 13)
    s2_num_sh = None
    for idx_c in range(1, len(prs.slides)):
        sl_cand = prs.slides[idx_c]
        found = [sh for sh in sl_cand.shapes if sh.is_placeholder and sh.placeholder_format.idx in num_idxs]
        if found:
            s2_num_sh = found[0]
            break
    if s2_num_sh is None:
        for sm in prs.slide_masters:
            for ly in sm.slide_layouts:
                found = [sh for sh in ly.shapes if sh.is_placeholder and sh.placeholder_format.idx in num_idxs]
                if found:
                    s2_num_sh = found[0]
                    break
            if s2_num_sh is not None:
                break
    fld_template = s2_num_sh._element.find('.//' + qn('a:fld')) if s2_num_sh is not None else None
    end_idx = len(prs.slides) if include_last else max(1, len(prs.slides) - 1)
    for idx in range(1, end_idx):
        sl = prs.slides[idx]
        if s2_num_sh is not None and not any(sh.is_placeholder and sh.placeholder_format.idx in num_idxs for sh in sl.shapes):
            cloned_num = copy.deepcopy(s2_num_sh._element)
            for node in cloned_num.iter():
                if node.tag.endswith('}creationId') or node.tag == qn('a:fld'):
                    if 'id' in node.attrib:
                        node.set('id', '{' + str(uuid.uuid4()).upper() + '}')
            sl.shapes._spTree.insert_element_before(cloned_num, 'p:extLst')
        if s2_num_sh is None:
            tb = sl.shapes.add_textbox(Inches(10.21), Inches(6.95), Inches(2.85), Inches(0.40))
            p = tb.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT
            add_run(p, str(idx + 1), size=14, bold=True, color=C_DARK)
            continue
        for sh in sl.shapes:
            if sh.is_placeholder and sh.placeholder_format.idx in num_idxs:
                txBody = sh._element.find(qn('p:txBody'))
                p_el = txBody.find(qn('a:p'))
                for child in list(p_el):
                    if child.tag in (qn('a:r'), qn('a:fld')):
                        p_el.remove(child)
                if fld_template is not None:
                    new_fld = copy.deepcopy(fld_template)
                    if 'id' in new_fld.attrib:
                        new_fld.set('id', '{' + str(uuid.uuid4()).upper() + '}')
                    t_el = new_fld.find(qn('a:t'))
                    if t_el is not None:
                        t_el.text = str(idx + 1)
                    endPr = p_el.find(qn('a:endParaRPr'))
                    if endPr is not None:
                        p_el.insert(list(p_el).index(endPr), new_fld)
                    else:
                        p_el.append(new_fld)
                else:
                    pPr = p_el.find(qn('a:pPr'))
                    if pPr is None:
                        pPr = p_el.makeelement(qn('a:pPr'), {'algn': 'r'})
                        p_el.insert(0, pPr)
                    else:
                        pPr.set('algn', 'r')
                    r_el = parse_xml(f'<a:r {nsdecls("a")}><a:rPr sz="1400" b="1" lang="zh-CN" altLang="zh-CN" noProof="1"><a:solidFill><a:srgbClr val="262626"/></a:solidFill><a:latin typeface="微软雅黑"/><a:ea typeface="微软雅黑"/></a:rPr><a:t>{idx + 1}</a:t></a:r>')
                    endPr = p_el.find(qn('a:endParaRPr'))
                    if endPr is not None:
                        p_el.insert(list(p_el).index(endPr), r_el)
                    else:
                        p_el.append(r_el)


def finalize_and_save(prs, out_path, backup_path=None, include_last_page_num=False, author='', clean_meta=True):
    if backup_path and os.path.exists(out_path):
        os.makedirs(os.path.dirname(backup_path), exist_ok=True)
        shutil.copy2(out_path, backup_path)
    fix_slide_numbers(prs, include_last=include_last_page_num)
    strip_red_wavy_and_bullets(prs)
    prs.save(out_path)
    if clean_meta:
        import sys
        scripts_dir = os.path.dirname(os.path.abspath(__file__))
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from clean_metadata import clean_ooxml_file
        clean_ooxml_file(out_path if hasattr(out_path, 'suffix') else __import__('pathlib').Path(out_path), author=author)
