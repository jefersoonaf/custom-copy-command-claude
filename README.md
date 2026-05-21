# custom-copy-command-claude

A [Claude Code](https://claude.ai/code) hook that adds a `/custom-copy` command to copy Claude's responses to your clipboard — including the ability to **copy the last N responses at once**.

Written in Python. Distributed as a **standalone binary** for Windows, Linux, and macOS — no Python or other dependencies required.

## Commands

| Command | Description |
|---|---|
| `/custom-copy` | Copy the most recent response |
| `/custom-copy 3` | Copy the 3rd most recent response |
| `/custom-copy last 5` | Copy the 5 most recent responses concatenated |
| `/custom-copy list` | List the 10 most recent responses with previews |
| `/custom-copy list 20` | List the 20 most recent responses |
| `/custom-copy find "keyword"` | Find responses containing a keyword |
| `/custom-copy debug` | Show raw content then copy |

When using `last N`, responses are joined with `---` separators in chronological order (oldest first).

## Installation

### 1. Download the binary for your OS

Go to the [latest release](../../releases/latest) and download:

| OS | File |
|---|---|
| Windows | `custom-copy-command-claude-windows.exe` |
| Linux | `custom-copy-command-claude-linux` |
| macOS | `custom-copy-command-claude-macos` |

### 2. Place it somewhere permanent

**Windows:**
```
C:\Users\YOUR_USER\.local\bin\custom-copy-command-claude-windows.exe
```

**Linux / macOS:**
```bash
chmod +x custom-copy-command-claude-linux   # or -macos
mv custom-copy-command-claude-linux ~/.local/bin/custom-copy-command-claude
```

### 3. Add the hook to `~/.claude/settings.json`

**Windows** (`%USERPROFILE%\.claude\settings.json`):
```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "C:\\Users\\YOUR_USER\\.local\\bin\\custom-copy-command-claude-windows.exe"
          }
        ]
      }
    ]
  }
}
```

> In Git Bash use the POSIX path:
> `"/c/Users/YOUR_USER/.local/bin/custom-copy-command-claude-windows.exe"`

**Linux / macOS** (`~/.claude/settings.json`):
```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/home/YOUR_USER/.local/bin/custom-copy-command-claude"
          }
        ]
      }
    ]
  }
}
```

### 4. Restart Claude Code

## How it works

The binary registers as a `UserPromptSubmit` hook. On every prompt submission, it checks whether the text matches `/custom-copy ...`. If it matches, it reads Claude's transcript file, extracts the requested response(s), copies them to the clipboard, and returns `{"decision": "block"}` so the prompt is not forwarded to Claude. Non-matching prompts are ignored with no overhead.

**Clipboard implementation per platform:**
- **Windows** — Win32 API via `ctypes` (`CF_UNICODETEXT` / UTF-16-LE). No `clip.exe` or PowerShell. All Unicode preserved correctly.
- **macOS** — `pbcopy` (built-in).
- **Linux** — `xclip` or `xsel` (install one if not present).

## Releasing a new version

```bash
git tag v1.0.0
git push origin v1.0.0
```

GitHub Actions builds the binaries in parallel on Windows, Linux, and macOS runners using PyInstaller, then publishes all three to the GitHub Release automatically.

## License

MIT — see [LICENSE](LICENSE).
