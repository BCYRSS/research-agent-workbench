#!/usr/bin/env python3
"""24/7 pure-Python journal TOC & environmental news tracker (fast + high abstract coverage)."""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import shutil
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import glance

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
DB_PATH = BASE_DIR / "data" / "archive.db"
ARCHIVE_DIR = BASE_DIR / "archive"
TEMPLATE_HTML = BASE_DIR / "templates" / "index.html"
ENV_PATH = Path("/etc/journal-tracker.env")
POLITE_MAIL = os.environ.get("CROSSREF_MAILTO", "research@example.com")
UA = f"JournalTracker/1.2 (mailto:{POLITE_MAIL})"
CROSSREF_LOCK = threading.Lock()


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_doi(raw: str | None) -> str:
    if not raw:
        return ""
    s = raw.strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return s.strip().lower()


def norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (title or "").lower())


def extract_doi_from_url(url: str) -> str:
    if not url:
        return ""
    m = re.search(r"nature\.com/articles/(s[0-9a-zA-Z\-]+)", url)
    if m:
        return f"10.1038/{m.group(1).lower()}"
    m2 = re.search(r"doi\.org/(10\.[0-9]{4,9}/[^\s?#]+)", url, flags=re.IGNORECASE)
    if m2:
        return normalize_doi(m2.group(1))
    return ""


def parse_date(raw: str | None) -> str:
    if not raw:
        return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    s = raw.strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)
    try:
        parsed = email.utils.parsedate_to_datetime(s)
        return parsed.strftime("%Y-%m-%d")
    except Exception:
        return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def http_get_bytes(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def reconstruct_openalex_abstract(inv: dict[str, list[int]] | None) -> str:
    if not inv:
        return ""
    words: list[tuple[int, str]] = []
    for token, positions in inv.items():
        for pos in positions:
            words.append((pos, token))
    words.sort(key=lambda x: x[0])
    return " ".join(w for _, w in words)


def _looks_like_author_list(s: str) -> bool:
    txt = re.sub(r"\s+", " ", (s or "").strip())
    if not txt or len(txt) > 900:
        return False
    low = f" {txt.lower()} "
    prose_markers = (
        " the ", " we ", " this ", " here ", " study ", " results ", " method ",
        " propose ", " proposed ", " show ", " shows ", " showed ", " demonstrate ",
        " demonstrates ", " demonstrated ", " investigate ", " investigated ", " present ",
        " presents ", " presented ", " developed ", " develop ", " synthesis ", " synthesized ",
        " was ", " were ", " is ", " are ", " has ", " have ", " had ", " can ", " could ",
        " with ", " using ", " based ", " through ", " between ", " into ", " from ",
        " for ", " in ", " of ", " to ", " by ", " on ", " at ", " that ", " which ",
        " abstract ", " background ", " objective ", " conclusion ", " summary ",
        " review ", " commentary ", " analysis ", " evaluation ", " assessment ",
    )
    if any(m in low for m in prose_markers):
        return False
    if re.search(r"[a-z]{2,}\.\s", txt):
        return False
    if txt.count(",") >= 1 or txt.endswith("et al.") or " et al." in low:
        return True
    return len(txt) <= 65 and len(txt.split()) <= 6 and not txt.endswith((".", "?", "!"))


def parse_rss_feed(xml_bytes: bytes) -> list[dict[str, str]]:
    root = ET.fromstring(xml_bytes)
    tag_low = root.tag.lower()
    items: list[dict[str, str]] = []

    def local(tag: str) -> str:
        return tag.split("}", 1)[-1].lower()

    def find_child_text(node: ET.Element, names: tuple[str, ...]) -> str:
        for ch in node:
            if local(ch.tag) in names and ch.text:
                return ch.text.strip()
        return ""

    if "rdf" in tag_low or "rss" in tag_low:
        for el in root.iter():
            if local(el.tag) != "item":
                continue
            title = clean_text(find_child_text(el, ("title",)))
            link = find_child_text(el, ("link",))
            desc = clean_text(find_child_text(el, ("description", "encoded", "summary")))
            pub = parse_date(find_child_text(el, ("pubdate", "date", "published", "updated")))
            doi = normalize_doi(find_child_text(el, ("doi", "identifier"))) or extract_doi_from_url(link)
            if title:
                auth = ""
                m_auth = re.search(r"Author\(s\):\s*(.+)$", desc, flags=re.I)
                if m_auth:
                    auth = m_auth.group(1).strip().rstrip(".")
                    desc = desc[: m_auth.start()].strip()
                desc = re.sub(r"^Publication date:.*?(?:\.|$)\s*", "", desc).strip()
                if _looks_like_author_list(desc):
                    if not auth:
                        auth = desc
                    desc = ""
                items.append({
                    "title": title,
                    "link": link,
                    "abstract": desc,
                    "authors": auth,
                    "published_at": pub,
                    "doi": doi,
                })
    elif "feed" in tag_low:
        for el in root.iter():
            if local(el.tag) != "entry":
                continue
            title = clean_text(find_child_text(el, ("title",)))
            link = ""
            for ch in el:
                if local(ch.tag) == "link":
                    href = ch.attrib.get("href", "")
                    if href:
                        link = href
                        break
            desc = clean_text(find_child_text(el, ("summary", "content")))
            pub = parse_date(find_child_text(el, ("published", "updated")))
            doi = normalize_doi(find_child_text(el, ("doi",))) or extract_doi_from_url(link)
            if title:
                items.append({
                    "title": title,
                    "link": link,
                    "abstract": desc,
                    "published_at": pub,
                    "doi": doi,
                })
    return items


def format_crossref_date(msg: dict[str, Any]) -> str:
    for field in ("published-online", "published-print", "published", "issued", "created"):
        parts = msg.get(field, {}).get("date-parts", [])
        if parts and parts[0]:
            dp = parts[0]
            y = dp[0]
            m = dp[1] if len(dp) > 1 else 1
            d = dp[2] if len(dp) > 2 else 1
            return f"{y:04d}-{m:02d}-{d:02d}"
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def format_crossref_authors(authors: list[dict[str, Any]] | None) -> str:
    if not authors:
        return ""
    names = []
    for a in authors[:3]:
        fam = a.get("family", "")
        giv = a.get("given", "")
        names.append(f"{giv} {fam}".strip() if giv else fam)
    suffix = " et al." if len(authors) > 3 else ""
    return ", ".join(n for n in names if n) + suffix


def fetch_openalex_journal(issn: str, rows: int, api_key: str) -> list[dict[str, Any]]:
    params = {
        "filter": f"primary_location.source.issn:{issn}",
        "sort": "publication_date:desc",
        "per-page": str(rows),
        "select": "doi,title,publication_date,authorships,abstract_inverted_index,open_access,biblio",
    }
    if api_key:
        params["api_key"] = api_key
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    payload = json.loads(http_get_bytes(url, timeout=15).decode("utf-8"))
    out: list[dict[str, Any]] = []
    for w in payload.get("results", []):
        title = clean_text(w.get("title"))
        if not title:
            continue
        doi = normalize_doi(w.get("doi"))
        oa = w.get("open_access") or {}
        bib = w.get("biblio") or {}
        authors = []
        for au in (w.get("authorships") or [])[:3]:
            dn = (au.get("author") or {}).get("display_name")
            if dn:
                authors.append(dn)
        auth_str = (", ".join(authors) + " et al.") if len(w.get("authorships") or []) > 3 else ", ".join(authors)
        out.append({
            "doi": doi,
            "title": title,
            "authors": auth_str,
            "volume": str(bib.get("volume") or ""),
            "issue": str(bib.get("issue") or ""),
            "published_at": parse_date(w.get("publication_date")),
            "abstract": reconstruct_openalex_abstract(w.get("abstract_inverted_index")),
            "url": f"https://doi.org/{doi}" if doi else "",
            "is_oa": 1 if oa.get("is_oa") else 0,
            "oa_url": oa.get("oa_url") or "",
        })
    return out


def fetch_crossref_journal(issn: str, rows: int) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "rows": str(rows),
        "sort": "published",
        "order": "desc",
        "mailto": POLITE_MAIL,
    })
    url = f"https://api.crossref.org/journals/{issn}/works?{params}"
    with CROSSREF_LOCK:
        time.sleep(0.35)
        raw = http_get_bytes(url, timeout=15)
    data = json.loads(raw.decode("utf-8"))
    out: list[dict[str, Any]] = []
    for w in data.get("message", {}).get("items", []):
        title_list = w.get("title") or []
        title = clean_text(title_list[0]) if title_list else ""
        if not title:
            continue
        doi = normalize_doi(w.get("DOI"))
        out.append({
            "doi": doi,
            "title": title,
            "authors": format_crossref_authors(w.get("author")),
            "volume": str(w.get("volume") or ""),
            "issue": str(w.get("issue") or ""),
            "published_at": format_crossref_date(w),
            "abstract": clean_text(w.get("abstract")),
            "url": w.get("URL") or (f"https://doi.org/{doi}" if doi else ""),
            "is_oa": 0,
            "oa_url": "",
        })
    return out


