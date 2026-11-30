#!/usr/bin/env python3
"""Dual-mode bridge to cloud Qoder CN CLI over SSH for 3rd-party review and controlled cloud dev."""

from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import os
import queue
import shlex
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

TOOLS_DIR = Path(os.environ.get("TOOLS_DIR", r"D:\AGYTools"))
DSH_REVIEW_PATH = Path(os.environ.get("DSH_REVIEW_PATH", str(TOOLS_DIR / "dsh-review" / "dsh_review.py")))
DEFAULT_HOST = os.environ.get("QODER_SSH_HOST", "my-cloud-ecs")
REMOTE_QODER = os.environ.get("REMOTE_QODER_BIN", "/root/.qoder-cn/entry/qodercn")
REVIEW_WORKDIR = os.environ.get("QODER_REVIEW_WORKDIR", "/root/review-box")
DEV_WORKDIR = os.environ.get("QODER_DEV_WORKDIR", "/root/workspace")
DEFAULT_REVIEW_MODEL = "qwencloud-cn/qwen4.0-max-tp"
DEFAULT_DEV_MODEL = "qwencloud-cn/qwen3.8-flash-tp"
REVIEW_ALLOWED_TOOLS_SEARCH = "Read,Glob,Grep,WebSearch,WebFetch"
REVIEW_ALLOWED_TOOLS_OFFLINE = "Read,Glob,Grep"
REVIEW_DISALLOWED_TOOLS = (
    "Write,Edit,MultiEdit,Bash,NotebookEdit,"
    "CreateGoal,CronCreate,CronDelete,UpdateGoal,Workflow,Agent"
)


def load_prepare_target():
    """Reuse prepare_target from dsh_review.py to avoid duplicating doc2x/Office extraction."""
    if not DSH_REVIEW_PATH.is_file():
        return None
    spec = importlib.util.spec_from_file_location("dsh_review", str(DSH_REVIEW_PATH))
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, "prepare_target", None)


def kill_process_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, check=False)
    else:
        import signal

        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def run_ssh_script(host: str, script: str, timeout_sec: int = 60) -> subprocess.CompletedProcess[str]:
    b64 = base64.b64encode(script.encode("utf-8")).decode("ascii")
    return subprocess.run(
        ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", host, f"echo {b64} | base64 -d | bash"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
        check=False,
    )


def upload_targets(
    host: str,
    remote_dir: str,
    prepared_targets: list[dict],
) -> list[dict]:
    """Upload preprocessed local files into remote_dir via scp."""
    if not prepared_targets:
        return []
    prep = run_ssh_script(host, f"mkdir -p {shlex.quote(remote_dir)}", timeout_sec=30)
    if prep.returncode != 0:
        raise SystemExit(f"ERROR: failed to create remote dir {remote_dir}: {prep.stderr.strip()}")

    uploaded: list[dict] = []
    seen_names: set[str] = set()
    for idx, item in enumerate(prepared_targets, start=1):
        local_path = Path(item["review_path"]).resolve()
        base_name = local_path.name
        if base_name in seen_names:
            base_name = f"{idx}_{base_name}"
        seen_names.add(base_name)
        remote_path = f"{remote_dir.rstrip('/')}/{base_name}"
        scp_res = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", str(local_path), f"{host}:{remote_path}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            check=False,
        )
        if scp_res.returncode != 0:
            raise SystemExit(f"ERROR: scp failed for {local_path}: {scp_res.stderr.strip()}")
        uploaded.append({**item, "remote_path": remote_path})
    return uploaded


