# PII-Privacy-Guard

**Keep personal data out of AI assistants, without giving up the AI.**

PII-Privacy-Guard finds personal and regulated data (**PII, SPII, PHI/HIPAA, and PCI card data**) in your files, replaces it **on your own computer** with placeholders like `[SSN_1]` or realistic fake data, and lets the AI work only on the cleaned copy. When the AI's draft is done, you put the real values back, locally.

It ships as:
- an **Agent Skill** (`SKILL.md`, open standard),
- a **local MCP server** (9 tools),
- a **command-line tool**, and
- **paste-in instructions** for chat apps.

So it works with **Claude, ChatGPT, Gemini, OpenAI Codex, GitHub Copilot, Cursor, Windsurf**, and any assistant that supports MCP or custom instructions.

![License: MIT](https://img.shields.io/badge/license-MIT-blue) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) ![MCP](https://img.shields.io/badge/MCP-1.x%20%7C%202.x-purple)

---

## Contents

1. [What it is](#what-it-is)
2. [Who can use it](#who-can-use-it)
3. [How it works](#how-it-works)
4. [What it detects](#what-it-detects)
5. [Inputs: supported files](#inputs-supported-files)
6. [Outputs: what you get back](#outputs-what-you-get-back)
7. [Before and after examples](#before-and-after-examples)
8. [Install](#install)
9. [Use it from the command line](#use-it-from-the-command-line)
10. [Use it with your AI assistant](#use-it-with-your-ai-assistant)
11. [MCP tools reference (inputs and outputs)](#mcp-tools-reference-inputs-and-outputs)
12. [Common workflows](#common-workflows)
13. [Custom PII fields](#custom-pii-fields)
14. [Fake data rules](#fake-data-rules)
15. [Security model](#security-model)
16. [Limitations](#limitations)
17. [Testing](#testing)
18. [Project structure](#project-structure)
19. [FAQ](#faq)
20. [License](#license)

---

## What it is

Once you paste or upload a file into an AI chat, the provider already has it. No prompt or setting can take it back. PII-Privacy-Guard solves this by working **before** upload:

1. **Detect** personal data in the file: names, SSNs, dates of birth, card numbers, diagnoses, bank accounts, addresses, and more.
2. **Replace** each value with a consistent placeholder (`[PERSON_1]`) or a realistic fake value (`Avery Whitfield`), on your machine.
3. **Work** with the AI on the scrubbed copy. The AI never sees the originals.
4. **Restore** the real values into the AI's finished document, on your machine, using a key file that never leaves your computer.

It also guides the AI's behavior. Through the skill and the instructions files, the assistant masks anything that slips through, asks before revealing any category, and uses safe fake data for tests and demos.

## Who can use it

Anyone who wants AI help with documents or data that contain information about people:

| Who | Typical use |
|---|---|
| **Government contractors and proposal teams** | RFP/RFQ responses with key-personnel resumes, past performance, staffing plans. SPII stays masked; names restore at the end. |
| **ServiceNow, Salesforce, Workday, Dynamics consultants** | Analyze exports (incidents, users, contacts, workers) and build ATF, Apex, or test data without exposing real records. Platform field names are understood automatically. |
| **HR and payroll** | Workforce analysis, job descriptions, policy drafting from employee data with SSNs, salaries, bank details, and demographics masked. |
| **Healthcare and benefits** | Summaries and workflows from patient or member data with PHI (diagnoses, medications, MRNs) protected per HIPAA. |
| **Finance and e-commerce** | Support tickets, refunds, and statements containing card numbers (PCI): card numbers masked, CVVs never shown or faked. |
| **Developers and QA** | Realistic synthetic datasets for tests, sandboxes, and demos. |
| **Property managers, small businesses** | Guest lists, tenant applications, invoices, and IDs, with door codes and Wi-Fi passwords always hidden. |
| **Anyone** | A photo of an ID, a scanned form, or a spreadsheet you want an AI to help with, safely. |

No coding is required for the command-line and chat-instruction routes. Python 3.10+ is the only prerequisite.

## How it works

```
 Your computer                                         AI provider
 ───────────────────────────────────────────────────   ─────────────────
 employees.xlsx ──► pii-privacy-guard scrub
                     │
                     ├─► employees.scrubbed.xlsx  ──────►  AI reads ONLY this
                     │     [PERSON_1] [SSN_1] ...           and drafts with
                     │                                     placeholders
                     └─► employees.pii-key.json             │
                           (real values, stays local)      │
                                                           ▼
 draft.docx ◄─────────────────────────────────────────  AI's draft
     │
     └─► pii-privacy-guard restore --key employees.pii-key.json
           └─► draft.restored.docx   (real names back, locally)
```

With the **MCP server**, the AI does steps 1 and 3 itself: it calls `pii_scrub_file` with a file path, the server scrubs the file locally, and only the scrubbed content goes back to the AI.

## What it detects

| Class | Categories (placeholder tokens) | Default handling |
|---|---|---|
| **SPII** (sensitive PII) | SSN, ITIN, DOB, driver's license / passport / A-number (`GOV_ID`), bank and routing numbers (`BANK_ACCT`), passwords, PINs, door/lock/Wi-Fi codes (`SECRET`), race, ethnicity, gender, veteran/disability status (`DEMOGRAPHIC`) | Always masked; never shown in full |
| **PCI** (payment card) | Card number (`CARD`, Luhn-checked), `CVV`, expiry (`CARD_EXP`), cardholder name | Masked; last 4 digits at most with approval; CVV never shown or faked |
| **PHI** (HIPAA) | Diagnoses, conditions, medications, allergies, ICD codes (`HEALTH`), `MRN`, insurance/member/Medicare IDs (`MEDICARE_ID`) | Masked; never faked |
| **PII** | Names (`PERSON`), `EMAIL`, `PHONE`, `ADDRESS`, `ZIP`, `IP`, `GPS`, employee/worker IDs (`EMP_ID`), salary (`COMP`) | Masked; revealed only per category with approval |
| **Custom** | Any field or pattern you flag | As you classify it |

**How detection works:**
- **Patterns:** SSN, card (Luhn), phone, email, IP, GPS, and street-address formats.
- **Labels:** values after `Name:`, `DOB:`, `MRN:`, `Diagnosis:`, `CVV:`, `Account number:`, and so on.
- **Context phrases:** "my name is …", "signed by …", "ask …", "Dr. …".
- **Column and field names:** in CSV, Excel, and JSON.
- **Consistency:** a name found anywhere in a file is masked everywhere in it.

Field names are normalized across platforms, so all of these are recognized: ServiceNow `u_ssn`, `caller_id.email`; Salesforce `MailingStreet`, `SSN__c`, `Owner.Name`; Workday `Date_of_Birth`, `National_ID`, `Legal_Name`; and Dynamics, SuccessFactors, Oracle HCM, HubSpot, Jira, and Zendesk exports. Company fields like `Account.Name`, `Bank_Name`, or `Department` are left alone.

## Inputs: supported files

| Input | Extensions | Extra requirement |
|---|---|---|
| Plain text and data | `.txt .md .csv .tsv .json .log .xml .html .yaml` | none |
| Email | `.eml` | none |
| Word | `.docx` (paragraphs, tables, headers, footers) | `pip install python-docx` |
| Excel | `.xlsx` (all sheets; formulas preserved) | `pip install openpyxl` |
| PowerPoint | `.pptx` (slides, tables, groups, speaker notes) | `pip install python-pptx` |
| PDF | `.pdf` text pages (true redaction) and scanned pages (OCR) | `pip install pymupdf` (+ Tesseract for scans) |
| Images | `.png .jpg .jpeg .tif .tiff .bmp .webp .gif` | `pip install pillow pytesseract` + the **Tesseract** program |
| Faces in images (optional) | any image | `pip install opencv-python-headless` |

Other inputs:
- **Text** passed directly to the `pii_scrub_text` tool.
- **Column headers only**, for synthetic data generation (`generate --headers` or `--like file.csv`, which reads only the header row).
- **Optional extras:** a list of names to always mask (`--names names.txt`), custom field rules (`--fields` or `flag`), and categories to keep unmasked (`--keep ZIP,EMAIL`).

## Outputs: what you get back

| Output | Produced by | Contains | Share with the AI? |
|---|---|---|---|
| `<name>.scrubbed.<ext>` | `scrub` / `pii_scrub_file` | Same format as the input, with personal data replaced (placeholders or fakes). Images: values boxed over, EXIF/GPS removed. PDFs: text removed from the file, metadata cleared. | **Yes**, this is what you upload |
| `<name>.pii-key.json` | `scrub` / `pii_scrub_file` | Map of placeholder (or fake value) to real value, category, and class. Saved owner-read/write only. | **Never** |
| `<name>.restored.<ext>` | `restore` / `pii_restore_file` | The AI's draft with real values put back (all, or only the categories you choose) | Your final document |
| `synthetic.csv` (or your path) | `generate` / `pii_generate_synthetic` | Fully fake rows matching your column names | Yes, all fake |
| Summary report | every command and tool | Counts by class and category, never values: `SPII: SSN x2 · PCI: CARD x1 · PII: PERSON x4` | Yes |
| Scrubbed content (MCP) | `pii_scrub_file` | The scrubbed text (OCR text for images, extracted text for PDFs) plus file paths and counts | Returned to the AI |
| Redacted image (MCP) | `pii_view_scrubbed_image` | The `.scrubbed` image, so the AI can see the layout. Originals are refused. | Returned to the AI |

Placeholders are consistent: the same real value always becomes the same token in a file (`[PERSON_1]` everywhere), so the AI can still reason about who is who.

## Before and after examples

**Text / email**
```
Before:  Hi team, my name is Gabriel Okonjo. Card 4532 0151 1283 0366, CVV 731.
         Routing number: 026009593  Account number: 3301874456
After:   Hi team, my name is [PERSON_1]. Card [CARD_1], CVV [CVV_1].
         Routing number: [BANK_ACCT_1]  Account number: [BANK_ACCT_2]
Fake:    Hi team, my name is Omar Merriweather. Card 4000 0019 6663 4875, CVV [CVV_1].
         Routing number: 009892300  Account number: 0032703489
```

**Spreadsheet (Workday export)**
```
Before:  W-204471, Tobias Rennick, 04/22/1988, 345-67-8901, trennick88@gmail.com, Hispanic or Latino, ServiceNow Developer
After:   [EMP_ID_1], [PERSON_1], [DOB_1], [SSN_1], [EMAIL_1], [DEMOGRAPHIC_1], ServiceNow Developer
Fake:    W-371573, Ruby Fairbanks, 01/24/1958, 961-00-2989, maya.thornbury66@example.com, [DEMOGRAPHIC_1], ServiceNow Developer
```

**Image or scanned form:** each detected value is covered by a black box labeled `[SSN_1]`, or by a fake value drawn in matching colors. Headers, labels, and non-personal text stay readable. Health data and CVVs always get black boxes.

**Restore (names only) into the AI's proposal draft**
```
AI draft:   Key personnel: [PERSON_1], DOB [DOB_1]. Reach at [EMAIL_1].
Restored:   Key personnel: Tobias Rennick, DOB [DOB_1]. Reach at [EMAIL_1].
```

## Install

```bash
git clone https://github.com/narifin/pii-privacy-guard.git
cd pii-privacy-guard
pip install ".[all]"        # adds the pii-privacy-guard and pii-privacy-guard-mcp commands
```

For images and scanned PDFs, install the Tesseract OCR program:
- macOS: `brew install tesseract`
- Windows: the UB Mannheim Tesseract installer (add it to PATH)
- Linux: `sudo apt install tesseract-ocr`

**Lighter installs:**
- `pip install .` installs the text, CSV, JSON, and email support plus the MCP server.
- Add only the extras you need: `.[office]`, `.[pdf]`, `.[images]`, `.[faces]`.
- No install at all: run the scripts directly, e.g. `python scripts/pii_scrub.py …`.

## Use it from the command line

| Command | Input | Output |
|---|---|---|
| `pii-privacy-guard scan <file>` | any supported file | Counts by class and category. Changes nothing. |
| `pii-privacy-guard scrub <file>` | any supported file | `<file>.scrubbed.<ext>` + `<file>.pii-key.json` (placeholders) |
| `pii-privacy-guard scrub <file> --fake` | any supported file | Same, with realistic fake values |
| `… scrub <file> --names names.txt` | + a list of names, one per line | Those names are always masked |
| `… scrub <file> --keep ZIP,EMAIL` | + categories to leave alone | Those categories stay unmasked |
| `pii-privacy-guard restore <draft> --key <file>.pii-key.json [--only PERSON]` | a text/CSV/JSON/Word/Excel/PowerPoint/email draft containing placeholders or fakes | `<draft>.restored.<ext>` with real values (all, or only listed categories/classes) |
| `pii-privacy-guard flag <Field> <CATEGORY> [--class SPII\|PHI\|PII]` | a field/column name | Saved to `~/.pii-privacy-guard/pii_fields.txt`; used by every later run |
| `pii-privacy-guard flag --regex "EMP-\d{6}" EMP_ID` | a value pattern | Same, for free text |
| `pii-privacy-guard generate --headers "first_name,last_name,email,ssn,dob" --rows 50 -o test.csv` | column names | A fully fake CSV |
| `pii-privacy-guard generate --like export.csv --rows 100` | a real export (**header row only** is read) | A fake CSV with the same columns |

## Use it with your AI assistant

Full, copy-paste setup for every client is in **[scripts/MCP_SETUP.md](scripts/MCP_SETUP.md)**.

| Assistant | Skill / instructions | MCP server |
|---|---|---|
| **Claude** (desktop, Claude Code, claude.ai) | Upload this folder as a skill (`SKILL.md`) | Local, via `claude_desktop_config.json` or `claude mcp add` |
| **ChatGPT** | Desktop app reads `SKILL.md`; Custom GPTs and Projects: paste `prompts/chat_instructions.md` | Custom connector over HTTPS: run `pii-privacy-guard-mcp --transport http` behind a tunnel (`--read-only` for read-only plans) |
| **Gemini CLI** | `GEMINI.md`, loaded every session | Built in: `gemini extensions install https://github.com/narifin/pii-privacy-guard` |
| **Gemini app / Gems** | Paste `prompts/chat_instructions.md` | Not available; scrub files with the CLI first |
| **OpenAI Codex** | `SKILL.md` in a skills folder; `AGENTS.md` (see below) | Local, via `~/.codex/config.toml` |
| **GitHub Copilot, Cursor, Windsurf** | `AGENTS.md` | Local, via `.vscode/mcp.json`, `~/.cursor/mcp.json`, Windsurf `mcp_config.json` |
| **Anything else** | Paste `prompts/chat_instructions.md` | Any MCP client: `python3 scripts/pii_mcp_server.py` |

**AGENTS.md** (standing rules for coding agents) isn't included in the repo. Create it with `cp prompts/chat_instructions.md AGENTS.md`, here or in any repository where agents handle personal data.

**Allowed folders:** set `PII_PRIVACY_GUARD_ROOTS` to the folders the MCP server may read and write (`:`-separated on macOS/Linux, `;` on Windows). It defaults to your home folder.

## MCP tools reference (inputs and outputs)

| Tool | Inputs | Returns | Writes to disk |
|---|---|---|---|
| `pii_scan_file` | `path`, optional `names[]` | `{file, total_unique_values, by_class}`: counts only | nothing |
| `pii_scrub_file` | `path`, `mode` (`placeholder` \| `fake`), optional `keep[]`, `names[]`, `return_content`, `max_chars` | `{scrubbed_file, key_file_local_only, mode, by_class, content, media?}` | `.scrubbed.<ext>` + `.pii-key.json` (none in read-only mode) |
| `pii_scrub_text` | `text`, `mode` | `{text, by_class}` | nothing |
| `pii_restore_file` | `path`, `key_path`, optional `only[]` | `{restored_file_local_only, values_restored}`: **no values** | `.restored.<ext>` |
| `pii_flag_attribute` | `category`, `field` **or** `regex`, optional `data_class` | `{status, entry, file}` | `~/.pii-privacy-guard/pii_fields.txt` |
| `pii_list_flags` | none | `{file, entries[]}` | nothing |
| `pii_remove_flag` | `entry` | `{status, entry}` | updates flags file |
| `pii_generate_synthetic` | `rows`, `headers[]` or `like_path`, optional `out_path` | `{file, rows, content}` (all fake) | the CSV |
| `pii_view_scrubbed_image` | `path` to a `.scrubbed` image, optional `max_side` | the redacted image | nothing; refuses originals |

Server options:

```
pii-privacy-guard-mcp [--transport stdio|http|sse] [--host 127.0.0.1] [--port 8765]
                      [--public-host <tunnel-hostname>] [--secret <path-secret>] [--read-only]
```

## Common workflows

**RFP/RFQ proposal with key personnel**
1. `scrub key_personnel.xlsx`, then upload the scrubbed file, or let the AI call `pii_scrub_file`.
2. Ask the AI to draft the staffing section. It writes `[PERSON_1]`, `[PERSON_2]` …
3. `restore volume2_draft.docx --key key_personnel.pii-key.json --only PERSON`. Names come back; SSNs, DOBs, and home addresses stay out.

**Analyze an HR, CRM, or ITSM export**
- `scrub workday_export.csv` (or a Salesforce, ServiceNow, or HubSpot export) and ask for trends, counts, or cleanup rules. Business columns (department, job profile, state, priority) are untouched.

**Build test data for ATF, Apex, a sandbox, or a demo**
- `generate --like prod_users.csv --rows 200 -o sandbox_users.csv`. Only the column names are read from the real file.

**A scanned form, an ID, or a card photo**
- `scrub intake_form.pdf` or `scrub card.jpg --fake`. The AI gets OCR text with values replaced and can view the redacted image through MCP.

**Email or support ticket**
- `scrub refund.eml`: headers and body are scrubbed, and attachments are removed and listed so you can scrub them separately.

## Custom PII fields

Every organization has its own sensitive fields. Flag them once and they're caught everywhere:

```bash
pii-privacy-guard flag Clearance_Notes__c CLEARANCE --class SPII
pii-privacy-guard flag u_badge_code SECRET
pii-privacy-guard flag --regex "EMP-\d{6}" EMP_ID
pii-privacy-guard flag Cost_Center NONE          # never mask this field
```

Rules live in `~/.pii-privacy-guard/pii_fields.txt`, shared by the CLI and the MCP server. A `pii_fields.txt` next to the scripts or in the current folder is loaded too, which is handy for org-wide rules. In chat, just say "treat `Clearance_Notes__c` as SPII" and the AI calls `pii_flag_attribute`.

## Fake data rules

Fake values are consistent (same person, same fake, everywhere), keep the original format, and use ranges that can't belong to a real person:

| Category | Fake rule |
|---|---|
| Names | Invented first/last names; first-name and last-name columns stay consistent with full names |
| SSN / ITIN | `9xx-00-xxxx` (never issued) |
| Phone | `(NXX) 555-01xx` (reserved for fiction) |
| Email | `first.last###@example.com` (reserved domain) |
| Address | `#### Sample/Testing/Placeholder Street` |
| ZIP | `000xx` (not in use) |
| DOB | Plausible date in the original format |
| Card | Luhn-valid test numbers keeping the network prefix (`4000 00…` Visa, `5100 00…` MC, `3700 00…` Amex) |
| Card expiry | Future `MM/YY` |
| Bank account | Same length, starting with `00` |
| IP / GPS | Documentation ranges (`192.0.2.x`) / near 0,0 |
| IDs and custom fields | Same format and letter prefix, new digits |
| **Never faked** | Passwords and access codes, CVVs, all health data, demographics (always placeholders) |

Fakes come from a random per-run seed, so re-running the tool can't reverse them.

## Security model

- **Local first.** Scrubbing, OCR, and restoring all run on your machine. No network calls.
- **The key file is the only link back to real values.** It's saved owner-read/write only, never returned by any tool, and refused if an AI asks the server to read it. `.gitignore` blocks committing keys and outputs.
- **Folder allow-list.** The MCP server reads and writes only inside `PII_PRIVACY_GUARD_ROOTS`.
- **True redaction.** PDF text is removed from the file, not just covered. Image EXIF/GPS and PDF metadata are always stripped.
- **One-way media.** Redacted images and PDFs can't be reversed; keep your originals.
- **HTTP mode (for ChatGPT):**
  - binds to `127.0.0.1` and serves only at a random secret path (`/mcp/<secret>`);
  - rejects requests for any host but your tunnel's;
  - `--read-only` disables every write.
  - Treat the URL like a password and stop the tunnel when you're done.
- **Behavior rules.** The skill and instructions tell the AI to:
  - ask before revealing anything, by category and with counts only;
  - never put personal data in searches, URLs, memory, or third-party tools;
  - confirm before sending or publishing anything that still holds real values.

## Limitations

- **A skill or instructions can't un-send data** pasted directly into a chat. Only scrubbing before upload, with the CLI or MCP server, keeps data out.
- **Detection is rule-based, not perfect.**
  - Unlabeled names in free text are caught from context or from names seen elsewhere in the file.
  - Use `--names` for the rest.
  - **Always review a scrubbed file before uploading it.**
- **OCR** can miss small, rotated, stylized, or handwritten text. It can't read signatures, barcodes, or QR codes; black those out by hand. A warning appears when OCR confidence is low.
- **Fake mode in PDFs:** a fake value longer than the original can sit tight against the next word.
- **Not legal or compliance advice.** This tool supports, and doesn't replace, your organization's HIPAA, PCI DSS, Privacy Act, and data-handling controls.

## Testing

```bash
python scripts/test_pii_privacy_guard.py   # 7 datasets x 2 modes: customer (Salesforce), HR (Workday),
                                            # payroll (Excel), card/bank email, HIPAA JSON, ServiceNow JSON, Word resume
python scripts/test_pii_media.py           # 7 files x 2 modes: card photo, patient form, badge with GPS EXIF,
                                            # text PDF, scanned PDF, PowerPoint, email. Outputs are re-read by OCR.
```

Each test checks that no original value survives, that business data is kept, and that restore reproduces the original exactly. All test data is invented.

## Project structure

```
pii-privacy-guard/
├── SKILL.md                    # Agent Skill: Claude, ChatGPT desktop, Codex, other Agent Skills clients
├── GEMINI.md                   # Gemini CLI session context
├── gemini-extension.json       # Gemini CLI extension manifest
├── README.md
├── LICENSE                     # MIT
├── pyproject.toml              # pip install ".[all]"
├── prompts/
│   └── chat_instructions.md    # paste into ChatGPT, Gemini Gems, Copilot; copy to AGENTS.md for coding agents
└── scripts/
    ├── pii_scrub.py            # CLI + detection engine
    ├── pii_media.py            # images (OCR), PDF, PowerPoint, email
    ├── pii_mcp_server.py       # MCP server (stdio / HTTP / SSE)
    ├── MCP_SETUP.md            # setup for every AI client
    ├── test_pii_privacy_guard.py
    └── test_pii_media.py
```

## FAQ

**Does any of my data leave my computer?**
Not through this tool. It makes no network calls. Only what you upload, or what the MCP tools return (scrubbed content, counts, paths), reaches the AI.

**Can the AI read my key file?**
No. The server refuses to open `.pii-key.json`, restore never returns real values, and the instructions tell the AI never to ask for it.

**Placeholders or fake data?**
- Placeholders are safest and clearest. Use them for analysis and for drafting documents you'll restore.
- Fake data reads naturally. Use it for demos, screenshots, training material, and test data.

**Will it change my business data?**
No. Department, job title, priority, amounts, dates that aren't birth dates, company and bank names, and order numbers stay as they are. Use `flag <field> NONE` to protect any field the detector flags by mistake.

**Can I use it in production pipelines?**
Yes. Use the CLI in scripts or CI to scrub exports before they reach any LLM. Review the limitations first, and test against your own data shapes.

## License

MIT. See [LICENSE](LICENSE). Contributions welcome: open an issue or pull request with sample data shapes (invented data only, please).
