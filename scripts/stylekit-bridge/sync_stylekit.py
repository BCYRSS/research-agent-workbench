#!/usr/bin/env python3
"""Sync all visual themes from StyleKit (stylekit.top) into a single compact static JSON bundle."""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import urllib.request
from pathlib import Path

CATALOG_URL = "https://www.stylekit.top/api/styles"
REGISTRY_URL = "https://www.stylekit.top/r/{slug}.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; StyleKitBridgeSync/1.0)"}


def fetch_json(url: str, timeout: int = 15) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_theme(item: dict) -> dict | None:
    slug = item.get("slug", "")
    if not slug:
        return None
    try:
        reg = fetch_json(REGISTRY_URL.format(slug=slug))
    except Exception:
        return None
    cv = reg.get("cssVars") or {}
    if not (cv.get("light") or cv.get("dark")):
        return None
    return {
        "slug": slug,
        "name": item.get("name") or slug,
        "nameEn": item.get("nameEn") or slug,
        "desc": item.get("description") or "",
        "light": cv.get("light") or {},
        "dark": cv.get("dark") or {},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Bundle StyleKit themes for offline/CORS-free switching")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent / "stylekit-themes.json"), help="Primary output path")
    parser.add_argument("--also", nargs="*", default=[], help="Extra copy destinations")
    args = parser.parse_args()

    catalog = fetch_json(CATALOG_URL).get("styles") or []
    themes: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for res in pool.map(fetch_theme, catalog):
            if res is not None:
                themes.append(res)

    payload = {
        "generated_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S"),
        "source": "https://www.stylekit.top/",
        "total": len(themes),
        "themes": themes,
    }
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    for p_str in [args.out, *args.also]:
        p = Path(p_str)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(blob, encoding="utf-8")
        print(f"Wrote {len(themes)} themes ({len(blob.encode('utf-8'))} bytes) -> {p}")


if __name__ == "__main__":
    main()
