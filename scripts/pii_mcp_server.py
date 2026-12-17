#!/usr/bin/env python3
"""
pii_mcp_server.py - Local MCP server for the pii-privacy-guard skill.

Runs ON YOUR COMPUTER over stdio. The AI client passes it a FILE PATH; the server reads
and scrubs the file locally and returns only the scrubbed version. The raw file
and the placeholder key never enter the conversation.

Tools
  pii_scan_file          counts of PII / SPII / PHI in a local file (no values)
  pii_scrub_file         write <file>.scrubbed.<ext> + local key, return scrubbed content
  pii_scrub_text         scrub text already in the conversation (masks outputs only)
  pii_restore_file       put real values back into a file, locally (returns path only)
  pii_flag_attribute     mark an extra field or value pattern as PII
  pii_list_flags         show flagged attributes
  pii_remove_flag        unflag an attribute
  pii_generate_synthetic build a fully fake dataset (CSV)
  pii_view_scrubbed_image show the AI a REDACTED image (never the original)

File types: text, csv, json, docx, xlsx, pptx, pdf (text + scanned), eml, and images
(png, jpg, tif, bmp, webp, gif) via OCR. Classes: PII, SPII, PHI (HIPAA), PCI.

Install:   pip install "mcp>=1.2"   (optional: python-docx openpyxl)
Configure: PII_PRIVACY_GUARD_ROOTS = folders the server may read/write, separated by
           ":" (macOS/Linux) or ";" (Windows). Default: your home folder.
"""
import csv
import io
import json
import os
import re
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pii_scrub as ps  # noqa: E402

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server, Image as _Image
except ImportError:  # MCP Python SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server, Image as _Image
from pii_media import IMAGE_EXT, MediaResult  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

ROOTS = [Path(p).expanduser().resolve() for p in
         os.environ.get("PII_PRIVACY_GUARD_ROOTS", str(Path.home())).split(os.pathsep) if p.strip()]
MAX_CHARS_DEFAULT = 20000
READONLY = os.environ.get("PII_PRIVACY_GUARD_READONLY", "").lower() in ("1", "true", "yes")

INSTRUCTIONS = """pii-privacy-guard keeps personal data (PII, SPII, PHI/HIPAA) out of the conversation.
- When the user wants you to work on a local file that may hold personal data, call
  pii_scrub_file with its path INSTEAD of reading the file directly. Work only from the
  scrubbed content it returns.
- Default mode is placeholders. Use mode="fake" when the user wants realistic fake data.
- Never ask for, print, or read the .pii-key.json file. Real values come back only through
  pii_restore_file, which writes a local file and returns its path.
- Before revealing any category, ask the user, per the pii-privacy-guard skill.
- pii_scrub_text only masks text that is already in the conversation; it cannot un-send it.
- Images and PDFs: pii_scrub_file OCRs/redacts them locally and returns the scrubbed text.
  To see the redacted picture, call pii_view_scrubbed_image on the .scrubbed file it wrote.
  Never open the original image or PDF with another tool."""

mcp = _Server("pii-privacy-guard", instructions=INSTRUCTIONS)

RO = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
SCRUB = RO if READONLY else WRITE   # read-only mode writes nothing to disk


def _no_write(what):
    if READONLY:
        raise ValueError(f"{what} is disabled: server is in read-only mode (PII_PRIVACY_GUARD_READONLY=1).")


# --------------------------------------------------------------------------- helpers
def _safe_path(path: str, must_exist=True) -> Path:
    p = Path(path).expanduser().resolve()
    if not any(p == r or r in p.parents for r in ROOTS):
        raise ValueError(f"Path is outside the allowed folders ({', '.join(map(str, ROOTS))}). "
                         "Set PII_PRIVACY_GUARD_ROOTS to allow it.")
    if must_exist and not p.is_file():
        raise ValueError(f"File not found: {p}")
    if p.name.endswith(".pii-key.json"):
        raise ValueError("Key files are never read through this server.")
    return p


def _reset_fields():
    ps.CUSTOM_FIELDS.clear()
    ps.CUSTOM_REGEX.clear()
    ps.load_all_fields()


def _summary(s: "ps.Scrubber"):
    summ = s.summary()
    total = sum(n for cats in summ.values() for n in cats.values())
    return {"total_unique_values": total, "by_class": summ}


def _as_text(result, path: Path) -> str:
    if isinstance(result, str):
        return result
    if isinstance(result, MediaResult):
        return result.text
    if path.suffix.lower() == ".docx":
        d = result
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for r in t.rows:
                parts.append(" | ".join(c.text for c in r.cells))
        return "\n".join(parts)
    if path.suffix.lower() == ".xlsx":
        out = []
        for ws in result.worksheets:
            out.append(f"## Sheet: {ws.title}")
            buf = io.StringIO()
            w = csv.writer(buf)
            for row in ws.iter_rows(values_only=True):
                w.writerow(["" if v is None else v for v in row])
            out.append(buf.getvalue())
        return "\n".join(out)
    return str(result)


