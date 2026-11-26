#!/usr/bin/env python3
"""Headless export and GUI launch wrapper for local Draw.io Desktop."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_DRAWIO_PATHS = (
    r"C:\Program Files\draw.io\draw.io.exe",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\draw.io\draw.io.exe"),
    r"E:\应用\Drawio\draw.io\draw.io.exe",
    r"E:\应用\draw.io\draw.io.exe",
)

FORMAT_EXT = {
    "png": ".png",
    "pdf": ".pdf",
    "svg": ".svg",
    "jpg": ".jpg",
    "xml": ".xml",
    "html": ".html",
}


def find_drawio_exe(explicit: str | None = None) -> str:
    """Locate draw.io.exe on Windows via CLI arg, DRAWIO_EXE env, PATH, or common install paths."""
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env_exe = os.environ.get("DRAWIO_EXE", "").strip()
    if env_exe:
        candidates.append(env_exe)
    for name in ("draw.io.exe", "drawio.exe", "drawio"):
        w = shutil.which(name)
        if w:
            candidates.append(w)
    candidates.extend([p for p in DEFAULT_DRAWIO_PATHS if p])

    for c in candidates:
        p = Path(c)
        if p.is_file():
            return str(p.resolve())
    raise SystemExit("ERROR: draw.io.exe not found. Set DRAWIO_EXE or pass --exe.")


def build_export_cmd(
    exe: str,
    src: Path,
    out_file: Path,
    fmt: str,
    args: argparse.Namespace,
) -> list[str]:
    """Construct draw.io.exe CLI flags for clean publication export."""
    cmd = [exe, "-x", "-f", fmt, "-o", str(out_file)]
    if not args.no_normalize:
        cmd.append("--normalize")
    if args.layout:
        cmd.extend(["--layout", args.layout])
    if not args.no_embed and fmt in {"png", "pdf", "svg"}:
        cmd.append("-e")
    if args.theme:
        cmd.extend(["--theme", args.theme])
    if args.border is not None:
        cmd.extend(["-b", str(args.border)])
    if args.transparent and fmt in {"png", "svg"}:
        cmd.append("-t")
    if fmt in {"png", "jpg"} and args.scale:
        cmd.extend(["-s", str(args.scale)])
    if args.width:
        cmd.extend(["--width", str(args.width)])
    if args.height:
        cmd.extend(["--height", str(args.height)])
    if fmt == "pdf":
        cmd.append("--crop")
    if fmt == "svg":
        cmd.extend(["--embed-svg-fonts", "true"])
        if args.embed_svg_images:
            cmd.append("--embed-svg-images")
    if args.all_pages and fmt in {"pdf", "svg", "html"}:
        cmd.append("-a")
    cmd.extend(["--timeout", str(args.timeout)])
    cmd.append(str(src))
    return cmd


def cmd_check(exe: str) -> int:
    """Print draw.io executable path and version."""
    proc = subprocess.run(
        [exe, "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        check=False,
    )
    ver = proc.stdout.strip() or proc.stderr.strip() or "unknown"
    print(json.dumps({"ok": proc.returncode == 0, "exe": exe, "version": ver}, ensure_ascii=False, indent=2))
    return 0 if proc.returncode == 0 else proc.returncode


def cmd_export(exe: str, args: argparse.Namespace) -> int:
    """Export one diagram (.drawio/.mmd/.vsdx/.csv) into one or more formats."""
    src = Path(args.input).resolve()
    if not src.is_file():
        raise SystemExit(f"ERROR: input file not found: {src}")

    out_dir = Path(args.out_dir).resolve() if args.out_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.name or src.stem

    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
    for fmt in formats:
        if fmt not in FORMAT_EXT:
            raise SystemExit(f"ERROR: unsupported export format '{fmt}'. Allowed: {', '.join(FORMAT_EXT)}")

    results: list[dict] = []
    all_ok = True
    for fmt in formats:
        out_file = out_dir / f"{stem}{FORMAT_EXT[fmt]}"
        cmd = build_export_cmd(exe, src, out_file, fmt, args)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(30, args.timeout + 30),
            check=False,
        )
        ok = proc.returncode == 0 and out_file.is_file() and out_file.stat().st_size > 0
        if not ok:
            all_ok = False
        results.append(
            {
                "format": fmt,
                "path": str(out_file),
                "ok": ok,
                "size_bytes": out_file.stat().st_size if out_file.is_file() else 0,
                "returncode": proc.returncode,
                "stderr": proc.stderr.strip() if not ok else "",
            }
        )

    print(
        json.dumps(
            {
                "ok": all_ok,
                "exe": exe,
                "input": str(src),
                "outputs": results,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if all_ok else 1


def cmd_open(exe: str, target: str | None) -> int:
    """Open Draw.io Desktop GUI optionally loading a diagram file."""
    cmd = [exe]
    if target:
        p = Path(target).resolve()
        if not p.exists():
            raise SystemExit(f"ERROR: file not found: {p}")
        cmd.append(str(p))

    kwargs: dict = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
    print(json.dumps({"ok": True, "exe": exe, "opened": target or ""}, ensure_ascii=False, indent=2))
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Helper CLI for local Draw.io Desktop.")
    parser.add_argument("--exe", default=None, help="Explicit path to draw.io.exe")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    sub.add_parser("check", help="Check local draw.io.exe path and version")

    p_exp = sub.add_parser("export", help="Export .drawio/.mmd/.vsdx/.csv to PNG/PDF/SVG")
    p_exp.add_argument("input", help="Source diagram path")
    p_exp.add_argument("--formats", default="png,pdf", help="Comma-separated formats (default: png,pdf)")
    p_exp.add_argument("--out-dir", default=None, help="Output directory (default: same folder as input)")
    p_exp.add_argument("--name", default=None, help="Base filename without extension (default: input stem)")
    p_exp.add_argument("--scale", type=float, default=3.0, help="Raster scale factor for PNG/JPG (default: 3.0)")
    p_exp.add_argument("--border", type=int, default=12, help="Border width in px (default: 12)")
    p_exp.add_argument("--theme", default="light", choices=("light", "dark", "auto"), help="Export theme (default: light)")
    p_exp.add_argument("--layout", default=None, help="Optional draw.io auto-layout preset or JSON")
    p_exp.add_argument("--width", type=int, default=None, help="Optional target fit width")
    p_exp.add_argument("--height", type=int, default=None, help="Optional target fit height")
    p_exp.add_argument("--transparent", action="store_true", help="Transparent background for PNG/SVG")
    p_exp.add_argument("--all-pages", action="store_true", help="Export all pages (PDF/SVG/HTML)")
    p_exp.add_argument("--embed-svg-images", action="store_true", help="Embed linked images in SVG")
    p_exp.add_argument("--no-normalize", action="store_true", help="Skip --normalize repair pass")
    p_exp.add_argument("--no-embed", action="store_true", help="Skip -e embedded editable diagram XML")
    p_exp.add_argument("--timeout", type=int, default=120, help="Per-export timeout seconds (default: 120)")

    p_open = sub.add_parser("open", help="Open diagram in Draw.io Desktop GUI")
    p_open.add_argument("input", nargs="?", default=None, help="Optional diagram file path")

    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    exe = find_drawio_exe(args.exe)
    if args.subcommand == "check":
        return cmd_check(exe)
    if args.subcommand == "export":
        return cmd_export(exe, args)
    if args.subcommand == "open":
        return cmd_open(exe, args.input)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
