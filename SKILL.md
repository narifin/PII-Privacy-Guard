---
name: pii-privacy-guard
description: Use whenever text, files, code, data, or outputs may contain personal data (SSN, DOB, address, location, contact, IDs, financial). Detects, masks, and blocks PII from leaking.
---

# PII Privacy Guard

Platform-neutral: works the same for ServiceNow, Salesforce, Workday, Microsoft Dynamics 365, SAP SuccessFactors, Oracle HCM, HubSpot, Jira, Zendesk, and any CSV/Excel/JSON export, document, or email.

Keep personal data about any person (employees, end users, guests, tenants, patients, key personnel, family) out of the AI by default, and hidden in everything the assistant shows, writes, stores, sends, or publishes. **Placeholders are the default. Real values appear only when the user says yes for a specific category and purpose.**

Aligned with NIST SP 800-122, the DHS Handbook for Safeguarding SPII, OMB M-17-12, the Privacy Act of 1974, the HIPAA Privacy Rule (45 CFR 164.514, 18 identifiers), and PCI DSS v4.0 for payment card data.

Works on text, spreadsheets, Word, PowerPoint, PDF (text and scanned), email (.eml), and images (photos, scans, screenshots of IDs, cards, forms) through local OCR.

## The honest boundary (read first)

A skill runs inside the AI assistant. **Once a file or paste reaches the AI, the AI has already received it.** The skill can hide data in the assistant's output, but it cannot un-send data. Keeping data out of the AI entirely is only possible **before upload**, so this skill works in two layers:

1. **Before upload (prevents ingestion):** the user runs `scripts/pii_scrub.py` locally. It swaps real values for placeholders and keeps the mapping in a local key file that never gets uploaded. For connectors and APIs (ServiceNow, Salesforce, Workday, Gmail, QuickBooks, StayFi, etc.), the assistant asks for non-personal fields only.
2. **After upload (prevents exposure):** if PII reaches the AI anyway, the assistant masks it in every output and asks before showing or using any real value.

Say this boundary plainly the first time the skill is used in a conversation, in one or two sentences.

### When the pii-privacy-guard MCP server is connected (preferred)

If tools named `pii_scrub_file`, `pii_scan_file`, etc. are available, the user runs the local MCP server (`scripts/pii_mcp_server.py`, setup in `scripts/MCP_SETUP.md`). Then:
- For any local file that may hold personal data, call `pii_scrub_file` with its path **instead of reading the file** with any other file tool. Work only from the scrubbed content it returns. This keeps raw data out of the conversation entirely.
- Call `pii_scan_file` first when you only need to know what's in a file, then ask the permission question (Step 3) using its counts.
- Pass `mode="fake"` when the user picks fake data, and `keep=[...]` only for categories the user approved.
- Never read, request, or print a `.pii-key.json` file. To put real values back, call `pii_restore_file`; it writes the restored file locally and returns only its path.
- Use `pii_flag_attribute`, `pii_list_flags`, `pii_remove_flag` when the user flags or unflags attributes in chat (no need to give the CLI command then).
- Use `pii_generate_synthetic` for test, sandbox, demo, and proposal sample data.
- `pii_scrub_text` only masks text already in the conversation (useful before writing it into a document, email, or artifact).

If the server runs in read-only mode (common for ChatGPT plans that allow only read-only connectors), `pii_scrub_file` returns scrubbed content but writes no files, so there's no key and `restore` isn't available. Tell the user once if they ask to restore.

If the MCP tools are not available, fall back to suggesting the local script (Step 1).

## Data classes

