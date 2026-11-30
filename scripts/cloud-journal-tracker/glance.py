"""'At a glance' rule-based structure extractor for papers (no LLM, 0 extra RAM).

Adapted from yanggoumao2/paperscroll (MIT License) and extended with
environmental engineering, analytical detection, and hardware metrics.
Splits the abstract into sentences and picks verbatim Problem / Method / Result
sentences, method name, paper type tags, and code/project URLs.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin

_ABBR = re.compile(r"(?:\b(?:e\.g|i\.e|et al|vs|cf|Fig|Eq|Sec|approx|resp|No|Vol|etc)\.)$", re.I)
_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'\[])")

_METHOD = [
    (
        re.compile(
            r"^(?:here,?\s+|in this (?:paper|work|study|letter),?\s+|"
            r"to (?:address|tackle|overcome|bridge|fill|close|this end)[^,]{0,80},\s*)?"
            r"we\s+(?:propose|introduce|present|develop|design|devise|build|formulate|put forward|fabricate|construct|synthesize)",
            re.I,
        ),
        6,
    ),
    (re.compile(r"\b(?:this|our) (?:paper|work|study|letter) (?:proposes|introduces|presents|develops|demonstrates)", re.I), 6),
    (re.compile(r"\bwe (?:propose|introduce|present|develop|design|devise|construct|curate|release|build|formulate|fabricate)\b", re.I), 5),
    (re.compile(r"\b(?:called|named|dubbed|termed|denoted as)\b", re.I), 2),
    (re.compile(r"\b(?:our (?:method|approach|framework|model|system|device|sensor|prototype|reactor|platform))\b", re.I), 2),
    (re.compile(r"\b(?:we (?:show|study|investigate|explore|analy[sz]e|leverage|train|use|adopt|frame|evaluate|test))\b", re.I), 1),
]

_RESULT = [
    (re.compile(r"\b(?:outperform\w*|surpass\w*|beat\w*|exceed\w*)\b", re.I), 4),
    (re.compile(r"\bstate[- ]of[- ]the[- ]art\b|\bSOTA\b", re.I), 3),
    (
        re.compile(
            r"\d+(?:\.\d+)?\s?(?:%|×|x\b|-fold|\s?fold\b|mg/L|μg/L|ug/L|ng/L|pg/mL|ppm|ppb|ppt|"
            r"nM|μM|uM|pM|mW|μW|Hz|kHz|MHz|GHz|mV|V/cm|ms\b)",
            re.I,
        ),
        3,
    ),
    (
        re.compile(
            r"\b(?:achiev\w*|improv\w*|reduc\w*|boost\w*|gain\w*|remov\w*|degrad\w*|recover\w*|"
            r"detect\w*|limit of detection|\bLOD\b|sensitivity|selectivity|accuracy|success rate)\b",
            re.I,
        ),
        2,
    ),
    (
        re.compile(
            r"\b(?:experiments?|results?|evaluations?|field tests?|trials?)\b.{0,40}"
            r"\b(?:show|demonstrate|reveal|indicate|confirm|suggest|verify|validate)",
            re.I,
        ),
        3,
    ),
    (re.compile(r"\b(?:we (?:show|demonstrate|find|observe|verify)|extensive)\b", re.I), 1),
]

_PROBLEM = [
    (re.compile(r"\b(?:however|yet|but|nevertheless|despite|although|while|whereas)\b", re.I), 3),
    (re.compile(r"\b(?:remains?|still)\b.{0,40}\b(?:challeng\w*|open|unclear|difficult|limited|unsolved|elusive|urgent)", re.I), 4),
    (
        re.compile(
            r"\b(?:challeng\w*|limitation\w*|limited|struggle\w*|fail\w*|lack\w*|costly|expensive|bottleneck\w*|"
            r"suffer\w*|hinder\w*|insufficient|unexplored|underexplored|overlooked|prohibitive|scarce|persistent|toxic\w*)\b",
            re.I,
        ),
        2,
    ),
    (re.compile(r"\b(?:is (?:crucial|critical|essential|important|key|ubiquitous)|pose[sd]? (?:a |serious )?(?:threat|risk|hazard))\b", re.I), 1),
]

_AVAIL = re.compile(
    r"\b(?:code|data|dataset|models?|weights|checkpoints|hardware|cad|stl|pcb|project page|videos?)\b.{0,60}"
    r"\b(?:available|released?|open[- ]?sourced?|at https?)|\bavailable at\b",
    re.I,
)
_URL = re.compile(r"https?://[^\s<>\"'\)\]\},;]+")
_CODE_HOSTS = ("github.com", "gitlab.com", "huggingface.co", "bitbucket.org", "codeberg.org", "osf.io", "zenodo.org")


def clean(text: str) -> str:
    """Strip common LaTeX markup left in abstracts."""
    t = re.sub(r"\\(?:textbf|textit|emph|texttt|mathrm|mathbf|text|textsc|mathcal)\{([^{}]*)\}", r"\1", text or "")
    t = re.sub(r"\\([%&_#])", r"\1", t)
    t = re.sub(r"\$([^$]{1,60})\$", lambda m: re.sub(r"[{}\\]|_|\^", "", m.group(1)), t)
    t = t.replace("---", "—").replace("--", "–").replace("~", " ").replace("``", "\u201c").replace("''", "\u201d")
    return re.sub(r"\s+", " ", t).strip()


def sentences(text: str) -> list[str]:
    cleaned = clean(text)
    if not cleaned:
        return []
    out: list[str] = []
    for part in _SPLIT.split(cleaned):
        if out and (_ABBR.search(out[-1]) or len(out[-1]) < 25):
            out[-1] = out[-1] + " " + part
        else:
            out.append(part)
    return [s for s in out if s]


def _score(s: str, rules: list[tuple[re.Pattern[str], int]]) -> int:
    return sum(w for rx, w in rules if rx.search(s))


def _tidy(s: str) -> str:
    s = re.sub(
        r"^(?:however|moreover|furthermore|additionally|in addition|notably|specifically|importantly|finally),\s*",
        "",
        s,
        flags=re.I,
    )
    s = re.sub(r"^(?:here,?\s+|in this (?:paper|work|study|letter),?\s+)", "", s, flags=re.I)
    return s[:1].upper() + s[1:] if s else s


def _name(title: str, method: str) -> str:
    m = re.match(r"^\s*([^:]{2,40}?)\s*:\s+\S", title or "")
    if m and len(m.group(1).split()) <= 4 and not re.search(
        r"\b(?:towards?|on|how|why|when|what|beyond|rethinking|corrigendum)\b", m.group(1), re.I
    ):
        cand = m.group(1).strip()
        if " " not in cand or cand.lower() in (method or "").lower():
            return cand
    m = re.search(r"\b(?:called|named|dubbed|termed)\s+([A-Z][\w\-+.²³]*[A-Za-z0-9+])", method or "")
    if m:
        return m.group(1)
    m = re.search(r"\b(?:propose|introduce|present)s?\s+([A-Z][a-z]*[A-Z][\w\-+]*|[A-Z]{2,}[\w\-+]*)\b", method or "")
    return m.group(1) if m else ""


def _kinds(title: str, abstract: str) -> list[str]:
    t, a = (title or "").lower(), (abstract or "").lower()
    k = []
    if re.search(r"\b(survey|review|overview|tutorial|primer|perspective)\b", t):
        k.append("综述")
    if re.search(r"\bopen[- ]?source hardware\b|\b3d[- ]?printed\b|\bprototype\b|\bhardware\b", f"{t} {a}"):
        k.append("硬件")
    if re.search(r"\b(?:real[- ]world|field[- ]deploy\w*|wastewater|effluent|river water|seawater|real robot|physical robot)\b", a):
        k.append("实测")
    if re.search(r"\bbenchmark\b|\bdataset\b", t) or re.search(
        r"\bwe (?:introduce|present|propose|release|collect|curate) (?:a |an )?(?:new )?[\w\- ]{0,25}(?:benchmark|dataset)\b", a
    ):
        k.append("数据集")
    if re.search(r"\bwe (?:prove|derive|establish)\b|\btheorem\b|\bconvergence rate\b", a):
        k.append("理论")
    return k[:3]


def analyze(title: str, abstract: str, comment: str | None = None) -> dict[str, Any]:
    sents = sentences(abstract)
    n = len(sents)
    roles: dict[str, int] = {}
    if n:
        ms = [_score(s, _METHOD) for s in sents]
        mi = max(range(n), key=lambda i: (ms[i], -i)) if max(ms) > 0 else min(1, n - 1)
        roles["method"] = mi
        if mi > 0:
            ps = [_score(s, _PROBLEM) + (1 if i == mi - 1 else 0) for i, s in enumerate(sents[:mi])]
            roles["problem"] = max(range(mi), key=lambda i: (ps[i], i))
        after = list(range(mi + 1, n))
        if after:
            rs = {
                i: _score(sents[i], _RESULT) + (i - mi) * 0.1 - (20 if (_AVAIL.search(sents[i]) and _score(sents[i], _RESULT) < 2) else 0)
                for i in after
            }
            best = max(after, key=lambda i: rs[i])
            if rs[best] >= 2:
                roles["result"] = best
            else:
                tail = [i for i in after if not _AVAIL.search(sents[i])]
                if tail:
                    roles["result"] = tail[-1]
        elif n >= 2 and "problem" not in roles:
            roles["result"] = n - 1

    blob = f"{abstract or ''} {comment or ''}"
    code_soon = bool(re.search(r"\b(?:code|models?|data|hardware)\b.{0,40}\b(?:will be|to be)\b.{0,30}\b(?:released|available|open)", blob, re.I))
    code: list[str] = []
    project: list[str] = []
    for u in _URL.findall(blob):
        u = u.rstrip(".")
        if u in code or u in project:
            continue
        (code if any(h in u.lower() for h in _CODE_HOSTS) else project).append(u)

    method = sents[roles["method"]] if "method" in roles else ""
    return {
        "problem": _tidy(sents[roles["problem"]]) if "problem" in roles else "",
        "method": _tidy(method),
        "result": _tidy(sents[roles["result"]]) if "result" in roles else "",
        "roles": roles,
        "sents": sents,
        "name": _name(title, method),
        "kinds": _kinds(title, abstract),
        "code": code[:2],
        "project": project[:2],
        "code_soon": code_soon and not code,
    }


class _ArxivFigParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str]] = []
        self.fig_depth: int | None = None
        self.fig_img: str | None = None
        self.first_img: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        cls = a.get("class") or ""
        self.stack.append((tag, cls))
        depth = len(self.stack)
        if tag == "figure" and "ltx_figure" in cls and "ltx_table" not in cls and self.fig_img is None:
            self.fig_depth = depth
        if tag == "img" and a.get("src"):
            src = a["src"]
            if not src.lower().endswith(".svg"):
                if self.fig_depth is not None and self.fig_img is None:
                    self.fig_img = src
                if self.first_img is None and "ltx_graphics" in cls:
                    self.first_img = src
        if tag == "img":
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                if self.fig_depth is not None and (i + 1) <= self.fig_depth:
                    self.fig_depth = None
                del self.stack[i:]
                return


def extract_arxiv_fig_url(html_text: str, base_url: str) -> str:
    p = _ArxivFigParser()
    try:
        p.feed(html_text[:1_500_000])
    except Exception:
        pass
    rel = p.fig_img or p.first_img
    return urljoin(base_url, rel) if rel else ""