def build_prompt(
    args: argparse.Namespace,
    uploaded_targets: list[dict],
    remote_targets: list[str],
) -> str:
    if args.prompt_file:
        base = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    elif args.prompt:
        base = args.prompt.strip()
    else:
        raise SystemExit("ERROR: Provide --prompt or --prompt-file.")

    parts: list[str] = []
    if not args.raw_prompt and not args.qoder_session_id:
        if args.mode == "review":
            review_intro = (
                "【任务说明】本次是由 Antigravity 发起的「第三方异构只读盲审」任务（已禁止写入/Shell 工具）。"
                "请不要修改或写入任何文件，直接基于独立第三视角核查待审材料，重点捕捉逻辑断层、方法漏洞、可读性障碍与工程边界问题。\n"
                "【输出规范】请按以下三级结构输出审稿意见，尽量给出具体章节/段落/行号与可落地修改建议：\n"
                "1. `[致命/必改]`\n"
                "2. `[建议优化]`\n"
                "3. `[存疑待核]`"
            )
            if args.no_search:
                review_intro += "\n【执行约束】仅基于下方上传材料进行离线只读核查，不要调用联网搜索工具。"
            else:
                review_intro += (
                    "\n【联网与核查】已开放只读联网工具（`WebSearch` / `WebFetch`）：遇到存疑的文献 DOI、期刊数据、物理常数、仪器规格或标准规范时，"
                    "请主动联网核查（建议控制在 1～4 轮、每轮 ≤3 个核心查询词）以确保准确性；"
                    "若已一并上传参考原文或数据文件，请用 `Read` 对照核验。"
                )
            parts.append(review_intro)
        else:
            parts.append(
                "【任务说明】本次是由 Antigravity 委托执行的「云端开发/维护任务」。"
                "请严格遵循 `/root/workspace/AGENTS.md`（优先使用 `git` 留痕、Python 依赖装入 `venv`、修改 Nginx 前备份并执行 `nginx -t`、完成后实测验证后再汇报结果）。"
            )

    parts.append(base)

    file_lines: list[str] = []
    for item in uploaded_targets:
        if item["mode"] == "direct":
            file_lines.append(f"- {item['remote_path']}")
        else:
            file_lines.append(
                f"- {item['remote_path']} （由本地 `{Path(item['original']).name}` 经 `{item['mode']}` 预处理，请主读此文件）"
            )
    for rt in remote_targets:
        file_lines.append(f"- {rt}")
    if file_lines:
        verb = "只读核查" if args.mode == "review" else "读取/参考"
        parts.append(f"请{verb}以下服务器文件：\n" + "\n".join(file_lines))

    return "\n\n".join(parts)


