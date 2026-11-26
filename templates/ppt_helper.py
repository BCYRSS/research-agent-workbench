import os, shutil, copy
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn

# Customize via environment variables or place master_template.pptx next to this helper.
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_BASE = os.environ.get('PPT_MASTER_TEMPLATE', os.path.join(HERE, 'master_template.pptx'))
TEMPLATE_EXAMPLE = os.environ.get('PPT_EXAMPLE_TEMPLATE', os.path.join(HERE, 'example_template.pptx'))

FONT = '微软雅黑'
C_GREEN = RGBColor(0x00, 0x7A, 0x37)
C_RED = RGBColor(0xC0, 0x00, 0x00)
C_BLUE = RGBColor(0x00, 0x33, 0xCC)
C_DARK = RGBColor(0x26, 0x26, 0x26)
C_GRAY = RGBColor(0x59, 0x59, 0x59)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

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

def fix_slide_numbers(prs):
    if len(prs.slides) < 3:
        return
    s2_num_list_sh = [sh for sh in prs.slides[1].shapes if sh.is_placeholder and sh.placeholder_format.idx == 12]
    if not s2_num_list_sh:
        return
    s2_num_sh = s2_num_list_sh[0]
    fld_template = s2_num_sh._element.find('.//' + qn('a:fld'))
    if fld_template is None:
        return
    for idx in range(1, len(prs.slides) - 1):
        sl = prs.slides[idx]
        if not any(sh.is_placeholder and sh.placeholder_format.idx == 12 for sh in sl.shapes):
            sl.shapes._spTree.append(copy.deepcopy(s2_num_sh._element))
        for sh in sl.shapes:
            if sh.is_placeholder and sh.placeholder_format.idx == 12:
                txBody = sh._element.find(qn('p:txBody'))
                p_el = txBody.find(qn('a:p'))
                for child in list(p_el):
                    if child.tag in (qn('a:r'), qn('a:fld')):
                        p_el.remove(child)
                new_fld = copy.deepcopy(fld_template)
                t_el = new_fld.find(qn('a:t'))
                if t_el is not None:
                    t_el.text = str(idx + 1)
                endPr = p_el.find(qn('a:endParaRPr'))
                if endPr is not None:
                    p_el.insert(list(p_el).index(endPr), new_fld)
                else:
                    p_el.append(new_fld)

def finalize_and_save(prs, out_path, backup_path=None):
    if backup_path and os.path.exists(out_path):
        os.makedirs(os.path.dirname(backup_path), exist_ok=True)
        shutil.copy2(out_path, backup_path)
    fix_slide_numbers(prs)
    strip_red_wavy_and_bullets(prs)
    prs.save(out_path)
