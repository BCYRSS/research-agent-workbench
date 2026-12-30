"""Full-spec OOXML formatter audit for SUT course papers & Master's proposals (.docx).

Checks every paragraph & style against official Shenyang University of Technology rules
so formatting regressions (e.g., 13.5 pt H2 run overrides, 9 pt captions, 0.85 cm fixed
indent instead of 2 chars, compact line spacing, wrong ref font/size, missing zh-CN lang)
are caught in one automated pass.

Usage:
    python audit_sut_docx.py <path.docx> [--mode course|proposal]
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{W_NS}}}"
NS = {"w": W_NS}

SPECS = {
    "course": {
        "h1_sz": "30",       # 15 pt SimHei bold center
        "h1_bold": True,
        "h2_sz": "28",       # 14 pt SimHei unbold left
        "h3_sz": "24",       # 12 pt SimHei unbold left
        "body_line": "400",  # 20 pt exact
        "body_rule": "exact",
        "cap_sz": "24",      # 12 pt SimSun center
        "cap_line": "400",
        "ref_sz": "21",      # 10.5 pt (五号)
        "ref_line": "340",   # 17 pt exact
        "ref_before": "60",  # 3 pt
        "h2_before": "280",  # 14 pt
        "h2_after": "160",   # 8 pt
    },
    "proposal": {
        "h1_sz": "32",       # 16 pt SimHei unbold center
        "h1_bold": False,
        "h2_sz": "28",       # 14 pt SimHei unbold left
        "h3_sz": "24",       # 12 pt SimHei unbold left
        "body_line": "360",  # 1.5x auto
        "body_rule": "auto",
        "cap_sz": "22",      # 11 pt SimSun center (matches build_sut_proposal.py)
        "cap_line": None,
        "ref_sz": "21",
        "ref_line": "340",
        "ref_before": "60",
        "h2_before": "240",
        "h2_after": "120",
    },
}


def twips_to_cm(val: str | None) -> str:
    return f"{int(val) / 566.929:.2f}" if val else "?"


def audit_docx(path: str, mode: str = "course") -> list[str]:
    spec = SPECS[mode]
    issues: list[str] = []
    with zipfile.ZipFile(path, "r") as z:
        st = ET.fromstring(z.read("word/styles.xml"))
        doc = ET.fromstring(z.read("word/document.xml"))

    # 1. docDefaults check
    dd = st.find("w:docDefaults", NS)
    lang = dd.find(".//w:lang", NS) if dd is not None else None
    dd_rf = dd.find(".//w:rFonts", NS) if dd is not None else None
    if lang is None or lang.attrib.get(f"{W}eastAsia") != "zh-CN":
        issues.append(f"docDefaults: eastAsia lang is {lang.attrib.get(f'{W}eastAsia') if lang is not None else None!r}, expected 'zh-CN'")
    if dd_rf is None or dd_rf.attrib.get(f"{W}eastAsia") != "宋体" or dd_rf.attrib.get(f"{W}ascii") != "Times New Roman":
        issues.append(f"docDefaults: rFonts={dd_rf.attrib if dd_rf is not None else None}, expected SimSun + Times New Roman")

    # 2. Style definitions
    h_map: dict[str, str] = {}
    for s in st.findall("w:style", NS):
        nm = s.find("w:name", NS)
        if nm is None:
            continue
        nv = nm.attrib.get(f"{W}val", "").lower()
        sid = s.attrib.get(f"{W}styleId", "")
        rpr = s.find("w:rPr", NS)
        ppr = s.find("w:pPr", NS)
        sz = rpr.find("w:sz", NS).attrib.get(f"{W}val") if (rpr is not None and rpr.find("w:sz", NS) is not None) else None
        b = rpr.find("w:b", NS) is not None and rpr.find("w:b", NS).attrib.get(f"{W}val", "1") != "0" if rpr is not None else False
        rf_ea = rpr.find("w:rFonts", NS).attrib.get(f"{W}eastAsia") if (rpr is not None and rpr.find("w:rFonts", NS) is not None) else None

        if nv == "normal":
            if sz not in (None, "24"):
                issues.append(f"STYLE Normal: sz={sz} (expected 24 / 12 pt)")
            if rf_ea not in (None, "宋体"):
                issues.append(f"STYLE Normal: eastAsia font={rf_ea!r} (expected '宋体')")
        elif nv == "heading 1":
            h_map[sid] = "h1"
            if sz != spec["h1_sz"]:
                issues.append(f"STYLE Heading 1: sz={sz} (expected {spec['h1_sz']})")
            if b != spec["h1_bold"]:
                issues.append(f"STYLE Heading 1: bold={b} (expected {spec['h1_bold']})")
            if rf_ea != "黑体":
                issues.append(f"STYLE Heading 1: eastAsia font={rf_ea!r} (expected '黑体')")
        elif nv == "heading 2":
            h_map[sid] = "h2"
            if sz != spec["h2_sz"]:
                issues.append(f"STYLE Heading 2: sz={sz} (expected {spec['h2_sz']})")
            if b:
                issues.append("STYLE Heading 2: bold=True (expected False)")
            if rf_ea != "黑体":
                issues.append(f"STYLE Heading 2: eastAsia font={rf_ea!r} (expected '黑体')")
        elif nv == "heading 3":
            h_map[sid] = "h3"
            if sz not in (None, spec["h3_sz"]):
                issues.append(f"STYLE Heading 3: sz={sz} (expected {spec['h3_sz']})")
            if b:
                issues.append("STYLE Heading 3: bold=True (expected False)")
            if rf_ea != "黑体":
                issues.append(f"STYLE Heading 3: eastAsia font={rf_ea!r} (expected '黑体')")

    # 3. Print section margins info (informational, does not fail custom wide-table layouts)
    secs = doc.findall(".//w:sectPr", NS)
    print(f"[AUDIT] {path} (mode={mode}, sections={len(secs)})")
    for si, sp in enumerate(secs):
        pm = sp.find("w:pgMar", NS)
        if pm is not None:
            print(
                f"  Sec{si} margins (cm): T={twips_to_cm(pm.attrib.get(f'{W}top'))} "
                f"B={twips_to_cm(pm.attrib.get(f'{W}bottom'))} "
                f"L={twips_to_cm(pm.attrib.get(f'{W}left'))} "
                f"R={twips_to_cm(pm.attrib.get(f'{W}right'))}"
            )

    # 4. Paragraph-level audit from Chapter 1 onward
    in_body = False
    in_refs = False
    for i, p in enumerate(doc.find("w:body", NS).findall("w:p", NS)):
        txt = "".join(x.text or "" for x in p.findall(".//w:t", NS)).strip()
        if not txt:
            continue
        ppr = p.find("w:pPr", NS)
        ps = ppr.find("w:pStyle", NS).attrib.get(f"{W}val") if (ppr is not None and ppr.find("w:pStyle", NS) is not None) else ""
        kind = h_map.get(ps)

        if not in_body and kind == "h1" and txt.startswith("第1章"):
            in_body = True
        if not in_body:
            continue
        if kind == "h1" and txt.replace(" ", "") == "参考文献":
            in_refs = True

        jc = ppr.find("w:jc", NS).attrib.get(f"{W}val") if (ppr is not None and ppr.find("w:jc", NS) is not None) else None
        sp_el = ppr.find("w:spacing", NS) if ppr is not None else None
        sp = {k.split("}")[-1]: v for k, v in sp_el.attrib.items()} if sp_el is not None else {}
        ind_el = ppr.find("w:ind", NS) if ppr is not None else None
        ind = {k.split("}")[-1]: v for k, v in ind_el.attrib.items()} if ind_el is not None else {}

        run_sz = set()
        run_b = set()
        run_ea = set()
        for r in p.findall(".//w:r", NS):
            rpr = r.find("w:rPr", NS)
            if rpr is not None and rpr.find("w:vertAlign", NS) is not None:
                continue
            rt = "".join(x.text or "" for x in r.findall("w:t", NS))
            if not rt:
                continue
            if rpr is not None:
                s_el = rpr.find("w:sz", NS)
                if s_el is not None:
                    run_sz.add(s_el.attrib.get(f"{W}val"))
                b_el = rpr.find("w:b", NS)
                if b_el is not None and b_el.attrib.get(f"{W}val", "1") != "0":
                    run_b.add("1")
                rf_el = rpr.find("w:rFonts", NS)
                if rf_el is not None and rf_el.attrib.get(f"{W}eastAsia"):
                    run_ea.add(rf_el.attrib.get(f"{W}eastAsia"))

        if kind in ("h1", "h2", "h3"):
            expected_sz = spec[f"{kind}_sz"]
            bad_sz = {s for s in run_sz if s != expected_sz}
            if bad_sz:
                issues.append(f"{kind.upper()} P{i:03d}: run sz override {bad_sz} (expected {expected_sz}) [{txt[:26]}]")
            if kind in ("h2", "h3") and run_b:
                issues.append(f"{kind.upper()} P{i:03d}: unexpected bold run [{txt[:26]}]")
            if kind == "h2" and mode == "course":
                if sp.get("before") not in (None, spec["h2_before"]) or sp.get("after") not in (None, spec["h2_after"]):
                    issues.append(f"H2 P{i:03d}: spacing={sp} (expected before={spec['h2_before']}, after={spec['h2_after']}) [{txt[:26]}]")
            continue

        # Figure & Table captions
        if re.match(r"^[图表]\s*\d+[-\u2011]\d+\s+", txt):
            if {s for s in run_sz if s != spec["cap_sz"]}:
                issues.append(f"CAP P{i:03d}: sz={run_sz} (expected {spec['cap_sz']}) [{txt[:26]}]")
            if run_b:
                issues.append(f"CAP P{i:03d}: unexpected bold [{txt[:26]}]")
            if jc != "center":
                issues.append(f"CAP P{i:03d}: jc={jc} (expected center) [{txt[:26]}]")
            if run_ea - {"宋体"}:
                issues.append(f"CAP P{i:03d}: eastAsia font={run_ea} (expected 宋体) [{txt[:26]}]")
            if spec["cap_line"] and sp.get("line") not in (None, spec["cap_line"]):
                issues.append(f"CAP P{i:03d}: line={sp} (expected {spec['cap_line']}) [{txt[:26]}]")
            continue

        # References
        if in_refs and re.match(r"^\[\d+\]\s+", txt):
            if run_sz != {spec["ref_sz"]}:
                issues.append(f"REF P{i:03d}: sz={run_sz} (expected {spec['ref_sz']}) [{txt[:26]}]")
            if sp.get("line") != spec["ref_line"] or sp.get("before") != spec["ref_before"] or sp.get("after") not in (None, "0"):
                issues.append(f"REF P{i:03d}: spacing={sp} (expected before={spec['ref_before']}, after=0, line={spec['ref_line']}) [{txt[:26]}]")
            if ind != {"left": "397", "hanging": "397"}:
                issues.append(f"REF P{i:03d}: ind={ind} (expected left=397, hanging=397) [{txt[:26]}]")
            if jc not in (None, "left"):
                issues.append(f"REF P{i:03d}: jc={jc} (expected left) [{txt[:26]}]")
            if re.search(r"\bDOI\s*:", txt, flags=re.IGNORECASE):
                issues.append(f"REF P{i:03d}: trailing DOI forbidden [{txt[:36]}]")
            continue

        # Table notes / placeholders skip body indent checks
        if txt.startswith("注：") or txt.startswith("【预留插图区"):
            continue

        # Normal body paragraphs
        if {s for s in run_sz if s != "24"}:
            issues.append(f"BODY P{i:03d}: sz={run_sz} (expected 24) [{txt[:26]}]")
        if run_ea - {"宋体"}:
            issues.append(f"BODY P{i:03d}: eastAsia font={run_ea} (expected 宋体) [{txt[:26]}]")
        if mode == "course" and sp.get("line") not in (None, spec["body_line"]):
            issues.append(f"BODY P{i:03d}: spacing={sp} (expected line={spec['body_line']}) [{txt[:26]}]")
        if "firstLine" in ind and "firstLineChars" not in ind:
            issues.append(f"BODY P{i:03d}: fixed firstLine={ind['firstLine']} without firstLineChars=200 [{txt[:26]}]")
        if jc == "center":
            issues.append(f"BODY P{i:03d}: unexpectedly centered [{txt[:26]}]")

    if issues:
        print(f"  [FAIL] {len(issues)} issue(s):")
        for msg in issues:
            print("    -", msg)
    else:
        print("  [PASS] 0 formatting issues.")
    return issues


def main() -> None:
    ap = argparse.ArgumentParser(description="Audit SUT Word (.docx) formatting against official spec.")
    ap.add_argument("docx", help="Path to .docx file")
    ap.add_argument("--mode", choices=("course", "proposal"), default="course", help="Spec profile")
    args = ap.parse_args()
    issues = audit_docx(args.docx, mode=args.mode)
    sys.exit(1 if issues else 0)


if __name__ == "__main__":
    main()