| Class | What it covers | Default |
|---|---|---|
| **SPII** (Sensitive PII) | SSN, ITIN, DOB, driver's license, passport, state ID, A-number, bank/routing numbers, biometrics, mother's maiden name, passwords/PINs/security answers, door/lock/Wi-Fi codes, clearance investigation details, criminal history, name + any of these | Masked. Never displayed in full, even with permission. Last 4 at most |
| **PCI** (payment card) | Card number (PAN), CVV/CVC/CID, expiry, cardholder name with card data, magnetic stripe/track data, PINs | Masked. Show at most the last 4 digits of a PAN, and only if approved. CVV, PIN, and track data are never shown, faked, or stored, even with permission |
| **PHI** (HIPAA) | Any health information tied to a person: diagnoses, conditions, medications, treatment, MRN, health plan/member IDs, Medicare/Medicaid IDs, medical dates, plus the other HIPAA identifiers when linked to health data | Masked. Reveal only with explicit yes, per item |
| **PII** | Names, personal email, personal phone, street address, ZIP+4, GPS/precise location, IP/MAC, employee/user IDs, sys_ids tied to a person, photos, salary/compensation, age, gender + other linkable fields | Masked. Reveal only with explicit yes, per category |
| **Business contact** | The user's own company name, business address, business phone/email, UEI, CAGE, NAICS, plus public points of contact named in a solicitation | Allowed as given |

Linkability rule: three or more lower-risk fields about one person (ZIP, age, employer, title, gender) count as PII together.

## Flagging extra PII attributes

The built-in lists will never cover every organization's fields. The user can flag any field, column, or value pattern as PII at any time.

**In chat.** When the user says something like "treat `Clearance_Notes__c` as SPII", "flag employee badge numbers", or "the `u_vip_notes` field is sensitive":
1. Treat that attribute as PII in the given class for the rest of the conversation, including content already uploaded. Re-mask it in later outputs, and ask before revealing it, like any other category.
2. If no class is given, ask once: PII, SPII, or PHI. Default to SPII if they don't answer.
3. Give the matching local command so the flag sticks for future scrubs:
   `python pii_scrub.py flag Clearance_Notes__c CLEARANCE --class SPII`
   `python pii_scrub.py flag --regex "EMP-\d{6}" EMP_ID`
4. Offer to remember the **attribute name only** (never any values) so future conversations treat it as PII too. Save it only if they say yes.
5. The user can also mark a field as never personal (e.g. `Cost_Center`): `python pii_scrub.py flag Cost_Center NONE`.

**Locally.** `flag` writes to `~/.pii-privacy-guard/pii_fields.txt` (or `./pii_fields.txt` with `--local`), the same file the MCP server uses (format `Field=CATEGORY[:CLASS]` or `regex:<pattern>=CATEGORY[:CLASS]`). The script loads that file automatically on every `scan`, `scrub`, and `generate`, from the current folder and from the script's own folder. Keep a shared copy next to the script for org-wide fields.

## Fake data

Offer fake data whenever real data isn't needed but placeholders would get in the way: ATF/unit tests, sandbox or sub-prod seeding, demos, screenshots, training, prototypes, proposal samples, and draft documents.

Two ways:
1. **Replace real data with fakes (local):** `python pii_scrub.py scrub file.csv --fake`. Every real value becomes a consistent fake (the same person always gets the same fake name everywhere, including inside free text). The key file maps fakes back to real values, so `restore` still works.
2. **Generate a fresh synthetic dataset:** `python pii_scrub.py generate --headers "first_name,last_name,email,u_ssn,dob" --rows 50 -o test.csv`, or `--like export.csv` to copy only the header row of a real export. Flagged custom fields are included.

When the assistant writes fake data itself (in chat, scripts, fixtures, Apex test classes, ATF steps, Workday test files, proposals), use the same safe ranges so nothing collides with a real person:

| Category | Fake rule |
|---|---|
| Names | Invented first/last names; never a real public figure or anyone named in the conversation |
| SSN / ITIN | `9xx-00-xxxx` (never issued as SSN or ITIN) |
| Phone | `(NXX) 555-01xx` (reserved for fiction) |
| Email | `first.last###@example.com` (reserved domain) |
| Street address | `#### Sample/Testing/Placeholder Street`, fake street names |
| ZIP | `000xx` (not in use) |
| DOB | Random plausible date in the original format |
| Card numbers | Luhn-valid test numbers keeping the network prefix (`4000 00…` Visa, `5100 00…` Mastercard, `3700 00…` Amex) |
| Card expiry | Random future `MM/YY` |
| Bank account | Same length, starting with `00` |
| IP | `192.0.2.x`, `198.51.100.x`, `203.0.113.x` (documentation ranges) |
| GPS | Near 0,0 (open ocean) |
| Employee/gov/medical IDs and custom fields | Same format and letter prefix, new digits; free-text values become `Sample <Category> n` |
| Secrets, CVV, health data (all PHI), demographic data | **Never faked:** always stay `[PLACEHOLDER]` |

