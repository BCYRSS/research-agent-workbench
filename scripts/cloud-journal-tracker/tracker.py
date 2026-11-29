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
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
DB_PATH = BASE_DIR / "data" / "archive.db"
ARCHIVE_DIR = BASE_DIR / "archive"
TEMPLATE_HTML = BASE_DIR / "templates" / "index.html"
ENV_PATH = Path("/etc/journal-tracker.env")
POLITE_MAIL = os.environ.get("CROSSREF_MAILTO", "research@example.com")
UA = f"JournalTracker/1.1 (mailto:{POLITE_MAIL})"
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
                desc = re.sub(r"^Publication date:.*?Author\(s\):[^\.]*\.?\s*", "", desc).strip()
                items.append({
                    "title": title,
                    "link": link,
                    "abstract": desc,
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
                    "published_at": r["published_at"],
                    "abstract": r["abstract"],
                    "url": r["link"] or (f"https://doi.org/{r['doi']}" if r["doi"] else ""),
                })
        except Exception as exc:
            print(f"[WARN] RSS {j['key']}: {exc}", file=sys.stderr, flush=True)

    print(f"[INFO] Fetched {j['key']}: {len(by_norm)} items", flush=True)
    return j["key"], list(by_norm.values())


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
            fetched_at TEXT NOT NULL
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
        """
    )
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

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    # Index existing articles by uid AND by normalized title so RSS-only entries can be upgraded
    existing_by_uid: dict[str, tuple[str, str]] = {}
    uid_by_norm: dict[str, str] = {}
    for uid, title, abstract in conn.execute("SELECT uid, title, abstract FROM articles"):
        existing_by_uid[uid] = (title, abstract or "")
        uid_by_norm[norm_title(title)] = uid

    need_oa_dois = [c["doi"] for c in candidates if c["doi"] and not c.get("abstract")]
    oa_map = enrich_openalex_batch(need_oa_dois, api_key)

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
                        starred = ?
                    WHERE uid = ?
                    """,
                    (c["doi"], authors, abstract, is_oa, oa_url, score, json.dumps(tags, ensure_ascii=False), starred, matched_uid),
                )
                existing_by_uid[matched_uid] = (c["title"], abstract)
                updated_abstracts += 1
            continue

        score, tags = score_text(f"{c['title']} {abstract}", kw_cfg)
        starred = 1 if score >= 3 else 0
        conn.execute(
            """
            INSERT OR IGNORE INTO articles
            (uid, doi, journal_key, journal_short, category, filter_mode, title, authors,
             volume, issue, published_at, abstract, url, is_oa, oa_url, score, matched_tags, starred, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid, c["doi"], c["journal_key"], c["journal_short"], c["category"],
                c["filter_mode"], c["title"], authors, c["volume"], c["issue"],
                c["published_at"], abstract, c["url"], is_oa, oa_url,
                score, json.dumps(tags, ensure_ascii=False), starred, now_str,
            ),
        )
        existing_by_uid[uid] = (c["title"], abstract)
        uid_by_norm[nt] = uid
        new_articles += 1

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
    export_all(conn, cfg, out_dir, now_str)
    conn.close()
    elapsed = round(time.monotonic() - t0, 2)
    return {"new_articles": new_articles, "updated_abstracts": updated_abstracts, "new_news": new_news, "elapsed_sec": elapsed}


def row_to_article(r: sqlite3.Row) -> dict[str, Any]:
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
    }


def export_all(conn: sqlite3.Connection, cfg: dict[str, Any], out_dir: Path, now_str: str) -> None:
    conn.row_factory = sqlite3.Row
    today_str = now_str[:10]
    art_rows = conn.execute(
        "SELECT * FROM articles WHERE published_at <= ? ORDER BY (CASE WHEN abstract!='' THEN 0 ELSE 1 END), published_at DESC, score DESC LIMIT 350",
        (today_str,),
    ).fetchall()
    news_rows = conn.execute(
        "SELECT * FROM news WHERE published_at <= ? ORDER BY published_at DESC, score DESC LIMIT 80",
        (today_str,),
    ).fetchall()
    total_articles = conn.execute("SELECT COUNT(*) FROM articles WHERE published_at <= ?", (today_str,)).fetchone()[0]
    starred_articles = conn.execute("SELECT COUNT(*) FROM articles WHERE published_at <= ? AND starred = 1", (today_str,)).fetchone()[0]
    total_news = conn.execute("SELECT COUNT(*) FROM news WHERE published_at <= ?", (today_str,)).fetchone()[0]

    articles = [row_to_article(r) for r in art_rows]
    news = [
        {
            "uid": r["uid"],
            "source_key": r["source_key"],
            "source_name": r["source_name"],
            "title": r["title"],
            "link": r["link"],
            "summary": r["summary"],
            "published_at": r["published_at"],
            "score": r["score"],
            "matched_tags": json.loads(r["matched_tags"] or "[]"),
        }
        for r in news_rows
    ]

    sources = [{"key": j["key"], "label": f"{j['short_name']} ({j['category']})"} for j in cfg["journals"]]
    sources += [{"key": n["key"], "label": n["name"]} for n in cfg["news_feeds"]]

    data_payload = {
        "generated_at": now_str,
        "stats": {
            "total_articles": total_articles,
            "starred_articles": starred_articles,
            "total_news": total_news,
        },
        "sources": sources,
        "articles": articles,
        "news": news,
    }
    (out_dir / "data.json").write_text(json.dumps(data_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "index.html").write_text(TEMPLATE_HTML.read_text(encoding="utf-8"), encoding="utf-8")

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
    stats = run()
    print(json.dumps(stats, ensure_ascii=False))