def _scrub(p: Path, fake: bool, names, keep):
    try:
        return _scrub_inner(p, fake, names, keep)
    except SystemExit as e:  # pii_scrub exits on unsupported types / missing libs
        raise ValueError(str(e)) from None


def _scrub_inner(p: Path, fake: bool, names, keep):
    _reset_fields()
    s = ps.Scrubber(names=list(names or []), keep=keep or [])
    ps.process(p, s)                                     # pass 1: learn names
    s = ps.Scrubber(names=s.names, keep=keep or [], fake=fake)
    return s, ps.process(p, s)                           # pass 2: scrub


def _write_key(key_path: Path, data: dict):
    key_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        os.chmod(key_path, stat.S_IRUSR | stat.S_IWUSR)   # owner read/write only
    except OSError:
        pass


# --------------------------------------------------------------------------- tools
@mcp.tool(annotations=RO)
def pii_scan_file(path: str, names: list[str] | None = None) -> dict:
    """Count personal data in a local file without changing it or returning any values.

    Args:
        path: Absolute path to a .txt/.md/.csv/.tsv/.json/.log/.xml/.html/.docx/.xlsx file.
        names: Optional person names to always treat as PII.
    Returns counts by class (SPII, PHI, PII) and category.
    """
    p = _safe_path(path)
    s, _ = _scrub(p, False, names, [])
    return {"file": str(p), **_summary(s)}


@mcp.tool(annotations=SCRUB)
def pii_scrub_file(path: str, mode: str = "placeholder", keep: list[str] | None = None,
                   names: list[str] | None = None, return_content: bool = True,
                   max_chars: int = MAX_CHARS_DEFAULT) -> dict:
    """Scrub a local file and return ONLY the scrubbed version. Use this instead of reading
    a file that may contain personal data.

    Args:
        path: Absolute path to the source file (stays on the user's computer).
        mode: "placeholder" ([PERSON_1], [SSN_1] ...) or "fake" (realistic, consistent fake values).
        keep: Categories to leave unmasked, only if the user approved them (e.g. ["ZIP"]).
        names: Extra person names to always mask.
        return_content: Return the scrubbed text (False = summary and paths only).
        max_chars: Truncate returned content to this many characters.
    Writes <name>.scrubbed.<ext> and <name>.pii-key.json next to the source. The key file
    holds the real values and is never returned.
    """
    if mode not in ("placeholder", "fake"):
        raise ValueError('mode must be "placeholder" or "fake"')
    p = _safe_path(path)
    s, result = _scrub(p, mode == "fake", names, keep)
    out = p.with_name(f"{p.stem}.scrubbed{p.suffix}")
    key = p.with_name(f"{p.stem}.pii-key.json")
    if READONLY:
        out = key = None
    else:
        ps.save(result, p, out)
        _write_key(key, s.key_json())
    resp = {"scrubbed_file": str(out) if out else None,
            "key_file_local_only": str(key) if key else "(read-only mode: nothing written, restore unavailable)",
            "mode": mode,
            "kept_unmasked": keep or [], **_summary(s)}
    if isinstance(result, MediaResult):
        resp["media"] = result.info
        if p.suffix.lower() in IMAGE_EXT and out:
            resp["view_hint"] = "Call pii_view_scrubbed_image with scrubbed_file to see the redacted image."
    if mode == "fake":
        resp["note"] = "Values are fake. Secrets, health and demographic values remain [PLACEHOLDERS]."
    if return_content:
        text = _as_text(result, p)
        resp["truncated"] = len(text) > max_chars
        resp["content"] = text[:max_chars]
    return resp


@mcp.tool(annotations=RO)
def pii_scrub_text(text: str, mode: str = "placeholder") -> dict:
    """Mask personal data in text that is ALREADY in the conversation (for example before
    putting it in a document, email, or artifact). Does not keep a key; the placeholders
    in the result cannot be restored. To keep data out of the AI, use pii_scrub_file instead.

    Args:
        text: Text to scrub.
        mode: "placeholder" or "fake".
    """
    _reset_fields()
    s = ps.Scrubber()
    s.scrub_text(text)
    s = ps.Scrubber(names=s.names, fake=(mode == "fake"))
    return {"text": s.scrub_text(text), **_summary(s)}