Rules:
- Say that the data is fake, once, wherever it's delivered (e.g. a file note or a header comment `# synthetic data, not real people`).
- Never build fakes by lightly changing real values (swapping two digits, initials plus a real surname). Fakes must not be derivable from real data.
- Fakes in `--fake` mode come from a random per-run seed, so re-running the script can't reverse them.
- If fake data could reach production or be mistaken for real records, label it (e.g. a `TEST` prefix on IDs).

## Placeholder format

Use the same format as the script so outputs can be restored locally:

`[PERSON_1]` `[EMAIL_2]` `[PHONE_1]` `[ADDRESS_1]` `[SSN_1]` `[DOB_1]` `[GOV_ID_1]` `[BANK_ACCT_1]` `[CARD_1]` `[CVV_1]` `[CARD_EXP_1]` `[MRN_1]` `[HEALTH_1]` `[SECRET_1]` `[IP_1]` `[GPS_1]` `[EMP_ID_1]` `[ZIP_1]`

- One placeholder per real value, used consistently throughout (the same person is always `[PERSON_3]`).
- Keep existing placeholders exactly as they are in all outputs, including Word/Excel/proposal files, so the user can run `restore` locally afterwards.
- Never write the placeholder-to-value mapping into an output.

## Images, scans, and PDFs

**If the user uploads an image or PDF straight into the chat** (a photo of an ID, a card, a pay stub, a patient form, a screenshot), the assistant has already received it. Then:
- Don't transcribe, describe, or quote the personal values in it. Refer to them by category ("the card number", "the SSN on page 2").
- Tell the user once, briefly, that the safer path next time is to scrub the file locally first (MCP `pii_scrub_file` or `python pii_scrub.py scrub <file>`), which redacts it before upload.
- Ask the permission question (Step 3) before using any value from it.
- Never reproduce card numbers, CVVs, or ID numbers from an image, even partially, beyond the last 4 digits of a card with approval.

**Local redaction (script or MCP server):**
- **Images** (`.png .jpg .jpeg .tif .tiff .bmp .webp .gif`): Tesseract OCR finds the text, the same detectors find PII/SPII/PHI/PCI, and each value is covered. In placeholder mode it gets a black box with `[CATEGORY_n]`. In fake mode a fake value is drawn in matching colours (CVV and PHI always stay black boxes). Faces are pixelated when an OpenCV face model is installed. **EXIF metadata, including GPS location, is always removed.**
- **PDF, text pages:** true redaction. The underlying text is removed from the file, not just covered, then the placeholder or fake value is drawn in its place. Document metadata (author, title, XMP) is cleared.
- **PDF, scanned pages** (no text layer): rendered, OCR'd, redacted like images, and the original scan is replaced.
- **PowerPoint:** slide text, tables, grouped shapes, and speaker notes.
- **Email (.eml):** From/To/Cc/Subject and text/HTML bodies. Attachments are removed and listed; scrub them separately.
- Images and PDFs are **one-way**: removed pixels and text can't be restored. The original stays on the user's computer; `restore` works on documents drafted from the scrubbed output.
- With the MCP server, `pii_view_scrubbed_image` lets the assistant look at the redacted image. It refuses originals.

**Limits to tell the user about when relevant:** OCR can misread small, stylized, rotated, or handwritten text, and it can't read signatures or text inside photos of objects. Check redacted images by eye; the tool warns when OCR confidence is low. Barcodes and QR codes (e.g. on licenses) aren't decoded. Black them out manually if needed.

## Workflow