def fetch_one_journal(j: dict[str, Any], api_key: str) -> tuple[str, list[dict[str, Any]]]:
    by_norm: dict[str, dict[str, Any]] = {}
    rows_n = min(int(j.get("crossref_rows", 25)), 25)

    def merge_item(src: dict[str, Any]) -> None:
        nt = norm_title(src["title"])
        if not nt:
            return
        if nt not in by_norm:
            by_norm[nt] = {
                "doi": src.get("doi", ""),
                "journal_key": j["key"],
                "journal_short": j["short_name"],
                "category": j["category"],
                "filter_mode": j["filter_mode"],
                "title": src["title"],
                "authors": src.get("authors", ""),
                "volume": src.get("volume", ""),
                "issue": src.get("issue", ""),
                "published_at": src.get("published_at", ""),
                "abstract": src.get("abstract", ""),
                "url": src.get("url", ""),
                "is_oa": src.get("is_oa", 0),
                "oa_url": src.get("oa_url", ""),
            }
            return
        cur = by_norm[nt]
        for fld in ("doi", "authors", "volume", "issue", "abstract", "url", "oa_url"):
            if not cur.get(fld) and src.get(fld):
                cur[fld] = src[fld]
        if src.get("is_oa"):
            cur["is_oa"] = 1

    # 1. OpenAlex (rich abstracts + DOI + OA)
    try:
        for item in fetch_openalex_journal(j["issn"], rows_n, api_key):
            merge_item(item)
    except Exception as exc:
        print(f"[WARN] OpenAlex {j['key']}: {exc}", file=sys.stderr, flush=True)

    # 2. Crossref polite pool (brand-new published items + volume/issue)
    try:
        for item in fetch_crossref_journal(j["issn"], 15):
            merge_item(item)
    except Exception as exc:
        print(f"[WARN] Crossref {j['key']}: {exc}", file=sys.stderr, flush=True)

    # 3. RSS (same-day online / Articles in Press, capped at 25 newest)
    if j.get("rss_url"):
        try:
            for r in parse_rss_feed(http_get_bytes(j["rss_url"], timeout=12))[:25]:
                merge_item({
                    "doi": r["doi"],
                    "title": r["title"],
                    "authors": r.get("authors", ""),
                    "published_at": r["published_at"],
                    "abstract": r["abstract"],
                    "url": r["link"] or (f"https://doi.org/{r['doi']}" if r["doi"] else ""),
                })
        except Exception as exc:
            print(f"[WARN] RSS {j['key']}: {exc}", file=sys.stderr, flush=True)

    print(f"[INFO] Fetched {j['key']}: {len(by_norm)} items", flush=True)
    return j["key"], list(by_norm.values())


