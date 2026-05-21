#!/usr/bin/env python3
"""
custom-copy-command-claude
Claude Code UserPromptSubmit hook that adds /custom-copy to your prompt box.

Usage:
  /custom-copy           — copy the most recent response
  /custom-copy 3         — copy the 3rd most recent response
  /custom-copy last 5    — copy the 5 most recent responses concatenated
  /custom-copy list      — list the 10 most recent responses with previews
  /custom-copy list 20   — list 20 responses
  /custom-copy find "kw" — find responses containing a keyword
  /custom-copy debug     — show raw content then copy
"""

import sys
import json
import re
import os
import ctypes
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime, timezone

COMMAND = "/custom-copy"
PREVIEW_LENGTH = 60
DEFAULT_LIST_COUNT = 10
LAST_SEPARATOR = "\n\n---\n\n"

PATTERN = re.compile(
    r"^/custom-copy"
    r"(?:\s+(?:list(?:\s+\d+)?|last\s+\d+|find\s+\"[^\"]+\"|debug(?:\s+\d+)?|\d+))?"
    r"\s*$"
)


# ---------------------------------------------------------------------------
# Clipboard
# ---------------------------------------------------------------------------

def copy_to_clipboard(text: str) -> None:
    if sys.platform == "win32":
        _copy_windows(text)
    elif sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True)
    else:
        _copy_linux(text)


def _copy_windows(text: str) -> None:
    """Direct Windows API call — handles all Unicode without external tools."""
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    encoded = text.encode("utf-16-le")
    k32 = ctypes.windll.kernel32
    u32 = ctypes.windll.user32

    h = k32.GlobalAlloc(GMEM_MOVEABLE, len(encoded) + 2)
    p = k32.GlobalLock(h)
    ctypes.memmove(p, encoded, len(encoded))
    k32.GlobalUnlock(h)

    u32.OpenClipboard(None)
    u32.EmptyClipboard()
    u32.SetClipboardData(CF_UNICODETEXT, h)
    u32.CloseClipboard()


def _copy_linux(text: str) -> None:
    for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        try:
            subprocess.run(cmd, input=text.encode("utf-8"), check=True)
            return
        except FileNotFoundError:
            continue
    _err("No clipboard utility found (xclip or xsel required on Linux).")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Transcript parsing
# ---------------------------------------------------------------------------