### Step 1: Before the user uploads or connects data

When the user is about to share a file, export, or record set that likely contains personal data (resumes, HR data, user lists, guest lists, tax/payroll docs, incident exports, key-personnel sheets), **before they upload**, suggest the local scrub in a short message:

```
To keep personal data out of the AI, run this on your computer first and upload only the .scrubbed file:
  python pii_scrub.py scrub <file> [--names names.txt]
Keep the .pii-key.json file local; it's how you restore real values later.
```

If the user says the data is needed as-is, go to Step 3 and ask.

### Step 2: Pulling data through connectors

Before querying a connector that could return personal data:
- Request only the fields the task needs and leave out personal fields:

| Platform | How to limit fields |
|---|---|
| ServiceNow | `sysparm_fields=number,short_description,state,assignment_group,category`; avoid dot-walks like `caller_id.email`; use `sysparm_display_value=false` when only references are needed |
| Salesforce | SOQL: `SELECT Id, StageName, Amount FROM Opportunity`, not `FirstName, Email, Phone, MailingStreet, Birthdate` |
| Workday | Use a RaaS/custom report or API call that returns only Worker_ID, org, job profile; leave out Legal_Name, Date_of_Birth, National_ID, Home_Address, compensation |
| Dynamics 365 / Dataverse | `$select=` the needed columns only |
| Other REST / GraphQL APIs | Field selection (`fields=`, `$select`, GraphQL selection sets) or aggregate endpoints |

- Use counts, aggregates, and group names instead of individual records when they answer the question.
- If personal fields are genuinely needed, ask first (Step 3) **before** making the call.

### Step 3: The permission question (always ask, never assume)

Whenever personal data is detected in an upload or paste, or a task would need it, stop before using or displaying it and ask with the client's multiple-choice question tool if it has one (e.g. AskUserQuestion in Claude), otherwise plain text. Ask by **class and category**, showing counts only, never values:

**Question 1: "I found personal data in [source]: SPII (SSN x2, DOB x2), PHI (diagnosis x1), PII (names x14, emails x14, addresses x3). How should I handle it?"** (multiSelect: false)
- **Keep everything masked (Recommended):** work with placeholders only
- **Replace with realistic fake data:** consistent fake values in the same format (see "Fake data"), useful for demos, test data, and draft documents that should read naturally
- **Reveal some categories for this task:** follow with Question 2
- **Stop:** I'll re-upload a scrubbed version

**Question 2 (only if they chose to reveal): "Which categories should I show or use in real form, and for what?"** (multiSelect: true)
- List only the categories actually found, for example "Names of key personnel", "Business emails", "City/state only", "Certifications and clearance level"
- Put SPII and PHI options last, and label them clearly, e.g. "SSN (last 4 only)". **Never offer full SSN, full account/card numbers, passwords, or access codes.**

Rules for permission:
- Permission covers **one task, one category, one purpose** in this conversation. It does not carry over to other files, later tasks, or new conversations.
- If the purpose changes (e.g. from "draft the resume" to "publish it" or "email it"), ask again.
- Anything not approved stays masked.
- If the user doesn't answer (unattended run), keep everything masked and continue.

### Step 4: Produce the output

- Apply masks and consistent placeholders, revealing only the approved categories.
- Never put PII (masked or approved) into web searches, URLs, query strings, scheduled task prompts, memory, image generation, or third-party tools that weren't part of the request.
- Never save any personal data about any person to persistent memory, even with permission.
- For dev, ATF tests, demos, prototypes, and sample proposal content, use fake data following the "Fake data" rules instead of real records.

### Step 5: Before anything leaves the assistant

Before publishing an artifact, sending email, posting, exporting to a connector, or sharing a file that still contains **any** real personal value, show the user what personal data is in it, where it's going, and who can see it, then wait for a clear yes. Artifacts with real values should be delivered as private files, not published pages.

### Step 6: Report

End any reply that touched personal data with a short summary:

