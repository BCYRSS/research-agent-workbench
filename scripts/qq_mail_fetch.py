#!/usr/bin/env python3
"""QQ Mail IMAP helper for checking and fetching delivered literature PDFs.

Reads credentials strictly from environment variables (or Windows HKCU\\Environment):
  - QQ_MAIL_USER       e.g. 12345678@qq.com
  - QQ_MAIL_AUTH_CODE  16-char QQ Mail POP3/IMAP authorization code (NOT login password)
"""

from __future__ import annotations

import argparse
import email
import email.header
import email.message
import email.utils
import imaplib
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

IMAP_HOST = "imap.qq.com"
IMAP_PORT = 993
DEFAULT_DELIVERY_KEYWORDS = ("文献传递", "百链", "读秀", "超星", "参考咨询", "NSTL")


class _LinkExtractor(HTMLParser):
    """Collect anchor hrefs and visible link labels from HTML email bodies."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._cur_href: str | None = None
        self._cur_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            if href:
                self._cur_href = href.strip()
                self._cur_text = []

    def handle_data(self, data: str) -> None:
        if self._cur_href is not None:
            self._cur_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._cur_href is not None:
            label = "".join(self._cur_text).strip()
            self.links.append((self._cur_href, label))
            self._cur_href = None
            self._cur_text = []


def _read_windows_user_env(name: str) -> str:
    if sys.platform != "win32":
        return ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
            val, _ = winreg.QueryValueEx(key, name)
            return str(val).strip()
    except OSError:
        return ""


def load_credentials() -> tuple[str, str]:
    user = (os.environ.get("QQ_MAIL_USER") or _read_windows_user_env("QQ_MAIL_USER")).strip()
    auth = (os.environ.get("QQ_MAIL_AUTH_CODE") or _read_windows_user_env("QQ_MAIL_AUTH_CODE")).strip()
    return user, auth


def decode_mime_header(raw: str | None) -> str:
    if not raw:
        return ""
    parts: list[str] = []
    for chunk, charset in email.header.decode_header(raw):
        if isinstance(chunk, bytes):
            enc = charset or "utf-8"
            try:
                parts.append(chunk.decode(enc, errors="replace"))
            except LookupError:
                parts.append(chunk.decode("utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts).strip()


def decode_payload(part: email.message.Message) -> str:
    payload = part.get_payload(decode=True)
    if not payload:
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def sanitize_filename(name: str, fallback: str = "paper") -> str:
    collapsed = re.sub(r"\s+", " ", name)
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", collapsed).strip().strip(".")
    return (cleaned[:140] if cleaned else fallback)


def extract_parts(msg: email.message.Message) -> tuple[list[tuple[str, bytes]], list[tuple[str, str]]]:
    """Return (pdf_attachments, candidate_download_links)."""
    pdfs: list[tuple[str, bytes]] = []
    links: list[tuple[str, str]] = []
    seen_urls: set[str] = set()

    for part in msg.walk():
        if part.is_multipart():
            continue
        disp = (part.get_content_disposition() or "").lower()
        ctype = (part.get_content_type() or "").lower()
        fname = re.sub(r"\s+", " ", decode_mime_header(part.get_filename())).strip()

        if disp == "attachment" or fname.lower().endswith(".pdf") or ctype == "application/pdf":
            data = part.get_payload(decode=True) or b""
            if data[:4] == b"%PDF":
                pdfs.append((fname or "attachment.pdf", data))
            continue

        if ctype in ("text/html", "text/plain"):
            text = decode_payload(part)
            if ctype == "text/html":
                parser = _LinkExtractor()
                parser.feed(text)
                for href, label in parser.links:
                    if href.startswith(("http://", "https://")) and href not in seen_urls:
                        if any(k in href.lower() or k in label for k in ("pdf", "blyun", "chaoxing", "duxiu", "nstl", "download", "down", "全文", "下载", "文献")):
                            seen_urls.add(href)
                            links.append((href, label))
            else:
                for m in re.findall(r"https?://[^\s<>\"']+", text):
                    if m not in seen_urls and any(k in m.lower() for k in ("pdf", "blyun", "chaoxing", "duxiu", "nstl", "download")):
                        seen_urls.add(m)
                        links.append((m, ""))

    return pdfs, links


def download_pdf_from_link(url: str) -> tuple[str | None, bytes | None]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
            if data[:4] != b"%PDF":
                return None, None
            cd = resp.headers.get("Content-Disposition") or ""
            m = re.search(r"filename\*?=(?:UTF-8''|\"?)([^\";]+)", cd, flags=re.I)
            fname = urllib.parse.unquote(m.group(1)).strip('" ') if m else None
            return fname, data
    except Exception:
        return None, None


def unique_dest(out_dir: Path, filename: str, overwrite: bool) -> Path:
    stem = sanitize_filename(Path(filename).stem, "paper")
    dest = out_dir / f"{stem}.pdf"
    if overwrite or not dest.exists():
        return dest
    idx = 2
    while (out_dir / f"{stem}_{idx}.pdf").exists():
        idx += 1
    return out_dir / f"{stem}_{idx}.pdf"


def print_setup_help() -> None:
    print(
        "[SETUP REQUIRED] QQ_MAIL_USER or QQ_MAIL_AUTH_CODE is not set.\n"
        "Steps:\n"
        "  1. Open QQ Mail web -> 设置 -> 账号 -> POP3/IMAP/SMTP/Exchange服务 -> 开启 IMAP/SMTP -> 生成16位授权码.\n"
        "  2. Run in PowerShell (saved only in your Windows user environment, never in git):\n"
        "     [Environment]::SetEnvironmentVariable('QQ_MAIL_USER', '<your_qq>@qq.com', 'User')\n"
        "     [Environment]::SetEnvironmentVariable('QQ_MAIL_AUTH_CODE', '<16-char-code>', 'User')\n",
        file=sys.stderr,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Check QQ Mail or fetch delivered PDF attachments via IMAP SSL.")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Verify IMAP connection and list matching recent messages.")
    mode.add_argument("--fetch", action="store_true", help="Download PDF attachments or delivery links from matching emails.")
    ap.add_argument("--out", type=Path, help="Output directory for --fetch.")
    ap.add_argument("--days", type=int, default=7, help="Search messages within last N days (default: 7).")
    ap.add_argument("--limit", type=int, default=20, help="Max recent messages per folder (default: 20).")
    ap.add_argument("--folders", default="INBOX,Junk", help="Comma-separated IMAP folders (default: INBOX,Junk).")
    ap.add_argument("--query", default="", help="Substring filter in subject/sender/body (case-insensitive).")
    ap.add_argument("--delivery-only", action="store_true", help="Only match literature delivery keywords when --query is omitted.")
    ap.add_argument("--unread", action="store_true", help="Only inspect UNSEEN emails.")
    ap.add_argument("--mark-read", action="store_true", help="Mark downloaded emails as Seen (default: keep unread state).")
    ap.add_argument("--overwrite", action="store_true", help="Overwrite existing PDF filenames in --out.")
    args = ap.parse_args()

    if args.fetch and not args.out:
        ap.error("--fetch requires --out <dir>")

    user, auth = load_credentials()
    if not user or not auth:
        print_setup_help()
        return 2

    since_str = (datetime.now() - timedelta(days=max(1, args.days))).strftime("%d-%b-%Y")
    criteria = ["UNSEEN"] if args.unread else []
    criteria.extend(["SINCE", since_str])
    folders = [f.strip() for f in args.folders.split(",") if f.strip()]

    saved_count = 0
    if args.fetch:
        args.out.mkdir(parents=True, exist_ok=True)

    q_lower = args.query.strip().lower()
    with imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT) as client:
        client.login(user, auth)
        for folder in folders:
            status, _ = client.select(folder, readonly=not args.mark_read)
            if status != "OK":
                continue

            typ, data = client.uid("search", None, *criteria)
            if typ != "OK":
                raise RuntimeError(f"IMAP search failed in {folder}: {typ}")
            uids = (data[0] or b"").split()
            uids = list(reversed(uids))[: args.limit]
            print(f"[{folder}] Connected as {user} | matched {len(uids)} message(s) since {since_str}")

            for uid_bytes in uids:
                uid = uid_bytes.decode("ascii")
                typ, msg_data = client.uid("fetch", uid, "(RFC822)")
                if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    continue
                msg = email.message_from_bytes(msg_data[0][1])
                subj = decode_mime_header(msg.get("Subject"))
                sender = decode_mime_header(msg.get("From"))
                date_str = msg.get("Date") or ""
                pdfs, links = extract_parts(msg)

                haystack = f"{subj}\n{sender}".lower()
                if q_lower:
                    if q_lower not in haystack and not any(q_lower in lbl.lower() for _, lbl in links):
                        continue
                elif args.delivery_only:
                    is_bailian_reply = subj.startswith(("回复：", "Re:", "RE:")) and (
                        len(pdfs) > 0 or any("xinyunfuwu.com" in u.lower() for u, _ in links)
                    )
                    if not (is_bailian_reply or any(k.lower() in haystack for k in DEFAULT_DELIVERY_KEYWORDS)):
                        continue

                print(f"[{folder} UID {uid}] {date_str} | From: {sender} | Subj: {subj} | PDFs: {len(pdfs)} | Links: {len(links)}")
                if args.check:
                    for fn, raw in pdfs:
                        print(f"   attach: {fn} ({len(raw)} bytes)")
                    for url, lbl in links[:5]:
                        print(f"   link: [{lbl}] {url}")
                    continue

                wrote_any = False
                for fn, raw in pdfs:
                    target_name = fn if fn and fn.lower() != "attachment.pdf" else f"{subj}.pdf"
                    dest = unique_dest(args.out, target_name, args.overwrite)
                    dest.write_bytes(raw)
                    print(f"   SAVED attachment -> {dest} ({len(raw)} bytes)")
                    saved_count += 1
                    wrote_any = True

                if not wrote_any and links:
                    for url, lbl in links:
                        fn, raw = download_pdf_from_link(url)
                        if raw:
                            target_name = fn or (f"{lbl}.pdf" if lbl else f"{subj}.pdf")
                            dest = unique_dest(args.out, target_name, args.overwrite)
                            dest.write_bytes(raw)
                            print(f"   SAVED link PDF -> {dest} ({len(raw)} bytes)")
                            saved_count += 1
                            wrote_any = True

                if wrote_any and args.mark_read:
                    client.uid("store", uid, "+FLAGS", r"(\Seen)")

    if args.fetch:
        print(f"Done. Saved {saved_count} PDF(s) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
