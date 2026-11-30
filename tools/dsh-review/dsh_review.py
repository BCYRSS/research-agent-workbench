#!/usr/bin/env python3
"""Run DeepSeek Harness (dsh headless) in read-only mode with doc2x preprocessing, streaming timeout, and structured review output."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

WORKSPACE_JSON = Path.home() / ".dsh" / "storages" / "workspace.json"
HEADLESS_PATCH_YML = Path.home() / ".dsh" / "profiles" / "headless" / "cordis.patch.yml"
DOC2X_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".gif"}
OFFICE_EXTS = {".docx", ".pptx"}


def load_headless_model_config() -> tuple[str, str]:
    """Read active model and reasoningEffort from ~/.dsh/profiles/headless/cordis.patch.yml."""
    model = "deepseek-flash"
    effort = "high"
    try:
        text = HEADLESS_PATCH_YML.read_text(encoding="utf-8")
        m_model = re.search(r"(?m)^\s*model:\s*([^\s#]+)", text)
        m_effort = re.search(r"(?m)^\s*reasoningEffort:\s*([^\s#]+)", text)
        if m_model:
            model = m_model.group(1).strip().strip("\"'")
        if m_effort:
            effort = m_effort.group(1).strip().strip("\"'")
    except OSError:
        pass
    return model, effort


def find_dsh_cmd(explicit: str | None = None) -> str:
    """Locate dsh CLI executable via arg, DSH_CMD env, PATH, or common install locations."""
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env_cmd = os.environ.get("DSH_CMD", "").strip()
    if env_cmd:
        candidates.append(env_cmd)
    for name in ("dsh.cmd", "dsh"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        candidates.append(str(Path(local_app) / "Programs" / "DeepSeek Harness" / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"))
    candidates.append(r"C:\Program Files\DeepSeek Harness\resources\runtime\cli\bin\dsh.cmd")

    for c in candidates:
        if c and Path(c).is_file():
            return str(Path(c).resolve())
    raise SystemExit("ERROR: dsh CLI not found. Set DSH_CMD env var or add dsh to PATH.")


def resolve_default_cwd() -> str:
    """Resolve DSH workspace directory from DSH_WORK_DIR env or home directory."""
    env_dir = os.environ.get("DSH_WORK_DIR", "").strip()
    if env_dir and Path(env_dir).is_dir():
        return str(Path(env_dir).resolve())
    fallback = Path(r"D:\DSH_Workspace")
    if fallback.is_dir():
        return str(fallback)
    return str(Path.home())


def load_deepseek_api_key() -> str:
    """Resolve DEEPSEEK_API_KEY from current env or Windows Registry without printing it."""
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    if os.name == "nt":
        import winreg

        for root, subkey in (
            (winreg.HKEY_CURRENT_USER, r"Environment"),
            (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
        ):
            try:
                with winreg.OpenKey(root, subkey) as handle:
                    val, _ = winreg.QueryValueEx(handle, "DEEPSEEK_API_KEY")
                    if isinstance(val, str) and val.strip():
                        return val.strip()
            except OSError:
                continue
    return ""


def find_doc2x_cmd() -> str:
    """Locate doc2x CLI executable on Windows."""
    for name in ("doc2x.cmd", "doc2x"):
        found = shutil.which(name)
        if found:
            return found
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        candidate = Path(appdata) / "npm" / "doc2x.cmd"
        if candidate.is_file():
            return str(candidate)
    raise SystemExit("ERROR: doc2x CLI not found in PATH or %APPDATA%\\npm\\doc2x.cmd.")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def register_dsh_session_in_workspace(cwd: str, session_id: str | None) -> None:
    """Ensure a headless session created under a registered DSH workspace is listed in workspace.json."""
    if not session_id or not WORKSPACE_JSON.is_file():
        return
    try:
        data = json.loads(WORKSPACE_JSON.read_text(encoding="utf-8"))
        workspaces = data.get("tables", {}).get("workspaces", {})
        norm_cwd = os.path.normcase(os.path.normpath(cwd))
        changed = False
        for ws in workspaces.values():
            ws_path = ws.get("path", "")
            if ws_path and os.path.normcase(os.path.normpath(ws_path)) == norm_cwd:
                sids = ws.setdefault("sessionIds", [])
                if session_id not in sids:
                    sids.insert(0, session_id)
                    ws["updatedAt"] = datetime.now().astimezone().isoformat()
                    changed = True
                break
        if changed:
            WORKSPACE_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass


def convert_office_to_pdf_com(src: Path, out_pdf: Path) -> bool:
    """Convert .docx or .pptx to PDF via local Office/WPS COM automation on Windows."""
    if os.name != "nt":
        return False
    ext = src.suffix.lower()
    src_str = str(src.resolve()).replace("'", "''")
    pdf_str = str(out_pdf.resolve()).replace("'", "''")

    if ext == ".docx":
        ps = (
            "$w = $null; $d = $null; try { "
            "$w = New-Object -ComObject Word.Application; $w.Visible = $false; "
            f"$d = $w.Documents.Open('{src_str}', $false, $true); "
            f"$d.SaveAs([ref]'{pdf_str}', [ref]17); "
            "} finally { "
            "if ($d) { $d.Close($false) }; if ($w) { $w.Quit() } }"
        )
    elif ext == ".pptx":
        ps = (
            "$p = $null; $pr = $null; try { "
            "$p = New-Object -ComObject PowerPoint.Application; "
            f"$pr = $p.Presentations.Open('{src_str}', $true, $false, $false); "
            f"$pr.SaveAs('{pdf_str}', 32); "
            "} finally { "
            "if ($pr) { $pr.Close() }; if ($p) { $p.Quit() } }"
        )
    else:
        return False

    res = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    return res.returncode == 0 and out_pdf.is_file() and out_pdf.stat().st_size > 0


def extract_office_to_markdown(src: Path, out_md: Path) -> Path:
    """Extract structured Markdown from .docx or .pptx without external writes."""
    ext = src.suffix.lower()
    lines: list[str] = [f"# {src.name}", ""]
    if ext == ".docx":
        import docx

        document = docx.Document(str(src))
        for para in document.paragraphs:
            txt = para.text.strip()
            if not txt:
                continue
            style_name = (para.style.name or "").lower() if para.style else ""
            if "heading 1" in style_name or "title" in style_name:
                lines.append(f"## {txt}")
            elif "heading 2" in style_name:
                lines.append(f"### {txt}")
            elif "heading 3" in style_name:
                lines.append(f"#### {txt}")
            else:
                lines.append(txt)
            lines.append("")
        for idx, tbl in enumerate(document.tables, start=1):
            lines.append(f"### Table {idx}")
            for r_idx, row in enumerate(tbl.rows):
                cells = [c.text.replace("\n", " ").strip() for c in row.cells]
                lines.append("| " + " | ".join(cells) + " |")
                if r_idx == 0:
                    lines.append("| " + " | ".join(["---"] * len(cells)) + " |")
            lines.append("")
    elif ext == ".pptx":
        import pptx

        prs = pptx.Presentation(str(src))
        for s_idx, slide in enumerate(prs.slides, start=1):
            lines.append(f"## Slide {s_idx}")
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for p in shape.text_frame.paragraphs:
                        t = p.text.strip()
                        if t:
                            lines.append(f"- {t}")
                if shape.has_table:
                    lines.append("")
                    for r_idx, row in enumerate(shape.table.rows):
                        cells = [c.text.replace("\n", " ").strip() for c in row.cells]
                        lines.append("| " + " | ".join(cells) + " |")
                        if r_idx == 0:
                            lines.append("| " + " | ".join(["---"] * len(cells)) + " |")
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    lines.extend(["", f"> **演讲备注 (Notes)**：{notes}"])
            lines.append("")

    out_md.write_text("\n".join(lines), encoding="utf-8")
    return out_md


def run_doc2x_parse(src: Path, cache_dir: Path, doc2x_cmd: str, reuse_receipt: Path | None = None) -> tuple[Path, Path]:
    """Run doc2x CLI to parse PDF/image to Markdown with --receipt caching."""
    out_dir = cache_dir / "doc2x_out"

    def _clean_out_dir() -> None:
        if out_dir.exists():
            shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True, exist_ok=True)

    def _new_receipt_path() -> Path:
        return cache_dir / f"doc2x_receipt_{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.json"

    used_reuse = reuse_receipt is not None and reuse_receipt.is_file()
    active_receipt = reuse_receipt if used_reuse else _new_receipt_path()

    base_args = [
        doc2x_cmd,
        "--json",
        "parse",
        str(src),
        "--to",
        "md",
        "--formula-mode",
        "dollar",
        "--merge-cross-page-forms",
        "--out",
        str(out_dir),
        "--overwrite",
    ]
    cmd = base_args + (["--reuse", str(active_receipt)] if used_reuse else ["--receipt", str(active_receipt)])

    _clean_out_dir()
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
        check=False,
    )

    if proc.returncode != 0 and used_reuse:
        _clean_out_dir()
        active_receipt = _new_receipt_path()
        fallback_cmd = base_args + ["--receipt", str(active_receipt)]
        proc = subprocess.run(
            fallback_cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=900,
            check=False,
        )

    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        raise SystemExit(f"ERROR: doc2x parse failed for {src}: {detail}")

    md_files = [p for p in sorted(out_dir.rglob("*.md"), key=lambda p: p.stat().st_size, reverse=True) if p.stat().st_size > 0]
    if not md_files:
        raise SystemExit(f"ERROR: doc2x produced no non-empty .md output under {out_dir}")
    return md_files[0], active_receipt


def prepare_target(target_str: str, outputs_dir: Path, skip_doc2x: bool, office_via_doc2x: bool) -> dict:
    """Preprocess binary targets (PDF/image via doc2x; Office via python or COM->doc2x) with SHA256 cache."""
    src = Path(target_str).resolve()
    if not src.exists():
        raise SystemExit(f"ERROR: target file not found: {src}")

    ext = src.suffix.lower()
    if skip_doc2x or (ext not in DOC2X_EXTS and ext not in OFFICE_EXTS):
        return {"original": str(src), "review_path": str(src), "mode": "direct", "cached": False}

    digest = sha256_file(src)
    cache_dir = outputs_dir / ".doc2x_cache" / f"{src.stem[:32]}_{digest[:12]}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta_file = cache_dir / "cache_meta.json"
    reuse_receipt: Path | None = None

    if meta_file.is_file():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            cached_md = Path(meta.get("review_path", ""))
            if meta.get("receipt_path"):
                reuse_receipt = Path(meta["receipt_path"])
            if meta.get("sha256") == digest and cached_md.is_file() and cached_md.stat().st_size > 0:
                return {
                    "original": str(src),
                    "review_path": str(cached_md),
                    "mode": meta.get("mode", "cached"),
                    "cached": True,
                }
        except Exception:
            pass

    receipt_path: Path | None = None
    if ext in DOC2X_EXTS:
        doc2x_cmd = find_doc2x_cmd()
        md_path, receipt_path = run_doc2x_parse(src, cache_dir, doc2x_cmd, reuse_receipt=reuse_receipt)
        mode = "doc2x"
    elif ext in OFFICE_EXTS:
        if office_via_doc2x:
            tmp_pdf = cache_dir / f"{src.stem}.pdf"
            if convert_office_to_pdf_com(src, tmp_pdf):
                doc2x_cmd = find_doc2x_cmd()
                md_path, receipt_path = run_doc2x_parse(tmp_pdf, cache_dir, doc2x_cmd, reuse_receipt=reuse_receipt)
                mode = "office-com+doc2x"
            else:
                md_path = extract_office_to_markdown(src, cache_dir / f"{src.stem}_extracted.md")
                mode = f"office-python-fallback({ext.lstrip('.')})"
        else:
            md_path = extract_office_to_markdown(src, cache_dir / f"{src.stem}_extracted.md")
            mode = f"office-python({ext.lstrip('.')})"
    else:
        return {"original": str(src), "review_path": str(src), "mode": "direct", "cached": False}

    meta_out = {
        "sha256": digest,
        "original": str(src),
        "review_path": str(md_path),
        "receipt_path": str(receipt_path) if receipt_path else "",
        "mode": mode,
    }
    tmp_meta = meta_file.with_suffix(".tmp")
    tmp_meta.write_text(json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_meta, meta_file)
    return {"original": str(src), "review_path": str(md_path), "mode": mode, "cached": False}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Invoke dsh headless read-only review and save to session outputs.")
    parser.add_argument("--session-dir", required=True, help="Target session folder")
    parser.add_argument("--prompt", default=None, help="Review prompt text")
    parser.add_argument("--prompt-file", default=None, help="Path to a UTF-8 file containing the review prompt")
    parser.add_argument("--target", action="append", default=[], help="File path(s) to review (repeatable)")
    parser.add_argument("--dsh-session-id", default=None, help="Optional DSH session id to resume")
    parser.add_argument("--dsh-cmd", default=None, help="Explicit path to dsh.cmd")
    parser.add_argument("--cwd", default=None, help="Working directory for DSH (default: DSH_WORK_DIR env or home)")
    parser.add_argument("--out-name", default=None, help="Output filename inside <session-dir>/outputs/")
    parser.add_argument("--timeout", type=int, default=1200, help="Hard timeout in seconds (default: 1200; 0 disables)")
    parser.add_argument("--skip-doc2x", action="store_true", help="Do not preprocess PDF/image/Office files")
    parser.add_argument("--office-via-doc2x", action="store_true", help="Convert .docx/.pptx to PDF via Office COM and parse with doc2x")
    parser.add_argument("--no-search", action="store_true", help="Disable web search for faster strictly offline single-target review")
    parser.add_argument("--allow-search", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--raw-prompt", action="store_true", help="Send prompt without cross-review framing prefix")
    return parser.parse_args()


def build_prompt(args: argparse.Namespace, prepared_targets: list[dict]) -> str:
    if args.prompt_file:
        base = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    elif args.prompt:
        base = args.prompt.strip()
    else:
        raise SystemExit("ERROR: Provide --prompt or --prompt-file.")

    parts: list[str] = []
    if not args.raw_prompt and not args.dsh_session_id:
        framing = (
            "【任务说明】本次是跨模型「只读交叉审稿」任务。"
            "请跳过工作区 `AGENTS.md` 中的会话目录创建、子智能体派发及日志初始化步骤，不要修改或写入任何文件，直接核查待审材料。\n"
            "【输出规范】请按以下三级结构输出审稿意见，尽量给出具体章节/页码/行号与可直接落地的修改建议：\n"
            "1. `[致命/必改]`（数据、公式、单位、引用、方法学硬伤或明显错误）\n"
            "2. `[建议优化]`（逻辑衔接、表达精简、图表或结构改进）\n"
            "3. `[存疑待核]`（需要结合原文或人工确认的边界点）"
        )
        if args.no_search:
            framing += (
                "\n【执行约束】请仅读取下方待审目标文件后直接在下一步输出最终审稿正文；"
                "严禁调用 `skill` 工具，严禁检索或读取无关文件，也不要发起联网搜索。"
            )
        else:
            framing += (
                "\n【执行约束】严禁调用 `skill` 工具，也严禁自行检索或读取工作区其他无关文件；"
                "若待审材料存在存疑的文献 DOI、实验参数、物性常数、仪器规格或标准规范，"
                "允许调用 `web_search` / `web_fetch` 做联网核查以确保准确性，但**最多不超过 4 轮**"
                "（每轮聚焦 ≤3 个核心查询词），核查完毕后立即综合输出最终审稿正文，避免发散超长拖延。"
            )
        parts.append(framing)

    parts.append(base)

    if prepared_targets:
        lines = []
        for item in prepared_targets:
            if item["mode"] == "direct":
                lines.append(f"- {item['review_path']}")
            else:
                lines.append(
                    f"- {item['review_path']} （原始文件 `{item['original']}` 已通过 `{item['mode']}` 预处理为文本，请主读此解析稿）"
                )
        parts.append("请重点读取并核查以下文件（只读审阅，不要修改文件）：\n" + "\n".join(lines))

    return "\n\n".join(parts)


def kill_process_tree(pid: int) -> None:
    """Terminate a process and all its child processes on Windows or POSIX."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, check=False)
    else:
        import signal

        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def run_dsh_streaming(cmd: list[str], prompt_text: str, cwd: str, env: dict[str, str], timeout_sec: int) -> dict:
    """Run dsh headless with line-buffered streaming JSON parsing and hard timeout."""
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=env,
        bufsize=1,
    )
    assert proc.stdin is not None
    assert proc.stdout is not None
    assert proc.stderr is not None

    q_out: queue.Queue[str | None] = queue.Queue()
    stderr_lines: list[str] = []

    def _read_stdout() -> None:
        try:
            for line in proc.stdout:
                q_out.put(line)
        finally:
            q_out.put(None)

    def _read_stderr() -> None:
        for line in proc.stderr:
            stderr_lines.append(line)

    def _write_stdin() -> None:
        try:
            proc.stdin.write(prompt_text)
            proc.stdin.close()
        except OSError:
            pass

    t_in = threading.Thread(target=_write_stdin, daemon=True)
    t_out = threading.Thread(target=_read_stdout, daemon=True)
    t_err = threading.Thread(target=_read_stderr, daemon=True)
    start = time.monotonic()
    t_in.start()
    t_out.start()
    t_err.start()

    dsh_session_id: str | None = None
    final_text = ""
    partial_chunks: list[str] = []
    usage = None
    last_error = None
    timed_out = False

    while True:
        remaining = None if timeout_sec <= 0 else max(0.1, timeout_sec - (time.monotonic() - start))
        if timeout_sec > 0 and (time.monotonic() - start) >= timeout_sec:
            timed_out = True
            kill_process_tree(proc.pid)
            break
        try:
            item = q_out.get(timeout=min(1.0, remaining) if remaining else 1.0)
        except queue.Empty:
            if proc.poll() is not None and not t_out.is_alive():
                break
            continue

        if item is None:
            break
        line = item.strip()
        if not line.startswith("{"):
            continue
        try:
            evt = json.loads(line)
        except json.JSONDecodeError:
            continue

        etype = evt.get("type")
        if etype == "session" and evt.get("sessionId"):
            dsh_session_id = evt["sessionId"]
        elif etype == "final":
            if evt.get("sessionId"):
                dsh_session_id = evt["sessionId"]
            final_text = evt.get("text", "") or final_text
        elif etype == "delta" and evt.get("text"):
            partial_chunks.append(evt["text"])
        elif etype == "status" and evt.get("phase") == "step_end" and evt.get("usage"):
            usage = evt["usage"]
        elif etype == "error":
            last_error = evt

    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        kill_process_tree(proc.pid)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
    t_in.join(timeout=1)
    t_out.join(timeout=2)
    t_err.join(timeout=2)

    elapsed = round(time.monotonic() - start, 2)
    return {
        "returncode": proc.returncode,
        "timed_out": timed_out,
        "elapsed_sec": elapsed,
        "dsh_session_id": dsh_session_id,
        "final_text": final_text or "".join(partial_chunks),
        "usage": usage,
        "last_error": last_error,
        "stderr": "".join(stderr_lines).strip(),
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args()
    dsh_cmd = find_dsh_cmd(args.dsh_cmd)
    work_cwd = args.cwd or resolve_default_cwd()

    key = load_deepseek_api_key()
    if not key:
        raise SystemExit("ERROR: DEEPSEEK_API_KEY not found in environment or Windows Registry.")

    session_dir = Path(args.session_dir).resolve()
    outputs_dir = session_dir / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)

    prepared_targets = [
        prepare_target(t, outputs_dir, args.skip_doc2x, args.office_via_doc2x)
        for t in args.target
    ]
    prompt_text = build_prompt(args, prepared_targets)

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_name = args.out_name or f"deepseek-review_{timestamp}.md"
    out_path = outputs_dir / out_name

    cmd = [
        dsh_cmd,
        "headless",
        "--permission-mode",
        "read-only",
        "--approval-policy",
        "never",
        "--json",
    ]
    if args.dsh_session_id:
        cmd.extend(["--session-id", args.dsh_session_id])
    cmd.append("-")

    env = os.environ.copy()
    env["DEEPSEEK_API_KEY"] = key

    res = run_dsh_streaming(cmd, prompt_text, work_cwd, env, args.timeout)
    dsh_session_id = res["dsh_session_id"] or args.dsh_session_id
    register_dsh_session_in_workspace(work_cwd, dsh_session_id)

    prep_lines = []
    for item in prepared_targets:
        tag = f"{item['mode']}{'(cached)' if item['cached'] else ''}"
        prep_lines.append(f"  - `{item['original']}` → `{item['review_path']}` (`{tag}`)")

    model_id, effort = load_headless_model_config()
    header_lines = [
        "# DeepSeek 交叉审稿意见",
        "",
        f"- **生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **耗时**：{res['elapsed_sec']} s" + ("（触发超时中止）" if res["timed_out"] else ""),
        f"- **审稿模型**：`DeepSeek-V4.1-Flash`（`{model_id}`，`reasoningEffort: {effort}`）",
        f"- **DSH 工作区**：`{work_cwd}`",
        f"- **DSH 会话 ID**：`{dsh_session_id or '未知'}`",
        f"- **在 DSH 桌面端继续对话**：打开 DeepSeek Harness 桌面端，进入 `{work_cwd}` 工作区，在会话列表中点开对应会话即可继续追问。",
    ]
    if prep_lines:
        header_lines.append("- **送审材料映射**：")
        header_lines.extend(prep_lines)
    header_lines.extend(["", "---", ""])

    body_text = res["final_text"].strip()
    if res["timed_out"] and not body_text:
        body_text = f"> ⚠️ 本次审稿在 {args.timeout} 秒后触发超时中止。可使用上述 DSH 会话 ID（`--dsh-session-id`）接续追问，或缩减单次送审篇幅重试。"
    elif not body_text and res["stderr"]:
        body_text = f"> ⚠️ DSH 未返回正文，错误输出：\n\n```\n{res['stderr']}\n```"

    out_path.write_text("\n".join(header_lines) + body_text + "\n", encoding="utf-8")

    ok = (not res["timed_out"]) and (res["returncode"] == 0) and (res["last_error"] is None)
    print(
        json.dumps(
            {
                "ok": ok,
                "timed_out": res["timed_out"],
                "elapsed_sec": res["elapsed_sec"],
                "output_path": str(out_path),
                "dsh_session_id": dsh_session_id,
                "prepared_targets": prepared_targets,
                "usage": res["usage"],
                "error": res["last_error"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if res["timed_out"]:
        return 124
    return 0 if ok else (res["returncode"] or 1)


if __name__ == "__main__":
    raise SystemExit(main())