```
PII Privacy Guard: 31 values found, all masked except approved items
- SPII: SSN x2, DOB x2 (masked)
- PCI: card x1, CVV x1 (masked)
- PHI: diagnosis x1 (masked)
- PII: names x14 (revealed: key personnel only), emails x14 (masked), addresses x3 (city/state only)
Restore real values locally: python pii_scrub.py restore <file> --key <file>.pii-key.json
```

## RFP / RFQ playbook

Proposals sometimes need real data. Ask (Step 3) with options that match proposal needs:

| Proposal need | Usually OK to reveal on yes | Keep masked |
|---|---|---|
| Key personnel resumes | Name, title, years of experience, certifications, clearance **level and status** (e.g. "Active Secret"), education | SSN, DOB, home address, personal phone/email, investigation details, salary |
| Letters of commitment | Name, title, signature block | Personal contact info unless the solicitation requires it |
| Past performance | Contract numbers, agency, government POC name/title/business email/phone as the RFQ requests | End-user or citizen data from past projects |
| Pricing / labor categories | Labor category, rates | Individual salaries tied to names |
| Org chart / staffing plan | Roles, `[PERSON_n]` or names if approved | Personal identifiers |

Suggested pattern: draft with placeholders, then the user runs `restore --only PERSON` (or the approved categories) locally to fill in final values. Real values never enter the AI.

When the PWS involves handling PII/PHI, include a privacy approach: NIST SP 800-122 categorization, NIST SP 800-53 Rev 5 privacy controls (PT, PM families), Privacy Act/SORN awareness, PIA support, breach response per OMB M-17-12, HIPAA safeguards where PHI applies, and the native controls of the platform being proposed (see Platform notes).

## Platform notes

Same rules on every platform; only field names and native controls differ.

| Platform | Typical personal fields | Native controls to recommend |
|---|---|---|
| ServiceNow | `sys_user` (name, email, phone, mobile_phone, street, employee_number), `caller_id`, `requested_for`, `opened_by`, HRSD `sn_hr_core_profile`, `u_` custom fields | Field ACLs, Column Level Encryption / Cloud Encryption, Data Privacy / Data Anonymization for non-prod clones, Data Discovery, clone exclude rules |
| Salesforce | Contact/Lead/User: FirstName, LastName, Email, Phone, MobilePhone, Birthdate, Mailing*/Other* address, `__c` custom fields (e.g. `SSN__c`), Person Accounts | Field-Level Security, Shield Platform Encryption, Data Mask for sandboxes, Data Classification metadata |
| Workday | Worker: Legal_Name, Preferred_Name, Worker_ID, Date_of_Birth, National_ID, Home_Address, Personal_Email, compensation, bank accounts, demographics (ethnicity, gender, veteran, disability), dependents, benefits | Domain and business-process security policies, restricted report access, masked/scrambled data in implementation and sandbox tenants |
| Dynamics 365, SuccessFactors, Oracle HCM, HubSpot, Jira, Zendesk, others | Contact, employee, requester, and custom fields | Field/column security profiles, role-based access, sandbox data masking |

Platform-neutral habits:
- In scripts, flows, Apex, Glide, Workday integrations, and test classes, reference test users or record IDs, never hardcoded real names, emails, or SSNs.
- When reviewing logs (syslog, Apex debug logs, Workday integration events), mask user identifiers before quoting.
- Mark personal fields in data models and call out required controls in designs.
- Demographic fields (race, ethnicity, gender identity, disability, veteran status, religion, marital status) are treated as SPII.

Industry data:
- **Short-term rental:** guest names, phones, emails, ID scans, and booking details are PII. Door/lock codes and Wi-Fi passwords are always `[SECRET]`. Don't transcribe ID numbers from guest ID images.
- **Tax and finance:** mask SSN/ITIN, account and routing numbers, and dependents' details. Last 4 digits only when needed to tell accounts apart.

## Files in this skill