@mcp.tool(annotations=WRITE)
def pii_restore_file(path: str, key_path: str, only: list[str] | None = None) -> dict:
    """Put real values back into a text/csv/json/docx/xlsx/pptx/eml file locally (for example a final proposal the AI drafted
    with placeholders). Writes <name>.restored.<ext> and returns only its path and counts,
    never the real values.

    Args:
        path: Absolute path to the file with placeholders or fake values.
        key_path: Absolute path to the matching .pii-key.json (read locally, never returned).
        only: Restore only these categories or classes (e.g. ["PERSON"] or ["PII"]).
    """
    _no_write("pii_restore_file")
    p = _safe_path(path)
    k = Path(key_path).expanduser().resolve()
    if not any(k == r or r in k.parents for r in ROOTS) or not k.is_file():
        raise ValueError("Key file not found in the allowed folders.")
    class A:
        pass
    a = A()
    a.file, a.key, a.only = str(p), str(k), ",".join(only) if only else None
    _stdout, sys.stdout = sys.stdout, io.StringIO()
    try:
        ps.cmd_restore(a)
        msg = sys.stdout.getvalue()
    except SystemExit as e:
        raise ValueError(str(e)) from None
    finally:
        sys.stdout = _stdout
    out = p.with_name(f"{p.stem}.restored{p.suffix}")
    n = re.search(r"Restored (\d+)", msg)
    pairs = range(int(n.group(1)) if n else 0)
    return {"restored_file_local_only": str(out), "values_restored": len(pairs),
            "note": "Real values are only in the local file. Review it before sending."}


@mcp.tool(annotations=WRITE)
def pii_flag_attribute(category: str, field: str | None = None, regex: str | None = None,
                       data_class: str | None = None) -> dict:
    """Mark an extra field/column or a value pattern as personal data. Saved to
    ~/.pii-privacy-guard/pii_fields.txt and used by every later scan, scrub, and generate.

    Args:
        category: Category name, e.g. CLEARANCE, EMP_ID, SSN, PERSON, or NONE (never mask).
        field: Field/column/JSON key name, e.g. "Clearance_Notes__c" or "u_badge_code".
        regex: Value pattern for free text, e.g. "EMP-\\\\d{6}" (give field OR regex).
        data_class: PII, SPII, or PHI (defaults to PII for new categories).
    """
    _no_write("pii_flag_attribute")
    if bool(field) == bool(regex):
        raise ValueError("Give exactly one of field or regex.")
    cat = re.sub(r"[^A-Z0-9_]", "_", category.strip().upper())
    if data_class:
        if data_class.upper() not in ("PII", "SPII", "PHI"):
            raise ValueError("data_class must be PII, SPII, or PHI")
        cat += f":{data_class.upper()}"
    if regex:
        re.compile(regex)
        line = f"regex:{regex}={cat}"
    else:
        line = f"{field.strip()}={cat}"
    f = ps.USER_FIELDS
    f.parent.mkdir(parents=True, exist_ok=True)
    lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else \
        ["# pii-privacy-guard custom attributes. Field=CATEGORY[:CLASS] or regex:<pattern>=CATEGORY[:CLASS]"]
    if line in lines:
        return {"status": "already flagged", "entry": line, "file": str(f)}
    lines.append(line)
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"status": "flagged", "entry": line, "file": str(f)}


@mcp.tool(annotations=RO)
def pii_list_flags() -> dict:
    """List attributes the user has flagged as PII (names and patterns only, no data)."""
    f = ps.USER_FIELDS
    entries = [l for l in (f.read_text(encoding="utf-8").splitlines() if f.exists() else [])
               if l.strip() and not l.startswith("#")]
    return {"file": str(f), "entries": entries}


@mcp.tool(annotations=WRITE)
def pii_remove_flag(entry: str) -> dict:
    """Remove a flagged attribute. Pass the entry exactly as pii_list_flags shows it."""
    _no_write("pii_remove_flag")
    f = ps.USER_FIELDS
    if not f.exists():
        return {"status": "nothing flagged"}
    lines = f.read_text(encoding="utf-8").splitlines()
    if entry not in lines:
        return {"status": "not found", "entry": entry}
    f.write_text("\n".join(l for l in lines if l != entry) + "\n", encoding="utf-8")
    return {"status": "removed", "entry": entry}