def run_remote_qoder_streaming(
    host: str,
    remote_workdir: str,
    prompt_text: str,
    args: argparse.Namespace,
) -> dict:
    """Execute qodercn -p -o stream-json over SSH using base64 stdin script with hard timeout."""
    prompt_b64 = base64.b64encode(prompt_text.encode("utf-8")).decode("ascii")

    q_args = [
        REMOTE_QODER,
        "-p",
        "-o",
        "stream-json",
        "-w",
        remote_workdir,
    ]
    if args.mode == "review":
        allowed = REVIEW_ALLOWED_TOOLS_OFFLINE if args.no_search else REVIEW_ALLOWED_TOOLS_SEARCH
        disallowed = f"{REVIEW_DISALLOWED_TOOLS},WebSearch,WebFetch" if args.no_search else REVIEW_DISALLOWED_TOOLS
        q_args.extend(
            [
                "--permission-mode",
                "dont_ask",
                "--allowed-tools",
                allowed,
                "--disallowed-tools",
                disallowed,
            ]
        )
    else:
        q_args.extend(["--permission-mode", args.dev_permission_mode])
    resolved_model = args.model
    if not resolved_model and not args.qoder_session_id:
        resolved_model = DEFAULT_REVIEW_MODEL if args.mode == "review" else DEFAULT_DEV_MODEL
    if resolved_model:
        q_args.extend(["-m", resolved_model])
    if args.reasoning_effort:
        q_args.extend(["--reasoning-effort", args.reasoning_effort])
    if args.qoder_session_id:
        q_args.extend(["-r", args.qoder_session_id])

    cmd_str = " ".join(shlex.quote(a) for a in q_args)
    remote_script = (
        'export PATH="$HOME/.local/bin:$HOME/.qoder-cn/entry:$PATH"\n'
        f"mkdir -p {shlex.quote(remote_workdir)}\n"
        "TMP_P=$(mktemp /tmp/qoder_prompt_XXXXXX.txt)\n"
        'trap \'rm -f "$TMP_P"\' EXIT\n'
        f"printf '%s' {shlex.quote(prompt_b64)} | base64 -d > \"$TMP_P\"\n"
        f"{cmd_str} < \"$TMP_P\"\n"
    )
    script_b64 = base64.b64encode(remote_script.encode("utf-8")).decode("ascii")

    proc = subprocess.Popen(
        ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", host, f"echo {script_b64} | base64 -d | bash"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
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

    t_out = threading.Thread(target=_read_stdout, daemon=True)
    t_err = threading.Thread(target=_read_stderr, daemon=True)
    start = time.monotonic()
    t_out.start()
    t_err.start()

    session_id: str | None = args.qoder_session_id
    active_model: str | None = args.model
    assistant_texts: list[str] = []
    result_text = ""
    usage = None
    model_usage = None
    is_error = False
    timed_out = False

    while True:
        remaining = None if args.timeout <= 0 else max(0.1, args.timeout - (time.monotonic() - start))
        if args.timeout > 0 and (time.monotonic() - start) >= args.timeout:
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

        if evt.get("session_id"):
            session_id = evt["session_id"]
        etype = evt.get("type")
        if etype == "system" and evt.get("subtype") == "init" and evt.get("model"):
            active_model = evt["model"]
        elif etype == "assistant":
            msg = evt.get("message") or {}
            for blk in msg.get("content") or []:
                if isinstance(blk, dict) and blk.get("type") == "text" and blk.get("text"):
                    assistant_texts.append(blk["text"])
        elif etype == "result":
            result_text = evt.get("result") or result_text
            is_error = bool(evt.get("is_error"))
            usage = evt.get("usage") or usage
            model_usage = evt.get("modelUsage") or model_usage

    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        kill_process_tree(proc.pid)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
    t_out.join(timeout=2)
    t_err.join(timeout=2)

    return {
        "returncode": proc.returncode,
        "timed_out": timed_out,
        "elapsed_sec": round(time.monotonic() - start, 2),
        "session_id": session_id,
        "model": active_model,
        "final_text": (result_text or "\n\n".join(assistant_texts)).strip(),
        "usage": usage,
        "model_usage": model_usage,
        "is_error": is_error,
        "stderr": "".join(stderr_lines).strip(),
    }


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Bridge Antigravity to cloud Qoder CN CLI in review or dev mode.")
    p.add_argument("--mode", choices=("review", "dev"), default="review", help="review (read-only) or dev (workspace edits)")
    p.add_argument("--session-dir", required=True, help="Target Antigravity session folder")
    p.add_argument("--prompt", default=None, help="Prompt text")
    p.add_argument("--prompt-file", default=None, help="UTF-8 prompt file")
    p.add_argument("--target", action="append", default=[], help="Local file(s) to preprocess and upload (repeatable)")
    p.add_argument("--remote-target", action="append", default=[], help="Existing path(s) on the remote host (repeatable)")
    p.add_argument(
        "--model",
        default=None,
        help="Model ID/name override (auto-defaults to qwen4.0-max-tp for review and qwen3.8-flash-tp for dev)",
    )
    p.add_argument("--reasoning-effort", default=None, help="Optional reasoning effort (low/medium/high)")
    p.add_argument("--qoder-session-id", default=None, help="Optional Qoder session ID to resume")
    p.add_argument("--host", default=DEFAULT_HOST, help="SSH host alias (default: env QODER_SSH_HOST or my-cloud-ecs)")
    p.add_argument("--remote-workdir", default=None, help="Override remote working directory")
    p.add_argument("--dev-permission-mode", default="bypass_permissions", help="Permission mode in dev mode (default: bypass_permissions)")
    p.add_argument("--out-name", default=None, help="Output filename under <session-dir>/outputs/")
    p.add_argument("--timeout", type=int, default=600, help="Hard timeout in seconds (default: 600)")
    p.add_argument("--skip-doc2x", action="store_true", help="Skip doc2x/Office preprocessing for local files")
    p.add_argument("--office-via-doc2x", action="store_true", help="Convert .docx/.pptx to PDF via Office COM then doc2x")
    p.add_argument("--no-search", action="store_true", help="Disable WebSearch/WebFetch in review mode for strictly offline review")
    p.add_argument("--raw-prompt", action="store_true", help="Send prompt without framing prefix")
    p.add_argument("--keep-remote", action="store_true", help="Keep uploaded temp files under /root/review-box/")
    return p.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args()
    session_dir = Path(args.session_dir).resolve()
    outputs_dir = session_dir / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)

    remote_workdir = args.remote_workdir or (REVIEW_WORKDIR if args.mode == "review" else DEV_WORKDIR)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    remote_upload_dir = f"{REVIEW_WORKDIR}/run_{ts}_{os.getpid()}"

    prep_fn = load_prepare_target()
    prepared_targets: list[dict] = []
    for t in args.target:
        if prep_fn is not None:
            prepared_targets.append(prep_fn(t, outputs_dir, args.skip_doc2x, args.office_via_doc2x))
        else:
            src = Path(t).resolve()
            if not src.exists():
                raise SystemExit(f"ERROR: target file not found: {src}")
            prepared_targets.append({"original": str(src), "review_path": str(src), "mode": "direct", "cached": False})

    uploaded_targets = upload_targets(args.host, remote_upload_dir, prepared_targets) if prepared_targets else []
    prompt_text = build_prompt(args, uploaded_targets, args.remote_target)

    try:
        res = run_remote_qoder_streaming(args.host, remote_workdir, prompt_text, args)
    finally:
        if uploaded_targets and not args.keep_remote:
            run_ssh_script(args.host, f"rm -rf {shlex.quote(remote_upload_dir)}", timeout_sec=20)

    git_summary = ""
    if args.mode == "dev":
        g = run_ssh_script(
            args.host,
            f"if [ -d {shlex.quote(remote_workdir)}/.git ]; then git -C {shlex.quote(remote_workdir)} status -s; echo '---'; git -C {shlex.quote(remote_workdir)} diff --stat; fi",
            timeout_sec=20,
        )
        if g.returncode == 0 and g.stdout.strip():
            git_summary = g.stdout.strip()

    default_prefix = "qoder-review" if args.mode == "review" else "qoder-dev"
    out_path = outputs_dir / (args.out_name or f"{default_prefix}_{ts}.md")

    header = [
        f"# 云端 Qoder {'三方盲审报告' if args.mode == 'review' else '开发任务回执'}",
        "",
        f"- **生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **运行模式**：`{args.mode}`（`{args.host}:{remote_workdir}`）",
        f"- **模型**：`{res['model'] or '默认配置'}`",
        f"- **耗时**：{res['elapsed_sec']} s" + ("（触发超时中止）" if res["timed_out"] else ""),
        f"- **Qoder 会话 ID**：`{res['session_id'] or '未知'}`",
    ]
    if uploaded_targets:
        header.append("- **送审上传文件**：")
        for u in uploaded_targets:
            header.append(f"  - `{u['original']}` → `{u['remote_path']}` (`{u['mode']}`)")
    header.extend(["", "---", ""])

    body = res["final_text"]
    if res["timed_out"] and not body:
        body = f"> ⚠️ 任务在 {args.timeout} 秒后触发超时中止。可使用 `--qoder-session-id {res['session_id']}` 续接。"
    elif not body and res["stderr"]:
        body = f"> ⚠️ 远端未返回正文：\n\n```\n{res['stderr']}\n```"
    if git_summary:
        body += f"\n\n---\n\n## 远端 Git 变更摘要\n\n```\n{git_summary}\n```"

    out_path.write_text("\n".join(header) + body + "\n", encoding="utf-8")

    ok = (not res["timed_out"]) and (res["returncode"] == 0) and (not res["is_error"])
    print(
        json.dumps(
            {
                "ok": ok,
                "mode": args.mode,
                "timed_out": res["timed_out"],
                "elapsed_sec": res["elapsed_sec"],
                "output_path": str(out_path),
                "qoder_session_id": res["session_id"],
                "model": res["model"],
                "usage": res["usage"],
                "model_usage": res["model_usage"],
                "stderr": res["stderr"],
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