def fetch_arxiv_batch(arxiv_cfg: dict[str, Any], kw_cfg: dict[str, list[str]]) -> list[dict[str, Any]]:
    if not arxiv_cfg.get("enabled"):
        return []
    cats = [str(c).strip() for c in arxiv_cfg.get("categories", []) if str(c).strip()]
    if not cats:
        return []
    max_res = min(int(arxiv_cfg.get("max_results", 80)), 120)
    min_score = int(arxiv_cfg.get("min_score", 2))
    q = "+OR+".join(f"cat:{urllib.parse.quote(c)}" for c in cats)
    url = (
        f"https://export.arxiv.org/api/query?search_query={q}"
        f"&sortBy=submittedDate&sortOrder=descending&max_results={max_res}"
    )
    out: list[dict[str, Any]] = []
    try:
        raw = http_get_bytes(url, timeout=20)
        root = ET.fromstring(raw)
    except Exception as exc:
        print(f"[WARN] arXiv fetch failed: {exc}", file=sys.stderr, flush=True)
        return out

    ns_atom = "{http://www.w3.org/2005/Atom}"
    ns_arxiv = "{http://arxiv.org/schemas/atom}"
    for entry in root.findall(f"{ns_atom}entry"):
        title = clean_text(entry.findtext(f"{ns_atom}title"))
        abstract = clean_text(entry.findtext(f"{ns_atom}summary"))
        if not title:
            continue
        score, _ = score_text(f"{title} {abstract}", kw_cfg)
        if score < min_score:
            continue
        raw_id = (entry.findtext(f"{ns_atom}id") or "").strip()
        m_id = re.search(r"arxiv\.org/abs/([^\s?#]+)", raw_id, flags=re.I)
        arxiv_id = re.sub(r"v\d+$", "", m_id.group(1)) if m_id else ""
        doi = normalize_doi(entry.findtext(f"{ns_arxiv}doi")) or (f"10.48550/arXiv.{arxiv_id}" if arxiv_id else "")
        pcat_el = entry.find(f"{ns_arxiv}primary_category")
        primary_cat = pcat_el.attrib.get("term", "") if pcat_el is not None else ""
        if not primary_cat:
            cat_el = entry.find(f"{ns_atom}category")
            primary_cat = cat_el.attrib.get("term", "arXiv") if cat_el is not None else "arXiv"

        authors_list = [clean_text(au.findtext(f"{ns_atom}name")) for au in entry.findall(f"{ns_atom}author")]
        authors_list = [a for a in authors_list if a]
        if len(authors_list) > 3:
            authors_str = ", ".join(authors_list[:3]) + " et al."
        else:
            authors_str = ", ".join(authors_list)

        pub_date = parse_date(entry.findtext(f"{ns_atom}published"))
        comment = clean_text(entry.findtext(f"{ns_arxiv}comment"))
        abs_url = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else raw_id
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}" if arxiv_id else ""
        html_url = f"https://arxiv.org/html/{arxiv_id}" if arxiv_id else ""
        out.append({
            "doi": doi,
            "journal_key": "ARXIV",
            "journal_short": f"arXiv · {primary_cat}",
            "category": "arxiv",
            "filter_mode": "keyword_filter",
            "title": title,
            "authors": authors_str,
            "volume": "arXiv",
            "issue": primary_cat,
            "published_at": pub_date,
            "abstract": abstract,
            "url": abs_url,
            "is_oa": 1,
            "oa_url": pdf_url,
            "comment": comment,
            "html_url": html_url,
        })
    print(f"[INFO] Fetched ARXIV ({len(cats)} cats): {len(out)} matched items", flush=True)
    return out


def _zh_hash(text: str) -> str:
    return hashlib.sha1(f"zh-CN\0{text.strip()}".encode("utf-8")).hexdigest()


def _extract_translation_map(content: str, expected_n: int) -> dict[int, str]:
    """Extract translated {idx: zh} pairs, preferring the final valid translated JSON block."""
    decoder = json.JSONDecoder()
    candidates: list[dict[int, str]] = []
    pos = 0
    while True:
        idx = content.find("{", pos)
        if idx == -1:
            break
        try:
            obj, end_idx = decoder.raw_decode(content, idx)
        except json.JSONDecodeError:
            pos = idx + 1
            continue
        pos = max(idx + 1, end_idx)
        if not isinstance(obj, dict):
            continue
        parsed: dict[int, str] = {}
        for k, v in obj.items():
            ks = str(k).strip()
            if ks.isdigit():
                ki = int(ks)
                vs = re.sub(r"\s+", " ", str(v or "")).strip()
                if 0 <= ki < expected_n and vs:
                    parsed[ki] = vs
        if parsed:
            candidates.append(parsed)

    if not candidates:
        return {}
    # Prefer the last candidate that has CJK characters (skips echoed English JSON blocks)
    for cand in reversed(candidates):
        if any(re.search(r"[\u4e00-\u9fff]", v) for v in cand.values()):
            return cand
    return candidates[-1]


def _zhipu_translate_batch(
    texts: list[str],
    api_key: str,
    model: str,
    skip_models: set[str] | None = None,
) -> tuple[dict[int, str], str]:
    if not api_key or not texts:
        return {}, ""
    skip = skip_models if skip_models is not None else set()
    numbered = {str(i): t for i, t in enumerate(texts)}
    prompt = (
        f"请将下面 JSON 对象中的 {len(texts)} 段英文科研文本精准翻译为地道简体中文。"
        "保留化学式、缩写、数字和单位（如 mg/L、μg/L、LOD、%）。"
        f'严禁复述英文原文、严禁输出 Markdown 代码块或任何解释，只输出一个合法 JSON 对象（键名为 "0" 到 "{len(texts) - 1}"）：\n'
        + json.dumps(numbered, ensure_ascii=False)
    )
    models_to_try = [model]
    if model != "glm-4-flash":
        models_to_try.append("glm-4-flash")

    for m_name in models_to_try:
        if m_name in skip:
            continue
        max_attempts = 2 if m_name == "glm-4-flash" else 1
        for attempt in range(max_attempts):
            payload = json.dumps({
                "model": m_name,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "thinking": {"type": "disabled"},
                "max_tokens": 4096,
            }, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                "https://open.bigmodel.cn/api/paas/v4/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                    "User-Agent": UA,
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
                parsed = _extract_translation_map(content, len(texts))
                if parsed:
                    return parsed, f"zhipu:{m_name}"
                break
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="ignore")[:160]
                print(f"[WARN] Zhipu ({m_name}) HTTP {exc.code}: {err_body}", file=sys.stderr, flush=True)
                if exc.code in (401, 403):
                    skip.add(m_name)
                    break
                if exc.code == 429:
                    if m_name != "glm-4-flash":
                        # Switch immediately to glm-4-flash for the remainder of this run
                        skip.add(m_name)
                        break
                    if attempt + 1 < max_attempts:
                        time.sleep(2.5)
                        continue
                break
            except Exception as exc:
                print(f"[WARN] Zhipu ({m_name}) failed: {exc}", file=sys.stderr, flush=True)
                break
    return {}, ""