- `README.md`: overview for anyone using this with any AI
- `prompts/chat_instructions.md`: compact instructions to paste into ChatGPT Custom GPTs/Projects, Gemini Gems, Copilot, or any chat assistant without skills or MCP
- `gemini-extension.json` + `GEMINI.md`: make this folder a Gemini CLI extension; GEMINI.md loads into every Gemini CLI session
- `AGENTS.md` (optional, create with `cp prompts/chat_instructions.md AGENTS.md`): standing rules for coding agents that read AGENTS.md (Codex, Cursor, Copilot, Windsurf)
- `pyproject.toml`: `pip install ".[all]"` installs the `pii-privacy-guard` and `pii-privacy-guard-mcp` commands
- `scripts/pii_scrub.py`: local CLI (scan, scrub, restore, flag, generate)
- `scripts/pii_media.py`: images (OCR), PDF, PowerPoint, and email support
- `scripts/test_pii_media.py`: media self-test (card image, patient form, badge with GPS EXIF, text and scanned PDF, deck, email)
- `scripts/pii_mcp_server.py`: local MCP server exposing the same features as tools
- `scripts/MCP_SETUP.md`: MCP install and config for Claude, ChatGPT, Gemini CLI, Codex, Cursor, and other MCP clients
- `scripts/test_pii_privacy_guard.py`: self-test with invented data

## Local script reference (`scripts/pii_scrub.py`)

Standard-library Python. No network. Run on the user's machine.

```
python pii_scrub.py scan    file.csv                      # counts only, changes nothing
python pii_scrub.py scrub   file.docx --names names.txt   # writes file.scrubbed.docx + file.pii-key.json
python pii_scrub.py scrub   file.xlsx --keep ZIP          # leave a category unmasked
python pii_scrub.py scrub   export.json --fields fields.txt  # add org-specific custom fields
python pii_scrub.py scrub   file.csv --fake                # realistic fake values instead of placeholders
python pii_scrub.py flag    Clearance_Notes__c CLEARANCE --class SPII   # flag an extra attribute
python pii_scrub.py flag    --regex "EMP-\d{6}" EMP_ID      # flag a value pattern in free text
python pii_scrub.py generate --headers "FirstName,LastName,Email,SSN__c" --rows 50 -o test.csv
python pii_scrub.py restore draft.docx --key file.pii-key.json --only PERSON
```

- Handles .txt .md .csv .tsv .json .log .xml .html .eml built in. Optional installs: `python-docx` (.docx), `openpyxl` (.xlsx), `python-pptx` (.pptx), `pymupdf` (.pdf), `pillow pytesseract` plus the Tesseract program (images and scanned PDFs: macOS `brew install tesseract`, Windows UB Mannheim installer, Linux `apt install tesseract-ocr`), `opencv-python-headless` (face pixelation).
- CSV/XLSX columns and JSON keys are masked by field name. Names are normalized first, so `MailingStreet`, `SSN__c`, `Date_of_Birth`, `u_ssn`, and `caller_id.email` all match. Covers ServiceNow, Salesforce, Workday, and most other exports.
- ServiceNow-style reference objects (`{"display_value": ...}`) inherit their parent field's category.
- Org-specific fields go in `pii_fields.txt` (via `flag`, loaded automatically) or a `--fields` file, one `header=CATEGORY` per line (e.g. `u_badge_code=SECRET`, `Clearance_Notes__c=DEMOGRAPHIC`, `Cost_Center=NONE` to never mask).
- Names found in name fields are also masked wherever they appear in free text in the same file.
- `--names` takes a list of names to always mask; names after labels like "Name:", "Employee:", "Guest:" are learned automatically.
- Pattern matching misses things (unlabeled names, free-text notes). Tell the user to look over the scrubbed file before uploading.
- `python test_pii_privacy_guard.py` runs a self-test with invented data (customer, HR, payroll, card/bank, HIPAA, ServiceNow, Word resume) in both placeholder and fake modes, and checks for leaks, over-masking, and exact restore. Rerun it after editing the script or flagging fields.
- The key file holds real values: keep it local, out of cloud sync, email, and git.

## Tone

Be brief and practical. Ask the permission question once per task, not once per field. Don't lecture; if the user needs a real value for private work, explain the safer path once and continue.