def load_responses(transcript_path: str, limit: int) -> list[dict]:
    groups: dict[str, dict] = {}
    order: list[str] = []

    with open(transcript_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue

            msg = entry.get("message", {})
            if msg.get("role") != "assistant":
                continue

            req_id = entry.get("requestId", "")
            content_list = msg.get("content", [])
            text = content_list[0].get("text", "") if content_list else ""
            ts = entry.get("timestamp") or msg.get("timestamp", "")

            if req_id not in groups:
                groups[req_id] = {"requestId": req_id, "content": text, "timestamp": ts}
                order.append(req_id)
            else:
                if text:
                    groups[req_id]["content"] += "\n" + text
                groups[req_id]["timestamp"] = ts

    result = [groups[r] for r in order if groups[r]["content"].strip()]
    result.reverse()  # newest first
    return result[:limit]


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def generate_preview(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line[:PREVIEW_LENGTH] + ("..." if len(line) > PREVIEW_LENGTH else "")
    return "<empty response>"


def format_time_ago(ts: str) -> str:
    if not ts:
        return ""
    try:
        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        diff = (datetime.now(timezone.utc) - t).total_seconds()
        if diff < 60:
            return f"[{diff:4.1f} sec ago]"
        elif diff < 3600:
            return f"[{diff / 60:4.1f} min ago]"
        else:
            return f"[{diff / 3600:4.2f} hrs ago]"
    except Exception:
        return ""


def _err(msg: str) -> None:
    print(msg, file=sys.stderr)


def _block(reason: str) -> None:
    print(json.dumps({"decision": "block", "reason": reason}))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    # Read stdin — buffer may not be available in all shell/caller contexts
    try:
        raw = sys.stdin.buffer.read()
    except AttributeError:
        raw = sys.stdin.read().encode("utf-8")

    if not raw:
        _err("Error: no input received.")
        sys.exit(1)

    # Decode robustly: try UTF-8-sig (strips BOM), plain UTF-8, then latin-1 fallback
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            data = json.loads(raw.decode(enc))
            break
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    else:
        _err("Error: invalid JSON input.")
        sys.exit(1)

    prompt = data.get("prompt", "").strip()
    transcript_path = data.get("transcript_path", "")

    # Fast exit — not our command
    if not prompt.startswith(COMMAND):
        sys.exit(0)

    if not PATTERN.match(prompt):
        sys.exit(0)

    if not transcript_path or not Path(transcript_path).is_file():
        _err("No valid transcript path found.")
        sys.exit(1)

    # Parse subcommand
    list_m  = re.match(r"^/custom-copy\s+list(?:\s+(\d+))?\s*$", prompt)
    last_m  = re.match(r"^/custom-copy\s+last\s+(\d+)\s*$", prompt)
    find_m  = re.match(r"^/custom-copy\s+find\s+\"([^\"]+)\"\s*$", prompt)
    debug_m = re.match(r"^/custom-copy\s+debug(?:\s+(\d+))?\s*$", prompt)
    idx_m   = re.match(r"^/custom-copy\s+(\d+)\s*$", prompt)

    load_limit = int(list_m.group(1)) if list_m and list_m.group(1) else (
        DEFAULT_LIST_COUNT if list_m else 99999
    )
    responses = load_responses(transcript_path, load_limit)

    if not responses:
        _err("No assistant text responses found.")
        sys.exit(1)

    # LIST
    if list_m:
        _err(f"Available responses (newest first, 1-{len(responses)}):")
        for i in range(len(responses) - 1, -1, -1):
            t = format_time_ago(responses[i]["timestamp"])
            _err(f"  {i+1:3d} {t}: {generate_preview(responses[i]['content'])}")
        sys.exit(2)

    # FIND
    if find_m:
        term = find_m.group(1)
        _err(f'Searching for "{term}":')
        found = 0
        for i in range(len(responses) - 1, -1, -1):
            if term.lower() in responses[i]["content"].lower():
                found += 1
                t = format_time_ago(responses[i]["timestamp"])
                _err(f"  {i+1:3d} {t}: {generate_preview(responses[i]['content'])}")
        _err(f'No responses found matching "{term}"' if found == 0 else f"Found {found} matching responses")
        sys.exit(2)

    # LAST N
    if last_m:
        n = min(int(last_m.group(1)), len(responses))
        # responses[0]=newest; output oldest-first
        parts = [responses[i]["content"] for i in range(n - 1, -1, -1)]
        copy_to_clipboard(LAST_SEPARATOR.join(parts))
        _block(f"Last {n} Claude responses copied to clipboard!")
        sys.exit(0)

    # SINGLE / DEBUG
    num = 1
    if debug_m and debug_m.group(1):
        num = int(debug_m.group(1))
    elif idx_m:
        num = int(idx_m.group(1))

    if num < 1 or num > len(responses):
        _err(f"Invalid response number {num}. Available: 1-{len(responses)}")
        for i, r in enumerate(responses):
            _err(f"  {i+1}: {generate_preview(r['content'])}")
        sys.exit(2)

    selected = responses[num - 1]["content"]

    if debug_m:
        _err("=== DEBUG MODE ===")
        _err(selected)
        _err(f"\nBytes: {len(selected.encode('utf-8'))}  Chars: {len(selected)}")
        _err("Copying to clipboard...")

    copy_to_clipboard(selected)

    if debug_m:
        sys.exit(2)
    elif num == 1:
        _block("Latest Claude response copied to clipboard!")
    else:
        _block(f"Claude response #{num} copied to clipboard!")
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