def _mymemory_translate_one(text: str) -> str:
    clean_t = re.sub(r"\s+", " ", (text or "").strip())
    if not clean_t:
        return ""
    snippet = clean_t[:480]
    params = urllib.parse.urlencode({
        "q": snippet,
        "langpair": "en|zh-CN",
        "de": POLITE_MAIL,
    })
    url = f"https://api.mymemory.translated.net/get?{params}"
    try:
        res = json.loads(http_get_bytes(url, timeout=10).decode("utf-8"))
        if int(res.get("responseStatus", 0)) == 200:
            zh = (res.get("responseData") or {}).get("translatedText", "").strip()
            if zh and "MYMEMORY WARNING" not in zh.upper():
                return zh
    except Exception as exc:
        print(f"[WARN] MyMemory failed: {exc}", file=sys.stderr, flush=True)
    return ""


def _build_adaptive_batches(items: list[str], max_items: int = 10, max_chars: int = 2200) -> list[list[str]]:
    batches: list[list[str]] = []
    cur: list[str] = []
    cur_chars = 0
    for it in items:
        it_len = len(it)
        if cur and (len(cur) >= max_items or cur_chars + it_len > max_chars):
            batches.append(cur)
            cur = []
            cur_chars = 0
        cur.append(it)
        cur_chars += it_len
    if cur:
        batches.append(cur)
    return batches


def translate_and_cache(
    conn: sqlite3.Connection,
    texts: list[str],
    now_str: str,
    max_new: int = 2500,
    deadline_sec: float = 900.0,
) -> dict[str, str]:
    result: dict[str, str] = {}
    uniq_todo: list[str] = []
    seen_req: set[str] = set()
    for raw in texts:
        t = re.sub(r"\s+", " ", (raw or "").strip())
        if not t or t in seen_req:
            continue
        seen_req.add(t)
        h = _zh_hash(t)
        row = conn.execute("SELECT zh FROM translations WHERE h = ?", (h,)).fetchone()
        if row and row[0]:
            result[t] = row[0]
        else:
            uniq_todo.append(t)

    todo = uniq_todo[:max_new]
    if not todo:
        return result

    zhipu_key = os.environ.get("ZHIPU_API_KEY", "").strip()
    zhipu_model = os.environ.get("ZHIPU_MODEL", "glm-4.7-flash").strip() or "glm-4.7-flash"
    deadline = time.monotonic() + deadline_sec
    skip_models: set[str] = set()
    batches = _build_adaptive_batches(todo)

    def _save_batch_result(batch: list[str], translated_map: dict[int, str], provider: str) -> None:
        for idx_in_batch, src_t in enumerate(batch):
            zh = translated_map.get(idx_in_batch, "")
            item_provider = provider
            if not zh and time.monotonic() <= deadline:
                zh = _mymemory_translate_one(src_t)
                item_provider = "mymemory"
                time.sleep(0.15)
            if zh:
                conn.execute(
                    "INSERT OR REPLACE INTO translations (h, provider, zh, created_at) VALUES (?, ?, ?, ?)",
                    (_zh_hash(src_t), item_provider, zh, now_str),
                )
                result[src_t] = zh

    # Probe first batch sequentially so congested models (e.g. HTTP 429) get skipped before fanning out
    start_idx = 0
    if zhipu_key and batches and time.monotonic() <= deadline:
        t_map, prov = _zhipu_translate_batch(batches[0], zhipu_key, zhipu_model, skip_models)
        _save_batch_result(batches[0], t_map, prov)
        conn.commit()
        start_idx = 1

    remaining_batches = batches[start_idx:]
    if remaining_batches and time.monotonic() <= deadline:
        if zhipu_key:
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                for w_idx in range(0, len(remaining_batches), 8):
                    if time.monotonic() > deadline:
                        break
                    wave = remaining_batches[w_idx : w_idx + 8]
                    fut_map = {
                        pool.submit(_zhipu_translate_batch, b, zhipu_key, zhipu_model, skip_models): b
                        for b in wave
                    }
                    for fut in concurrent.futures.as_completed(fut_map):
                        b = fut_map[fut]
                        try:
                            t_map, prov = fut.result()
                        except Exception:
                            t_map, prov = {}, ""
                        _save_batch_result(b, t_map, prov)
                    conn.commit()
        else:
            for b in remaining_batches:
                if time.monotonic() > deadline:
                    break
                _save_batch_result(b, {}, "")
            conn.commit()
    return result


