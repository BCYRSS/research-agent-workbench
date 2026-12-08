#!/usr/bin/env python3
"""Push RIS / JSON / DOI bibliographic records directly to Zotero via Web API v3.

Uses only Python standard library. Never prints or echoes ZOTERO_API_KEY.
Automatically reads ZOTERO_API_KEY / ZOTERO_USER_ID from process env,
with Windows HKCU\\Environment registry fallback so newly set user env vars
take effect immediately without restarting the terminal/IDE.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from pathlib import Path

ZOTERO_API_BASE = "https://api.zotero.org"
USER_AGENT = "ResearchWorkbench-ZoteroPush/1.0"

ALLOWED_FIELDS = {
    "journalArticle": {
        "itemType", "title", "creators", "abstractNote", "publicationTitle",
        "volume", "issue", "pages", "date", "DOI", "ISSN", "url",
        "language", "shortTitle", "extra", "tags", "collections",
    },
    "conferencePaper": {
        "itemType", "title", "creators", "abstractNote", "proceedingsTitle",
        "conferenceName", "place", "publisher", "volume", "pages", "date",
        "DOI", "ISBN", "url", "language", "shortTitle", "extra", "tags", "collections",
    },
    "bookSection": {
        "itemType", "title", "creators", "abstractNote", "bookTitle",
        "publisher", "place", "volume", "pages", "date", "ISBN", "url",
        "language", "shortTitle", "extra", "tags", "collections",
    },
    "thesis": {
        "itemType", "title", "creators", "abstractNote", "thesisType",
        "university", "place", "date", "numPages", "url", "language",
        "shortTitle", "extra", "tags", "collections",
    },
}


def get_env_with_win_fallback(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
                reg_val, _ = winreg.QueryValueEx(key, name)
                if isinstance(reg_val, str) and reg_val.strip():
                    return reg_val.strip()
        except OSError:
            pass
    return ""


def norm_doi(doi: str) -> str:
    if not doi:
        return ""
    d = doi.strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d.strip()


def norm_title(title: str) -> str:
    if not title:
        return ""
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", title.lower()).strip()


def parse_creator(raw_name: str) -> dict | None:
    name = re.sub(r"\s+", " ", (raw_name or "")).strip()
    if not name or name in ("?", "-", "..."):
        return None
    if "," in name:
        parts = [p.strip() for p in name.split(",", 1)]
        last_name = parts[0]
        first_name = parts[1] if len(parts) > 1 else ""
        if last_name and first_name:
            return {"creatorType": "author", "firstName": first_name, "lastName": last_name}
        return {"creatorType": "author", "name": last_name or first_name}
    if " " in name:
        first_part, last_part = name.rsplit(" ", 1)
        return {"creatorType": "author", "firstName": first_part.strip(), "lastName": last_part.strip()}
    return {"creatorType": "author", "name": name}


def parse_authors_list(raw_list: list[str] | str) -> list[dict]:
    if isinstance(raw_list, str):
        # Handle "A ... B" summary format cleanly without fabricating fake middle names
        if " ... " in raw_list:
            parts = [p.strip() for p in raw_list.split(" ... ") if p.strip()]
        else:
            parts = [p.strip() for p in re.split(r";|\band\b", raw_list) if p.strip()]
    else:
        parts = raw_list or []
    creators = []
    seen = set()
    for p in parts:
        c = parse_creator(p)
        if not c:
            continue
        key = json.dumps(c, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            creators.append(c)
    return creators


def map_item_type(raw_type: str) -> str:
    t = (raw_type or "").strip().lower()
    if t in ("conf", "cpaper", "proceedings-article"):
        return "conferencePaper"
    if t in ("chap", "book-chapter", "book-section"):
        return "bookSection"
    if t in ("thes", "thesis", "dissertation"):
        return "thesis"
    return "journalArticle"


def parse_ris_file(path: Path) -> list[dict]:
    records = []
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    cur: dict = {}
    last_tag = None
    for line in text.splitlines():
        m = re.match(r"^([A-Z0-9]{2})\s+-\s?(.*)$", line)
        if m:
            tag, val = m.group(1), m.group(2).strip()
            last_tag = tag
            if tag == "TY":
                cur = {"TY": val, "AU": [], "KW": []}
            elif tag == "ER":
                if cur:
                    records.append(cur)
                cur = {}
                last_tag = None
            elif tag in ("AU", "A1", "KW"):
                cur.setdefault(tag, []).append(val)
            else:
                cur[tag] = (cur.get(tag, "") + " " + val).strip() if tag in cur else val
        elif last_tag and line.strip():
            if last_tag not in ("AU", "A1", "KW", "TY", "ER"):
                cur[last_tag] = (cur.get(last_tag, "") + " " + line.strip()).strip()
    if cur:
        records.append(cur)

    items = []
    for r in records:
        title = r.get("TI") or r.get("T1") or ""
        if not title:
            continue
        item_type = map_item_type(r.get("TY", "JOUR"))
        sp = r.get("SP", "").strip()
        ep = r.get("EP", "").strip()
        pages = f"{sp}-{ep}" if (sp and ep and sp != ep) else (sp or ep or r.get("PG", ""))
        doi = norm_doi(r.get("DO") or r.get("DI") or "")
        py = (r.get("PY") or r.get("Y1") or "").strip().rstrip("/")
        da = (r.get("DA") or "").strip().rstrip("/")
        if da and py and py[:4].isdigit() and not re.search(r"\b\d{4}\b", da):
            date = f"{py[:4]} {da}"
        elif da:
            date = da.replace("/", "-").strip("-")
        else:
            date = py.replace("/", "-").strip("-")
        venue = r.get("T2") or r.get("JO") or r.get("JF") or r.get("JA") or ""
        authors = r.get("AU") or r.get("A1") or []
        kws = r.get("KW") or []
        raw_tags = [{"tag": kw.strip()} for kw in kws if kw.strip() and len(kw.strip()) <= 80][:10]

        item = {
            "itemType": item_type,
            "title": title,
            "creators": parse_authors_list(authors),
            "abstractNote": r.get("AB") or r.get("N2") or "",
            "date": date,
            "DOI": doi,
            "url": r.get("UR") or (f"https://doi.org/{doi}" if doi else ""),
            "tags": raw_tags,
            "_richness": 3,
        }
        if item_type == "journalArticle":
            item["publicationTitle"] = venue
            item["volume"] = r.get("VL") or ""
            item["issue"] = r.get("IS") or ""
            item["pages"] = pages
            item["ISSN"] = r.get("SN") or ""
        elif item_type == "conferencePaper":
            item["proceedingsTitle"] = venue
            item["volume"] = r.get("VL") or ""
            item["pages"] = pages
            item["ISBN"] = r.get("SN") or ""
        elif item_type == "bookSection":
            item["bookTitle"] = venue
            item["volume"] = r.get("VL") or ""
            item["pages"] = pages
            item["ISBN"] = r.get("SN") or ""
        elif item_type == "thesis":
            item["university"] = r.get("PB") or venue
        items.append(sanitize_item(item))
    return items


def parse_json_file(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    recs = data.get("records", data if isinstance(data, list) else [])
    items = []
    for r in recs:
        title = (r.get("title") or "").strip()
        if not title:
            continue
        item_type = map_item_type(r.get("type") or "article")
        doi = norm_doi(r.get("doi") or "")
        venue = r.get("journal") or ""
        date = (r.get("date") or r.get("year") or "").strip()
        item = {
            "itemType": item_type,
            "title": title,
            "creators": parse_authors_list(r.get("authors") or ""),
            "abstractNote": r.get("abstract") or "",
            "date": date,
            "DOI": doi,
            "url": f"https://doi.org/{doi}" if doi else "",
            "tags": [],
            "_richness": 1,
        }
        if item_type == "journalArticle":
            item["publicationTitle"] = venue
        elif item_type == "conferencePaper":
            item["proceedingsTitle"] = venue
        elif item_type == "bookSection":
            item["bookTitle"] = venue
        elif item_type == "thesis":
            item["university"] = venue
        items.append(sanitize_item(item))
    return items


def fetch_crossref_item(doi: str) -> dict | None:
    d = norm_doi(doi)
    if not d:
        return None
    url = f"https://api.crossref.org/works/{urllib.parse.quote(d, safe='')}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        msg = json.loads(resp.read().decode("utf-8")).get("message", {})
    title_list = msg.get("title") or []
    title = title_list[0].strip() if title_list else ""
    if not title:
        return None
    item_type = map_item_type(msg.get("type") or "journal-article")
    container = (msg.get("container-title") or [""])[0]
    creators = []
    for a in msg.get("author") or []:
        fam = (a.get("family") or "").strip()
        giv = (a.get("given") or "").strip()
        if fam and giv:
            creators.append({"creatorType": "author", "firstName": giv, "lastName": fam})
        elif fam or giv:
            creators.append({"creatorType": "author", "name": fam or giv})
    date_parts = (
        (msg.get("published-print") or {}).get("date-parts")
        or (msg.get("published-online") or {}).get("date-parts")
        or (msg.get("issued") or {}).get("date-parts")
        or [[]]
    )[0]
    date = "-".join(str(x) for x in date_parts) if date_parts else ""
    item = {
        "itemType": item_type,
        "title": title,
        "creators": creators,
        "date": date,
        "DOI": d,
        "url": f"https://doi.org/{d}",
        "tags": [],
        "_richness": 2,
    }
    if item_type == "journalArticle":
        item["publicationTitle"] = container
        item["volume"] = msg.get("volume") or ""
        item["issue"] = msg.get("issue") or ""
        item["pages"] = msg.get("page") or ""
        issn = msg.get("ISSN") or []
        if issn:
            item["ISSN"] = issn[0]
    elif item_type == "conferencePaper":
        item["proceedingsTitle"] = container
        item["pages"] = msg.get("page") or ""
    elif item_type == "bookSection":
        item["bookTitle"] = container
        item["pages"] = msg.get("page") or ""
    return sanitize_item(item)


def sanitize_item(item: dict) -> dict:
    itype = item.get("itemType", "journalArticle")
    allowed = ALLOWED_FIELDS.get(itype, ALLOWED_FIELDS["journalArticle"])
    richness = item.pop("_richness", 1)
    cleaned = {}
    for k, v in item.items():
        if k not in allowed:
            continue
        if v is None or v == "":
            continue
        cleaned[k] = v
    cleaned["itemType"] = itype
    cleaned.setdefault("creators", [])
    cleaned.setdefault("tags", [])
    cleaned["_richness"] = richness
    return cleaned


def validate_payload_item(item: dict) -> list[str]:
    errors = []
    itype = item.get("itemType")
    if itype not in ALLOWED_FIELDS:
        errors.append(f"Unsupported itemType: {itype}")
        return errors
    allowed = ALLOWED_FIELDS[itype]
    for k in item:
        if k != "_richness" and k not in allowed:
            errors.append(f"Disallowed field '{k}' for itemType '{itype}'")
    if not item.get("title"):
        errors.append("Missing title")
    return errors


def dedup_and_filter_items(items: list[dict], filter_dois: set[str], extra_tags: list[str]) -> list[dict]:
    by_key: dict[str, dict] = {}
    title_to_key: dict[str, str] = {}
    for it in items:
        doi = norm_doi(it.get("DOI", ""))
        nt = norm_title(it.get("title", ""))
        if filter_dois and doi not in filter_dois:
            continue
        key = doi if doi else ("TITLE:" + nt)
        if key not in by_key and nt in title_to_key:
            key = title_to_key[nt]
        if key in by_key:
            existing = by_key[key]
            # Keep whichever record has richer metadata (e.g., RIS over OpenAlex summary)
            if it.get("_richness", 1) > existing.get("_richness", 1):
                merged = dict(it)
                if not merged.get("DOI") and existing.get("DOI"):
                    merged["DOI"] = existing["DOI"]
                by_key[key] = merged
        else:
            by_key[key] = dict(it)
            if nt:
                title_to_key[nt] = key

    result = []
    for it in by_key.values():
        it.pop("_richness", None)
        tags = list(it.get("tags") or [])
        existing_tag_names = {t.get("tag") for t in tags if isinstance(t, dict)}
        for tname in extra_tags:
            if tname and tname not in existing_tag_names:
                tags.append({"tag": tname})
                existing_tag_names.add(tname)
        it["tags"] = tags
        result.append(it)
    return result


class ZoteroClient:
    def __init__(self, api_key: str, user_id: str = ""):
        self.api_key = api_key
        self.user_id = user_id

    def request(self, method: str, path: str, data=None, extra_headers=None, retries=3):
        url = f"{ZOTERO_API_BASE}{path}"
        headers = {
            "Zotero-API-Version": "3",
            "Zotero-API-Key": self.api_key,
            "User-Agent": USER_AGENT,
        }
        body = None
        if data is not None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)

        for attempt in range(retries):
            req = urllib.request.Request(url, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    raw = resp.read().decode("utf-8") if resp.length != 0 else ""
                    backoff = resp.headers.get("Backoff")
                    if backoff:
                        time.sleep(min(float(backoff), 10.0))
                    parsed = json.loads(raw) if raw else {}
                    return parsed, dict(resp.headers)
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="replace")
                if e.code in (429, 500, 502, 503) and attempt + 1 < retries:
                    wait_s = float(e.headers.get("Retry-After") or e.headers.get("Backoff") or (2 ** attempt))
                    time.sleep(min(wait_s, 15.0))
                    continue
                raise RuntimeError(f"Zotero HTTP {e.code} on {method} {path}: {err_body[:500]}") from e

    def check_auth(self) -> dict:
        info, _ = self.request("GET", "/keys/current")
        self.user_id = str(info.get("userID") or self.user_id)
        return info

    def ensure_collection(self, name: str, parent_name: str = "") -> tuple[str, bool]:
        collections = self.list_collections()
        parent_key = ""
        if parent_name:
            segments = [s.strip() for s in parent_name.split("/") if s.strip()]
            for seg in segments:
                found_key = ""
                for c in collections:
                    cp = c["data"].get("parentCollection") or ""
                    if c["data"].get("name") == seg and cp == parent_key:
                        found_key = c["key"]
                        break
                if not found_key:
                    found_key = self._create_collection(seg, parent_key)
                    collections.append({"key": found_key, "data": {"name": seg, "parentCollection": parent_key}})
                parent_key = found_key

        for c in collections:
            cname = c["data"].get("name")
            cp = c["data"].get("parentCollection") or ""
            if cname == name and cp == parent_key:
                return c["key"], False

        new_key = self._create_collection(name, parent_key)
        return new_key, True

    def list_collections(self) -> list[dict]:
        all_cols = []
        start = 0
        while True:
            batch, headers = self.request("GET", f"/users/{self.user_id}/collections?limit=100&start={start}")
            all_cols.extend(batch)
            total = int(headers.get("Total-Results") or headers.get("total-results") or len(all_cols))
            start += len(batch)
            if not batch or start >= total:
                break
        return all_cols

    def _create_collection(self, name: str, parent_key: str) -> str:
        payload = [{"name": name}]
        if parent_key:
            payload[0]["parentCollection"] = parent_key
        res, _ = self.request("POST", f"/users/{self.user_id}/collections", data=payload)
        succ = res.get("success") or res.get("successful") or {}
        if "0" in succ:
            val = succ["0"]
            return val["key"] if isinstance(val, dict) else str(val)
        created = (res.get("successful") or {}).get("0")
        if created and isinstance(created, dict):
            return created["key"]
        raise RuntimeError(f"Failed to create collection '{name}': {res}")

    def list_existing_items_index(self) -> tuple[dict, dict]:
        doi_map = {}
        title_map = {}
        start = 0
        q_filter = urllib.parse.quote("-attachment || note")
        while True:
            batch, headers = self.request("GET", f"/users/{self.user_id}/items?limit=100&start={start}&itemType={q_filter}")
            for it in batch:
                d = it.get("data") or {}
                itype = d.get("itemType", "")
                if itype in ("attachment", "note", "annotation"):
                    continue
                rec = {
                    "key": it["key"],
                    "version": it.get("version", d.get("version")),
                    "collections": list(d.get("collections") or []),
                }
                doi = norm_doi(d.get("DOI") or "")
                nt = norm_title(d.get("title") or "")
                if doi and doi not in doi_map:
                    doi_map[doi] = rec
                if nt and nt not in title_map:
                    title_map[nt] = rec
            total = int(headers.get("Total-Results") or headers.get("total-results") or len(batch))
            start += len(batch)
            if not batch or start >= total:
                break
        return doi_map, title_map

    def add_item_to_collection(self, item_key: str, version: int, existing_cols: list[str], col_key: str):
        if col_key in existing_cols:
            return False
        new_cols = existing_cols + [col_key]
        self.request(
            "PATCH",
            f"/users/{self.user_id}/items/{item_key}",
            data={"collections": new_cols},
            extra_headers={"If-Unmodified-Since-Version": str(version)},
        )
        return True

    def create_items_batch(self, items: list[dict], col_key: str) -> tuple[int, list]:
        created_count = 0
        failed = []
        for i in range(0, len(items), 50):
            chunk = []
            for it in items[i:i + 50]:
                copy_it = dict(it)
                copy_it["collections"] = [col_key]
                chunk.append(copy_it)
            token = uuid.uuid4().hex
            res, _ = self.request(
                "POST",
                f"/users/{self.user_id}/items",
                data=chunk,
                extra_headers={"Zotero-Write-Token": token},
            )
            succ = res.get("success") or res.get("successful") or {}
            fail = res.get("failed") or {}
            created_count += len(succ)
            for idx_str, err in fail.items():
                failed.append({"index": int(idx_str) + i, "title": chunk[int(idx_str)].get("title"), "error": err})
        return created_count, failed


def main():
    parser = argparse.ArgumentParser(description="Push RIS / JSON / DOIs to Zotero collection via Web API v3")
    parser.add_argument("--ris", nargs="*", default=[], help="RIS file path(s)")
    parser.add_argument("--json", nargs="*", default=[], help="Merged JSON file path(s)")
    parser.add_argument("--dois", nargs="*", default=[], help="Explicit DOI(s) to resolve via Crossref")
    parser.add_argument("--filter-dois", default="", help="Comma-separated DOIs to include")
    parser.add_argument("--filter-dois-file", default="", help="Text file of DOIs (one per line) to include")
    parser.add_argument("--collection", default="", help="Target Zotero collection name")
    parser.add_argument("--parent", default="", help="Optional parent collection name")
    parser.add_argument("--tag", action="append", default=[], help="Tag to attach to pushed items (repeatable)")
    parser.add_argument("--check-auth", action="store_true", help="Verify ZOTERO_API_KEY and exit")
    parser.add_argument("--dry-run", action="store_true", help="Validate and summarize without writing to Zotero")
    args = parser.parse_args()

    api_key = get_env_with_win_fallback("ZOTERO_API_KEY")
    user_id = get_env_with_win_fallback("ZOTERO_USER_ID")

    if args.check_auth:
        if not api_key:
            print("ERROR: ZOTERO_API_KEY is not set in environment or HKCU\\Environment.", file=sys.stderr)
            sys.exit(1)
        client = ZoteroClient(api_key, user_id)
        info = client.check_auth()
        user_access = ((info.get("access") or {}).get("user") or {})
        print(json.dumps({
            "username": info.get("username"),
            "userID": info.get("userID"),
            "library_read": bool(user_access.get("library")),
            "library_write": bool(user_access.get("write")),
        }, ensure_ascii=False, indent=2))
        if not user_access.get("write"):
            print("ERROR: Key does not have write access!", file=sys.stderr)
            sys.exit(2)
        return

    if not args.collection:
        parser.error("--collection is required unless --check-auth is used")

    filter_dois: set[str] = set()
    if args.filter_dois:
        for d in args.filter_dois.split(","):
            if norm_doi(d):
                filter_dois.add(norm_doi(d))
    if args.filter_dois_file:
        for line in Path(args.filter_dois_file).read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and norm_doi(line):
                filter_dois.add(norm_doi(line))

    raw_items: list[dict] = []
    for rp in args.ris:
        p = Path(rp)
        parsed = parse_ris_file(p)
        print(f"Loaded RIS {p.name}: {len(parsed)} records")
        raw_items.extend(parsed)
    for jp in args.json:
        p = Path(jp)
        parsed = parse_json_file(p)
        print(f"Loaded JSON {p.name}: {len(parsed)} records")
        raw_items.extend(parsed)

    # Resolve any explicit --dois OR filter_dois missing from loaded RIS/JSON via Crossref
    loaded_dois = {norm_doi(it.get("DOI", "")) for it in raw_items if it.get("DOI")}
    extra_dois = [norm_doi(d) for d in args.dois if norm_doi(d)]
    if filter_dois:
        missing_filtered = sorted(d for d in filter_dois if d not in loaded_dois)
        extra_dois.extend(missing_filtered)
    for d in dict.fromkeys(extra_dois):
        try:
            cr = fetch_crossref_item(d)
            if cr:
                print(f"Fetched Crossref metadata for DOI:{d}")
                raw_items.append(cr)
        except Exception as e:
            print(f"WARN: Crossref lookup failed for {d}: {e}", file=sys.stderr)

    items = dedup_and_filter_items(raw_items, filter_dois, args.tag)
    validation_errors = []
    type_counts = Counter()
    for it in items:
        type_counts[it["itemType"]] += 1
        errs = validate_payload_item(it)
        if errs:
            validation_errors.append((it.get("title"), errs))

    print("=== DRY-RUN / PREPARE SUMMARY ===" if args.dry_run else "=== PUSH PREPARE SUMMARY ===")
    print(f"Target Collection : {args.parent + '/' if args.parent else ''}{args.collection}")
    print(f"Raw Loaded        : {len(raw_items)}")
    print(f"Deduplicated Ready: {len(items)}")
    print(f"ItemType Breakdown: {dict(type_counts)}")
    print(f"Validation Errors : {len(validation_errors)}")
    for title, errs in validation_errors[:5]:
        print(f"  INVALID [{title}]: {errs}")
    for i, it in enumerate(items[:5], 1):
        venue = it.get("publicationTitle") or it.get("proceedingsTitle") or it.get("bookTitle") or "-"
        print(f"  Sample {i}: [{it['itemType']}|{it.get('date','-')}] {venue} | DOI:{it.get('DOI','-')} | {it['title'][:70]}")

    if validation_errors:
        sys.exit(2)
    if args.dry_run:
        print("DRY_RUN_OK")
        return

    if not api_key:
        print("ERROR: ZOTERO_API_KEY is not set. Run --dry-run to validate or configure ZOTERO_API_KEY first.", file=sys.stderr)
        sys.exit(1)

    client = ZoteroClient(api_key, user_id)
    auth_info = client.check_auth()
    user_access = ((auth_info.get("access") or {}).get("user") or {})
    if not user_access.get("write"):
        print("ERROR: ZOTERO_API_KEY lacks write permission.", file=sys.stderr)
        sys.exit(2)

    col_key, col_created = client.ensure_collection(args.collection, args.parent)
    print(f"Collection '{args.collection}' -> key={col_key} ({'created' if col_created else 'reused'})")

    doi_idx, title_idx = client.list_existing_items_index()
    print(f"Existing Zotero library index: {len(doi_idx)} DOIs, {len(title_idx)} titles")

    to_create = []
    linked_existing = 0
    already_in_col = 0
    for it in items:
        d = norm_doi(it.get("DOI", ""))
        nt = norm_title(it.get("title", ""))
        match = doi_idx.get(d) if d else None
        if not match and nt:
            match = title_idx.get(nt)
        if match:
            if col_key in match["collections"]:
                already_in_col += 1
            else:
                changed = client.add_item_to_collection(match["key"], match["version"], match["collections"], col_key)
                if changed:
                    match["collections"].append(col_key)
                    linked_existing += 1
        else:
            to_create.append(it)

    created_count, failed = client.create_items_batch(to_create, col_key)
    print("=== ZOTERO PUSH RESULT ===")
    print(f"User            : {auth_info.get('username')} (ID: {client.user_id})")
    print(f"Collection      : {args.collection} ({col_key})")
    print(f"Created New     : {created_count}")
    print(f"Linked Existing : {linked_existing}")
    print(f"Already Present : {already_in_col}")
    print(f"Failed          : {len(failed)}")
    if failed:
        for f in failed[:10]:
            print("  FAIL:", json.dumps(f, ensure_ascii=False))
        sys.exit(3)


if __name__ == "__main__":
    main()