@mcp.tool(annotations=WRITE)
def pii_generate_synthetic(rows: int = 25, headers: list[str] | None = None,
                           like_path: str | None = None, out_path: str | None = None,
                           return_content: bool = True) -> dict:
    """Create a fully fake dataset for tests, sandboxes, demos, or proposal samples.

    Args:
        rows: Number of rows (max 5000).
        headers: Column names, e.g. ["FirstName", "LastName", "Email", "SSN__c"].
        like_path: Or a local CSV whose HEADER ROW to copy (no values are read).
        out_path: Where to write the CSV (default: synthetic.csv in the first allowed folder).
    """
    _no_write("pii_generate_synthetic")
    _reset_fields()
    rows = max(1, min(int(rows), 5000))
    if like_path:
        lp = _safe_path(like_path)
        with lp.open(encoding="utf-8-sig", newline="") as fh:
            headers = next(csv.reader(fh))
    if not headers:
        raise ValueError("Give headers or like_path.")
    out = _safe_path(out_path, must_exist=False) if out_path else ROOTS[0] / "synthetic.csv"

    class A:  # reuse the CLI generator
        pass
    a = A()
    a.fields, a.like, a.headers, a.rows, a.out = None, None, ",".join(headers), rows, str(out)
    _stdout, sys.stdout = sys.stdout, io.StringIO()   # keep stdio protocol clean
    try:
        ps.cmd_generate(a)
    finally:
        sys.stdout = _stdout
    resp = {"file": str(out), "rows": rows, "note": "All values are synthetic."}
    if return_content:
        resp["content"] = out.read_text(encoding="utf-8")[:MAX_CHARS_DEFAULT]
    return resp


@mcp.tool(annotations=RO)
def pii_view_scrubbed_image(path: str, max_side: int = 1600):
    """Show the AI a redacted image that pii_scrub_file wrote (*.scrubbed.png/jpg/...).
    Refuses any file that is not a .scrubbed output, so originals never reach the AI.

    Args:
        path: Absolute path to the .scrubbed image.
        max_side: Downscale so the longest side is at most this many pixels.
    """
    p = _safe_path(path)
    if ".scrubbed" not in p.stem or p.suffix.lower() not in IMAGE_EXT:
        raise ValueError("Only .scrubbed images written by pii_scrub_file can be viewed.")
    from PIL import Image as PILImage
    with PILImage.open(p) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, "PNG")
    return _Image(data=buf.getvalue(), format="png")


def main():
    import argparse
    import secrets as _sec
    ap = argparse.ArgumentParser(description="pii-privacy-guard MCP server (local).")
    ap.add_argument("--transport", choices=["stdio", "http", "sse"], default="stdio",
                    help="stdio for desktop/CLI clients (Claude, Gemini CLI, Codex, Cursor, VS Code); "
                         "http for clients that need a URL (ChatGPT) via a tunnel")
    ap.add_argument("--host", default="127.0.0.1", help="bind address (keep 127.0.0.1 and use a tunnel)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--public-host", action="append", default=[],
                    help="hostname of your HTTPS tunnel, e.g. abc123.ngrok-free.app (repeatable)")
    ap.add_argument("--secret", default=os.environ.get("PII_PRIVACY_GUARD_SECRET"),
                    help="secret URL path segment (default: random each start)")
    ap.add_argument("--no-secret", action="store_true", help="serve at /mcp with no secret path (not recommended)")
    ap.add_argument("--read-only", action="store_true", help="never write files (for read-only connector plans)")
    a = ap.parse_args()
    if a.read_only and not READONLY:     # annotations are fixed at import, so restart in read-only mode
        os.environ["PII_PRIVACY_GUARD_READONLY"] = "1"
        os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])
    if a.transport == "stdio":
        mcp.run()
        return
    secret = None if a.no_secret else (a.secret or _sec.token_urlsafe(24))
    path = f"/mcp/{secret}" if secret else "/mcp"
    hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"] + [h if ":" in h else h for h in a.public_host]
    hosts += [f"{h}:*" for h in a.public_host if ":" not in h]
    origins = ["http://127.0.0.1:*", "http://localhost:*"] + [f"https://{h}" for h in a.public_host]
    print(f"pii-privacy-guard MCP ({'read-only' if READONLY else 'read/write'}) allowed folders: "
          f"{', '.join(map(str, ROOTS))}", file=sys.stderr)
    print(f"Local URL : http://{a.host}:{a.port}{path}" + ("" if a.transport == "http" else "  (SSE)"), file=sys.stderr)
    for h in a.public_host:
        print(f"Public URL: https://{h}{path}   <- paste this into the AI client", file=sys.stderr)
    print("Treat the URL as a password: anyone with it can call these tools on your files.", file=sys.stderr)
    kw = {"host": a.host, "port": a.port}
    try:
        from mcp.server.transport_security import TransportSecuritySettings
        kw["transport_security"] = TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=hosts, allowed_origins=origins)
    except ImportError:
        pass
    if a.transport == "http":
        kw["streamable_http_path"] = path
        transport = "streamable-http"
    else:
        kw["sse_path"] = path
        transport = "sse"
    try:
        mcp.run(transport, **kw)                 # MCP SDK 2.x
    except TypeError:                            # MCP SDK 1.x: options live on settings
        for k, v in kw.items():
            if hasattr(mcp.settings, k):
                setattr(mcp.settings, k, v)
        mcp.run(transport=transport)


if __name__ == "__main__":
    main()