def enrich_openalex_batch(dois: list[str], api_key: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    clean_dois = [normalize_doi(d) for d in dois if d]
    for i in range(0, len(clean_dois), 25):
        chunk = clean_dois[i : i + 25]
        flt = "|".join(f"https://doi.org/{d}" for d in chunk)
        params = {
            "filter": f"doi:{flt}",
            "per-page": "25",
            "select": "doi,abstract_inverted_index,open_access,authorships",
        }
        if api_key:
            params["api_key"] = api_key
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        try:
            payload = json.loads(http_get_bytes(url, timeout=15).decode("utf-8"))
        except Exception as exc:
            print(f"[WARN] OpenAlex batch failed: {exc}", file=sys.stderr, flush=True)
            continue
        for w in payload.get("results", []):
            d = normalize_doi(w.get("doi"))
            if not d:
                continue
            oa = w.get("open_access") or {}
            authors = []
            for au in (w.get("authorships") or [])[:3]:
                dn = (au.get("author") or {}).get("display_name")
                if dn:
                    authors.append(dn)
            auth_str = (", ".join(authors) + " et al.") if len(w.get("authorships") or []) > 3 else ", ".join(authors)
            result[d] = {
                "abstract": reconstruct_openalex_abstract(w.get("abstract_inverted_index")),
                "is_oa": 1 if oa.get("is_oa") else 0,
                "oa_url": oa.get("oa_url") or "",
                "authors": auth_str,
            }
    return result


def score_text(text: str, kw_cfg: dict[str, list[str]]) -> tuple[int, list[str]]:
    low = text.lower()
    score = 0
    matched: list[str] = []
    for grp, weight in (("high_3", 3), ("mid_2", 2), ("low_1", 1)):
        for term in kw_cfg.get(grp, []):
            if term.lower() in low:
                score += weight
                matched.append(term)
    for neg in kw_cfg.get("negative_3", []):
        if neg.lower() in low:
            score -= 3
    seen = set()
    uniq = [t for t in matched if not (t in seen or seen.add(t))]
    return score, uniq[:8]


def make_uid(doi: str, title: str) -> str:
    if doi:
        return f"doi:{doi}"
    return "title:" + hashlib.sha1(norm_title(title).encode("utf-8")).hexdigest()[:16]


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS articles (
            uid TEXT PRIMARY KEY,
            doi TEXT,
            journal_key TEXT NOT NULL,
            journal_short TEXT NOT NULL,
            category TEXT NOT NULL,
            filter_mode TEXT NOT NULL,
            title TEXT NOT NULL,
            authors TEXT DEFAULT '',
            volume TEXT DEFAULT '',
            issue TEXT DEFAULT '',
            published_at TEXT NOT NULL,
            abstract TEXT DEFAULT '',
            url TEXT DEFAULT '',
            is_oa INTEGER DEFAULT 0,
            oa_url TEXT DEFAULT '',
            score INTEGER DEFAULT 0,
            matched_tags TEXT DEFAULT '[]',
            starred INTEGER DEFAULT 0,
            fetched_at TEXT NOT NULL,
            extra_json TEXT DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_articles_pub ON articles(published_at DESC);
        CREATE TABLE IF NOT EXISTS news (
            uid TEXT PRIMARY KEY,
            source_key TEXT NOT NULL,
            source_name TEXT NOT NULL,
            title TEXT NOT NULL,
            link TEXT NOT NULL,
            summary TEXT DEFAULT '',
            published_at TEXT NOT NULL,
            score INTEGER DEFAULT 0,
            matched_tags TEXT DEFAULT '[]',
            fetched_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_news_pub ON news(published_at DESC);
        CREATE TABLE IF NOT EXISTS translations (
            h TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            zh TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    try:
        conn.execute("ALTER TABLE articles ADD COLUMN extra_json TEXT DEFAULT '{}'")
    except sqlite3.OperationalError:
        pass
    conn.commit()


def run() -> dict[str, int]:
    t0 = time.monotonic()
    load_env(ENV_PATH)
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    token = os.environ.get("JOURNAL_HUB_TOKEN", "").strip()
    hub_root = Path(os.environ.get("JOURNAL_HUB_ROOT", "/var/www/journal-hub"))
    out_dir = hub_root / (f"hub-{token}" if token else "public")
    out_dir.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    now_str = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    kw_cfg = cfg["keywords"]

    candidates: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(fetch_one_journal, j, api_key) for j in cfg["journals"]]
        for fut in concurrent.futures.as_completed(futs):
            _, items = fut.result()
            candidates.extend(items)
    candidates.extend(fetch_arxiv_batch(cfg.get("arxiv", {}), kw_cfg))

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    # Index existing articles by uid AND by normalized title so RSS-only entries can be upgraded
    existing_by_uid: dict[str, tuple[str, str]] = {}
    uid_by_norm: dict[str, str] = {}
    for uid, title, abstract in conn.execute("SELECT uid, title, abstract FROM articles"):
        existing_by_uid[uid] = (title, abstract or "")
        uid_by_norm[norm_title(title)] = uid

    need_oa_dois = [c["doi"] for c in candidates if c["doi"] and not c.get("abstract") and c.get("category") != "arxiv"]
    oa_map = enrich_openalex_batch(need_oa_dois, api_key)

    def build_extra(title: str, abstract: str, comment: str = "", html_url: str = "") -> str:
        g = glance.analyze(title, abstract, comment)
        if html_url:
            g["html_url"] = html_url
        return json.dumps(g, ensure_ascii=False)

    new_articles = 0
    updated_abstracts = 0
    for c in candidates:
        info = oa_map.get(c["doi"], {})
        abstract = c.get("abstract") or info.get("abstract", "")
        authors = c.get("authors") or info.get("authors", "")
        is_oa = c.get("is_oa", 0) or info.get("is_oa", 0)
        oa_url = c.get("oa_url") or info.get("oa_url", "")
        uid = make_uid(c["doi"], c["title"])
        nt = norm_title(c["title"])

        matched_uid = uid if uid in existing_by_uid else uid_by_norm.get(nt)
        if matched_uid:
            # Backfill abstract/doi/authors/OA if previously missing
            _, old_abs = existing_by_uid[matched_uid]
            if not old_abs and abstract:
                score, tags = score_text(f"{c['title']} {abstract}", kw_cfg)
                starred = 1 if score >= 3 else 0
                extra_s = build_extra(c["title"], abstract, c.get("comment", ""), c.get("html_url", ""))
                conn.execute(
                    """
                    UPDATE articles SET
                        doi = COALESCE(NULLIF(doi, ''), ?),
                        authors = COALESCE(NULLIF(authors, ''), ?),
                        abstract = ?,
                        is_oa = MAX(is_oa, ?),
                        oa_url = COALESCE(NULLIF(oa_url, ''), ?),
                        score = ?,
                        matched_tags = ?,
                        starred = ?,
                        extra_json = ?
                    WHERE uid = ?
                    """,
                    (
                        c["doi"], authors, abstract, is_oa, oa_url, score,
                        json.dumps(tags, ensure_ascii=False), starred, extra_s, matched_uid,
                    ),
                )
                existing_by_uid[matched_uid] = (c["title"], abstract)
                updated_abstracts += 1
            continue

        score, tags = score_text(f"{c['title']} {abstract}", kw_cfg)
        starred = 1 if score >= 3 else 0
        extra_s = build_extra(c["title"], abstract, c.get("comment", ""), c.get("html_url", ""))
        conn.execute(
            """
            INSERT OR IGNORE INTO articles
            (uid, doi, journal_key, journal_short, category, filter_mode, title, authors,
             volume, issue, published_at, abstract, url, is_oa, oa_url, score, matched_tags, starred, fetched_at, extra_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid, c["doi"], c["journal_key"], c["journal_short"], c["category"],
                c["filter_mode"], c["title"], authors, c["volume"], c["issue"],
                c["published_at"], abstract, c["url"], is_oa, oa_url,
                score, json.dumps(tags, ensure_ascii=False), starred, now_str, extra_s,
            ),
        )
        existing_by_uid[uid] = (c["title"], abstract)
        uid_by_norm[nt] = uid
        new_articles += 1

    # Lazy-backfill PaperScroll-style glance analysis for existing rows
    for r_uid, r_title, r_abs in conn.execute(
        "SELECT uid, title, abstract FROM articles WHERE extra_json IS NULL OR extra_json = '{}'"
    ).fetchall():
        conn.execute(
            "UPDATE articles SET extra_json = ? WHERE uid = ?",
            (build_extra(r_title, r_abs or ""), r_uid),
        )

    existing_news = {r[0] for r in conn.execute("SELECT uid FROM news")}
    new_news = 0
    for nf in cfg["news_feeds"]:
        try:
            rows = parse_rss_feed(http_get_bytes(nf["url"], timeout=12))
            for r in rows:
                uid = "news:" + hashlib.sha1((r["link"] or r["title"]).encode("utf-8")).hexdigest()[:16]
                if uid in existing_news:
                    continue
                score, tags = score_text(f"{r['title']} {r['abstract']}", kw_cfg)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO news
                    (uid, source_key, source_name, title, link, summary, published_at, score, matched_tags, fetched_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        uid, nf["key"], nf["name"], r["title"], r["link"],
                        r["abstract"], r["published_at"], score,
                        json.dumps(tags, ensure_ascii=False), now_str,
                    ),
                )
                existing_news.add(uid)
                new_news += 1
        except Exception as exc:
            print(f"[WARN] News failed for {nf['key']}: {exc}", file=sys.stderr, flush=True)

    conn.commit()
    cache_article_figures(conn, out_dir, now_str[:10])
    export_all(conn, cfg, out_dir, now_str)
    conn.close()
    elapsed = round(time.monotonic() - t0, 2)
    return {"new_articles": new_articles, "updated_abstracts": updated_abstracts, "new_news": new_news, "elapsed_sec": elapsed}


def _download_fig(img_url: str, dest_stem: Path) -> str:
    if not img_url:
        return ""
    try:
        req = urllib.request.Request(img_url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=12) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            data = resp.read(2_600_000)
        if len(data) < 3072 or len(data) > 2_500_000:
            return ""
        ext = ""
        if "png" in ctype or img_url.lower().split("?")[0].endswith(".png"):
            ext = "png"
        elif "webp" in ctype or img_url.lower().split("?")[0].endswith(".webp"):
            ext = "webp"
        elif "jpeg" in ctype or "jpg" in ctype or img_url.lower().split("?")[0].endswith((".jpg", ".jpeg")):
            ext = "jpg"
        if not ext:
            return ""
        out_path = dest_stem.with_suffix(f".{ext}")
        out_path.write_bytes(data)
        return f"figs/{out_path.name}"
    except Exception:
        return ""


def cache_article_figures(
    conn: sqlite3.Connection, out_dir: Path, today_str: str, max_fetch: int = 25, budget_sec: float = 25.0
) -> int:
    figs_dir = out_dir / "figs"
    figs_dir.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + budget_sec
    rows = conn.execute(
        """
        SELECT uid, category, journal_key, doi, url, oa_url, extra_json
        FROM articles
        WHERE published_at <= ?
          AND (category = 'arxiv' OR journal_key = 'NComms' OR oa_url LIKE '%arxiv.org%')
        ORDER BY (CASE WHEN category='arxiv' THEN 0 ELSE 1 END), published_at DESC, score DESC
        LIMIT 80
        """,
        (today_str,),
    ).fetchall()

    cached = 0
    for uid, cat, jkey, doi, url, oa_url, ex_raw in rows:
        if cached >= max_fetch or time.monotonic() > deadline:
            break
        try:
            ex = json.loads(ex_raw or "{}")
        except Exception:
            ex = {}
        if ex.get("fig") or ex.get("fig_tried"):
            continue

        img_url = ""
        arx_m = re.search(r"arxiv\.org/(?:abs|pdf|html)/([^\s/?#]+)", f"{url or ''} {oa_url or ''}", flags=re.I)
        if arx_m:
            arx_id = re.sub(r"(\.pdf|v\d+)$", "", arx_m.group(1), flags=re.I)
            html_u = f"https://arxiv.org/html/{arx_id}"
            try:
                req = urllib.request.Request(html_u, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=8) as r:
                    final_u = r.geturl()
                    raw_html = r.read(1_600_000).decode("utf-8", "ignore")
                img_url = glance.extract_arxiv_fig_url(raw_html, final_u)
            except Exception:
                img_url = ""
        elif jkey == "NComms" and (doi or url):
            art_u = url if "nature.com" in (url or "") else f"https://doi.org/{doi}"
            try:
                raw_html = http_get_bytes(art_u, timeout=8)[:650_000].decode("utf-8", "ignore")
                m_fig = re.search(
                    r'(https://media\.springernature\.com/[^"\'\s<>]+_Fig1_HTML\.(?:png|jpg|webp))',
                    raw_html,
                    flags=re.I,
                )
                if m_fig:
                    img_url = m_fig.group(1)
                else:
                    m_og = re.search(
                        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
                        raw_html,
                        flags=re.I,
                    )
                    if m_og and "rss.png" not in m_og.group(1) and "springernature.com" in m_og.group(1):
                        img_url = m_og.group(1)
            except Exception:
                img_url = ""

        stem = figs_dir / hashlib.sha1(uid.encode("utf-8")).hexdigest()[:16]
        fig_rel = _download_fig(img_url, stem) if img_url else ""
        if fig_rel:
            ex["fig"] = fig_rel
            cached += 1
        ex["fig_tried"] = True
        conn.execute("UPDATE articles SET extra_json = ? WHERE uid = ?", (json.dumps(ex, ensure_ascii=False), uid))
    conn.commit()
    return cached


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def row_to_article(r: sqlite3.Row, zh_map: dict[str, str] | None = None) -> dict[str, Any]:
    zm = zh_map or {}
    try:
        extra = json.loads(r["extra_json"] or "{}") if "extra_json" in r.keys() else {}
    except Exception:
        extra = {}
    if not extra and r["title"]:
        extra = glance.analyze(r["title"], r["abstract"] or "")
    t_clean = _norm_ws(r["title"])
    p_clean = _norm_ws(extra.get("problem", ""))
    m_clean = _norm_ws(extra.get("method", ""))
    res_clean = _norm_ws(extra.get("result", ""))
    abs_clean = _norm_ws((r["abstract"] or "")[:600])
    zh_obj = {
        "title": zm.get(t_clean, ""),
        "problem": zm.get(p_clean, ""),
        "method": zm.get(m_clean, ""),
        "result": zm.get(res_clean, ""),
        "abstract": zm.get(abs_clean, ""),
    }
    return {
        "uid": r["uid"],
        "doi": r["doi"],
        "journal_key": r["journal_key"],
        "journal_short": r["journal_short"],
        "category": r["category"],
        "filter_mode": r["filter_mode"],
        "title": r["title"],
        "authors": r["authors"],
        "volume": r["volume"],
        "issue": r["issue"],
        "published_at": r["published_at"],
        "abstract": r["abstract"],
        "url": r["url"],
        "is_oa": bool(r["is_oa"]),
        "oa_url": r["oa_url"],
        "score": r["score"],
        "matched_tags": json.loads(r["matched_tags"] or "[]"),
        "starred": bool(r["starred"]),
        "glance": {
            "problem": extra.get("problem", ""),
            "method": extra.get("method", ""),
            "result": extra.get("result", ""),
            "roles": extra.get("roles", {}),
            "sents": extra.get("sents", []),
            "name": extra.get("name", ""),
            "kinds": extra.get("kinds", []),
            "code": extra.get("code", []),
            "project": extra.get("project", []),
            "html_url": extra.get("html_url", ""),
        },
        "fig": extra.get("fig", ""),
        "zh": zh_obj,
    }


def export_all(conn: sqlite3.Connection, cfg: dict[str, Any], out_dir: Path, now_str: str) -> None:
    conn.row_factory = sqlite3.Row
    today_str = now_str[:10]
    art_rows = conn.execute(
        "SELECT * FROM articles WHERE published_at <= ? ORDER BY (CASE WHEN abstract!='' THEN 0 ELSE 1 END), published_at DESC, score DESC LIMIT 450",
        (today_str,),
    ).fetchall()
    news_rows = conn.execute(
        "SELECT * FROM news WHERE published_at <= ? ORDER BY published_at DESC, score DESC LIMIT 80",
        (today_str,),
    ).fetchall()
    total_articles = conn.execute("SELECT COUNT(*) FROM articles WHERE published_at <= ?", (today_str,)).fetchone()[0]
    starred_articles = conn.execute("SELECT COUNT(*) FROM articles WHERE published_at <= ? AND starred = 1", (today_str,)).fetchone()[0]
    arxiv_articles = conn.execute("SELECT COUNT(*) FROM articles WHERE published_at <= ? AND category = 'arxiv'", (today_str,)).fetchone()[0]
    total_news = conn.execute("SELECT COUNT(*) FROM news WHERE published_at <= ?", (today_str,)).fetchone()[0]

    # Collect prioritized English texts for full webpage coverage (Zhipu primary -> MyMemory fallback)
    def _row_extra(row: sqlite3.Row) -> dict[str, Any]:
        try:
            ex_obj = json.loads(row["extra_json"] or "{}") if "extra_json" in row.keys() else {}
        except Exception:
            ex_obj = {}
        if not ex_obj and row["title"]:
            ex_obj = glance.analyze(row["title"], row["abstract"] or "")
        return ex_obj

    trans_queue: list[str] = []
    # Layer 1: ALL exported article & news titles so no card/list stays untranslated
    for r in art_rows:
        trans_queue.append(r["title"])
    for r in news_rows:
        trans_queue.append(r["title"])

    # Layer 2: Priority articles (with figures / starred) P/M/R or abstract + all news summaries
    fig_rows = [r for r in art_rows if '"fig":' in (r["extra_json"] or "")]
    starred_rows = [r for r in art_rows if r["starred"] and r not in fig_rows]
    rest_rows = [r for r in art_rows if r not in fig_rows and r not in starred_rows]

    def _enqueue_body(row: sqlite3.Row) -> None:
        ex = _row_extra(row)
        has_pmr = any(ex.get(k) for k in ("problem", "method", "result"))
        for k in ("problem", "method", "result"):
            if ex.get(k):
                trans_queue.append(ex[k])
        if not has_pmr and row["abstract"]:
            trans_queue.append(row["abstract"][:600])

    for r in (fig_rows + starred_rows):
        _enqueue_body(r)
    for r in news_rows:
        if r["summary"]:
            trans_queue.append(r["summary"][:350])
    # Layer 3: Remaining exported articles' P/M/R or abstracts
    for r in rest_rows:
        _enqueue_body(r)

    zh_map = translate_and_cache(conn, trans_queue, now_str, max_new=2500, deadline_sec=900.0)

    jname_map = {j["key"]: j["name"] for j in cfg["journals"]}
    jname_map["ARXIV"] = "arXiv Robotics, Control & AI"
    articles = []
    for r in art_rows:
        art = row_to_article(r, zh_map)
        art["journal_name"] = jname_map.get(art["journal_key"], art["journal_short"])
        articles.append(art)
    news = [
        {
            "uid": r["uid"],
            "source_key": r["source_key"],
            "source_name": r["source_name"],
            "title": r["title"],
            "title_zh": zh_map.get(_norm_ws(r["title"]), ""),
            "link": r["link"],
            "summary": r["summary"],
            "summary_zh": zh_map.get(_norm_ws((r["summary"] or "")[:350]), ""),
            "published_at": r["published_at"],
            "score": r["score"],
            "matched_tags": json.loads(r["matched_tags"] or "[]"),
        }
        for r in news_rows
    ]

    sources = [{"key": j["key"], "label": f"{j['name']} ({j['short_name']})"} for j in cfg["journals"]]
    if cfg.get("arxiv", {}).get("enabled"):
        sources.append({"key": "ARXIV", "label": "arXiv (机器人/控制/视觉/传感)"})
    sources += [{"key": n["key"], "label": n["name"]} for n in cfg["news_feeds"]]

    data_payload = {
        "generated_at": now_str,
        "stats": {
            "total_articles": total_articles,
            "starred_articles": starred_articles,
            "arxiv_articles": arxiv_articles,
            "total_news": total_news,
        },
        "sources": sources,
        "articles": articles,
        "news": news,
    }
    (out_dir / "data.json").write_text(json.dumps(data_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "index.html").write_text(TEMPLATE_HTML.read_text(encoding="utf-8"), encoding="utf-8")
    for asset_name in ("stylekit-bridge.js", "stylekit-themes.json"):
        asset_src = TEMPLATE_HTML.parent / asset_name
        if asset_src.is_file():
            shutil.copy2(asset_src, out_dir / asset_name)
    manifest = {
        "name": "期刊日报",
        "short_name": "期刊日报",
        "start_url": "./index.html",
        "display": "standalone",
        "background_color": "#f6f8f7",
        "theme_color": "#0f6b3e",
    }
    (out_dir / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "status.json").write_text(
        json.dumps({"papers": total_articles, "starred": starred_articles, "generated_at": now_str}, ensure_ascii=False),
        encoding="utf-8",
    )

    # Prefer articles WITH abstracts for NotebookLM & digest
    curated_articles = [a for a in articles if a["starred"] and a["abstract"]][:40]
    if len(curated_articles) < 15:
        extra = [a for a in articles if a["starred"] and a not in curated_articles][: 40 - len(curated_articles)]
        curated_articles.extend(extra)
    curated_news = [n for n in news if n["score"] >= 2][:15] or news[:10]

    digest_payload = {
        "generated_at": now_str,
        "articles": curated_articles,
        "news": curated_news,
    }
    (out_dir / "digest_latest.json").write_text(json.dumps(digest_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [f"# 顶刊精选与前沿新闻追踪（更新于 {now_str}）\n"]
    md_lines.append("## 一、高相关科研论文推荐\n")
    for idx, a in enumerate(curated_articles, 1):
        md_lines.append(f"### {idx}. [{a['journal_short']}] {a['title']}")
        md_lines.append(f"- 日期：{a['published_at']} ｜ 相关性评分：{a['score']} ｜ 命中词：{', '.join(a['matched_tags']) or '核心刊收录'}")
        if a["authors"]:
            md_lines.append(f"- 作者：{a['authors']}")
        if a["doi"]:
            md_lines.append(f"- DOI：`{a['doi']}` ｜ 链接：{a['url']}")
        if a["abstract"]:
            md_lines.append(f"- 摘要：{a['abstract']}")
        md_lines.append("")

    md_lines.append("## 二、环境前沿动态\n")
    for idx, n in enumerate(curated_news, 1):
        md_lines.append(f"### {idx}. [{n['source_name']}] {n['title']}")
        md_lines.append(f"- 日期：{n['published_at']} ｜ 链接：{n['link']}")
        if n["summary"]:
            md_lines.append(f"- 简介：{n['summary']}")
        md_lines.append("")
    (out_dir / "digest_latest.md").write_text("\n".join(md_lines), encoding="utf-8")

    rss_items = []
    for a in [x for x in articles if x["filter_mode"] == "all" or x["starred"]][:60]:
        link = html.escape(a["url"] or f"https://doi.org/{a['doi']}")
        prefix = "[★] " if a["starred"] else ""
        title = html.escape(f"[{a['journal_short']}] {prefix}{a['title']}")
        desc = html.escape(f"Authors: {a['authors']} | DOI: {a['doi']} | Tags: {', '.join(a['matched_tags'])}\n\n{a['abstract']}")
        guid = html.escape(a["uid"])
        rss_items.append(
            f"<item><title>{title}</title><link>{link}</link><guid isPermaLink=\"false\">{guid}</guid>"
            f"<pubDate>{a['published_at']}</pubDate><description>{desc}</description></item>"
        )
    rss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        '<title>科研文献雷达（6环境 + 4硬件）</title>'
        '<link>https://api.crossref.org</link>'
        '<description>Automated TOC digest for Environmental Equipment &amp; Emerging Contaminants</description>'
        + "".join(rss_items)
        + "</channel></rss>\n"
    )
    (out_dir / "feed.xml").write_text(rss_xml, encoding="utf-8")

    all_rows = conn.execute("SELECT * FROM articles WHERE published_at <= ? ORDER BY published_at DESC, score DESC", (today_str,)).fetchall()
    for old_md in ARCHIVE_DIR.glob("*.md"):
        old_md.unlink()
    buckets: dict[str, list[dict[str, Any]]] = {}
    for r in all_rows:
        art = row_to_article(r)
        ym = (art["published_at"] or "unknown")[:7]
        fname = f"{art['journal_key']}_{ym}.md"
        buckets.setdefault(fname, []).append(art)
    for fname, arts in buckets.items():
        lines = [f"# {arts[0]['journal_short']} 归档（{fname.rsplit('_', 1)[-1][:-3]}）\n"]
        for i, a in enumerate(arts, 1):
            star = " ★" if a["starred"] else ""
            lines.append(f"## {i}. {a['title']}{star}")
            lines.append(f"- DOI: `{a['doi']}` | 日期: {a['published_at']} | 作者: {a['authors']} | 评分: {a['score']}")
            if a["abstract"]:
                lines.append(f"- 摘要: {a['abstract']}")
            lines.append("")
        (ARCHIVE_DIR / fname).write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    if "--export-only" in sys.argv:
        load_env(ENV_PATH)
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        token = os.environ.get("JOURNAL_HUB_TOKEN", "").strip()
        hub_root = Path(os.environ.get("JOURNAL_HUB_ROOT", "/var/www/journal-hub"))
        out_dir = hub_root / (f"hub-{token}" if token else "public")
        out_dir.mkdir(parents=True, exist_ok=True)
        now_str = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
        conn = sqlite3.connect(str(DB_PATH))
        init_db(conn)
        export_all(conn, cfg, out_dir, now_str)
        conn.close()
        print(json.dumps({"export_only": True, "generated_at": now_str}, ensure_ascii=False))
    else:
        stats = run()
        print(json.dumps(stats, ensure_ascii=False))
