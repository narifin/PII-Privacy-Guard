# pii-privacy-guard MCP server: setup for every AI client

The server runs **on your own computer**. The AI sends it a file path; the server reads and scrubs the file locally and returns only the scrubbed version. Raw files and `.pii-key.json` files never reach the AI provider.

| Client | How it connects | Section |
|---|---|---|
| Claude desktop app, Claude Code | Local (stdio) | [Claude](#claude) |
| Gemini CLI | Local (stdio) via extension | [Gemini CLI](#gemini-cli) |
| OpenAI Codex CLI / IDE | Local (stdio) | [Codex](#openai-codex) |
| Cursor, VS Code (Copilot agent), Windsurf, others | Local (stdio) | [Other MCP clients](#cursor-vs-code-windsurf-and-other-mcp-clients) |
| ChatGPT (web/desktop connectors) | Remote HTTPS URL, via a tunnel to your computer | [ChatGPT](#chatgpt) |
| Gemini app / Gems, Copilot chat, any chat without MCP | No MCP: paste `prompts/chat_instructions.md` and use the CLI | [No MCP](#apps-without-mcp) |

## 1. Install (once)

```bash
pip install "mcp>=1.2"                        # works with MCP SDK 1.x and 2.x
pip install python-docx openpyxl python-pptx  # Word, Excel, PowerPoint
pip install pymupdf pillow pytesseract        # PDF + images
pip install opencv-python-headless            # optional: pixelate faces in images
```

Or from this folder: `pip install ".[all]"`, which also adds the `pii-privacy-guard` and `pii-privacy-guard-mcp` commands.

Images and scanned PDFs also need the **Tesseract OCR program**: macOS `brew install tesseract`; Windows: the UB Mannheim installer, then add it to PATH; Linux `sudo apt install tesseract-ocr`. Check with `tesseract --version`.

**Allowed folders:** `PII_PRIVACY_GUARD_ROOTS` limits which folders the server may read and write (`:`-separated on macOS/Linux, `;` on Windows). If unset, it defaults to your home folder. Use only the folders you work in.

In the examples below, replace `/path/to/pii-privacy-guard` with where you put this folder. On Windows use `python` instead of `python3` and `\\` in JSON paths.

## Claude

Claude desktop app: Settings > Developer > Edit Config (`claude_desktop_config.json`), then restart the app.
```json
{
  "mcpServers": {
    "pii-privacy-guard": {
      "command": "python3",
      "args": ["/path/to/pii-privacy-guard/scripts/pii_mcp_server.py"],
      "env": { "PII_PRIVACY_GUARD_ROOTS": "/Users/you/Documents/RFQ" }
    }
  }
}
```
Claude Code:
```bash
claude mcp add pii-privacy-guard -e PII_PRIVACY_GUARD_ROOTS="$HOME/Documents/RFQ" -- python3 /path/to/pii-privacy-guard/scripts/pii_mcp_server.py
```
The skill itself: upload the `pii-privacy-guard` folder (or `pii-privacy-guard.skill`) as a Claude skill.

## Gemini CLI

This folder is a Gemini CLI extension (`gemini-extension.json` at the root). Its `GEMINI.md` is loaded into every session, so Gemini follows the pii-privacy-guard rules even before calling a tool:
```bash
gemini extensions install https://github.com/<you>/pii-privacy-guard     # from your Git repo
# or, from a local copy while developing:
gemini extensions link /path/to/pii-privacy-guard
```
To limit folders, add an `env` block to the server in `gemini-extension.json`, or define the server in `~/.gemini/settings.json` (that definition takes precedence):
```json
{
  "mcpServers": {
    "pii-privacy-guard": {
      "command": "python3",
      "args": ["/path/to/pii-privacy-guard/scripts/pii_mcp_server.py"],
      "env": { "PII_PRIVACY_GUARD_ROOTS": "/Users/you/Documents/RFQ" }
    }
  }
}
```

## OpenAI Codex

MCP server, in `~/.codex/config.toml`:
```toml
[mcp_servers.pii-privacy-guard]
command = "python3"
args = ["/path/to/pii-privacy-guard/scripts/pii_mcp_server.py"]
env = { PII_PRIVACY_GUARD_ROOTS = "/Users/you/Documents/RFQ" }
```
The skill: Codex and the ChatGPT desktop app read the same open `SKILL.md` format. Put the `pii-privacy-guard` folder in a skills location Codex scans (for example `.agents/skills/` in a repository; see the Codex skills docs for user-level locations). Restart Codex.

## Cursor, VS Code, Windsurf, and other MCP clients

Optional standing rules for coding agents (Codex, Cursor, Copilot, Windsurf): from the pii-privacy-guard folder, run `cp prompts/chat_instructions.md AGENTS.md` (Windows: `copy prompts\chat_instructions.md AGENTS.md`), or put that file in the root of any repository where agents handle personal data.

Most clients use the same `mcpServers` JSON shape:

- **Cursor**: `~/.cursor/mcp.json` (global) or `.cursor/mcp.json` (project)
- **Windsurf**: `~/.codeium/windsurf/mcp_config.json`
- **Others**: see the client's MCP docs; the command is the same

```json
{
  "mcpServers": {
    "pii-privacy-guard": {
      "command": "python3",
      "args": ["/path/to/pii-privacy-guard/scripts/pii_mcp_server.py"],
      "env": { "PII_PRIVACY_GUARD_ROOTS": "/Users/you/Documents/RFQ" }
    }
  }
}
```
**VS Code** (Copilot agent mode), `.vscode/mcp.json`:
```json
{
  "servers": {
    "pii-privacy-guard": {
      "type": "stdio",
      "command": "python3",
      "args": ["/path/to/pii-privacy-guard/scripts/pii_mcp_server.py"],
      "env": { "PII_PRIVACY_GUARD_ROOTS": "/Users/you/Documents/RFQ" }
    }
  }
}
```

## ChatGPT

ChatGPT connects only to **remote MCP servers over HTTPS**. To keep the server and your files on your computer, run it in HTTP mode and expose it through an HTTPS tunnel:

```bash
# 1. Start a tunnel to local port 8765 (pick one) and note its hostname
ngrok http 8765                           # e.g. abc123.ngrok-free.app
cloudflared tunnel --url http://localhost:8765

# 2. Start the server with that hostname
PII_PRIVACY_GUARD_ROOTS="$HOME/Documents/RFQ" python3 scripts/pii_mcp_server.py \
    --transport http --port 8765 --public-host abc123.ngrok-free.app
```
The server prints a **Public URL** like `https://abc123.ngrok-free.app/mcp/<random-secret>`. In ChatGPT, add a custom MCP connector/app with that URL and **No authentication**. Where the plan offers it, Developer mode is under Settings > Apps/Connectors > Advanced.

Security model:
- The random secret in the path is the password. Anyone with the URL can call the tools on your allowed folders, so don't share it. It changes on every start unless you set `--secret` / `PII_PRIVACY_GUARD_SECRET`.
- The server binds to `127.0.0.1` and only accepts requests addressed to your tunnel hostname (DNS-rebinding protection).
- `PII_PRIVACY_GUARD_ROOTS` still limits file access. Stop the tunnel when you're done.
- Some ChatGPT plans only allow read-only connectors. Start the server with `--read-only`: `pii_scrub_file` then returns scrubbed content without writing files, and restore, flag, and generate are turned off.
- What ChatGPT receives is only what the tools return: scrubbed content, counts, and paths.

## Apps without MCP

The Gemini app and Gems, Microsoft Copilot chat, and ChatGPT without connectors can't call local tools. Use two pieces together:
1. Paste `prompts/chat_instructions.md` into the custom instructions (Custom GPT, ChatGPT Project, Gemini Gem, Copilot), so the assistant masks, asks first, and uses fake data the same way.
2. Scrub files yourself before uploading: `python3 scripts/pii_scrub.py scrub file.pdf` (or `--fake`), upload the `.scrubbed` file, and run `restore` locally on what the AI drafts.

## Tools

| Tool | What it does | Sends real values to the AI? |
|---|---|---|
| `pii_scan_file` | Counts PII / SPII / PHI / PCI by category | No |
| `pii_scrub_file` | Writes `.scrubbed` file + local key, returns scrubbed content (placeholder or fake mode) | No |
| `pii_scrub_text` | Masks text already in the chat (outputs only, no key) | Already there |
| `pii_restore_file` | Writes `.restored` file locally, returns its path | No |
| `pii_flag_attribute` / `pii_list_flags` / `pii_remove_flag` | Manage custom PII fields and patterns (`~/.pii-privacy-guard/pii_fields.txt`, shared with the CLI) | No |
| `pii_generate_synthetic` | Builds a fully fake CSV | No (all fake) |
| `pii_view_scrubbed_image` | Shows the AI a redacted `.scrubbed` image; refuses originals | No |

Supported files: text, CSV/TSV, JSON, Word, Excel, PowerPoint, PDF (text and scanned), email (.eml), and images (PNG, JPG, TIFF, BMP, WebP, GIF).

## Safeguards built in
- Reads and writes only inside `PII_PRIVACY_GUARD_ROOTS`.
- Refuses to read any `.pii-key.json` file; key files are written owner-read/write only.
- Strips EXIF/GPS from images and metadata from PDFs; redacted PDF text is removed from the file itself.
- `restore` never returns real values, only the output path and a count.
- HTTP mode: secret URL path, localhost bind, allowed-host check, optional read-only mode.
- Bad input returns an error without stopping the server.

## Test it
```bash
python scripts/test_pii_privacy_guard.py   # data files: 14 cases, placeholder + fake modes
python scripts/test_pii_media.py   # images, PDFs, pptx, eml: 14 cases, re-read by OCR
```
