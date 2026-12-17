#!/usr/bin/env python3
"""
pii_scrub.py - Local PII/SPII/PHI scrubber for the pii-privacy-guard skill.

Run this ON YOUR OWN COMPUTER before uploading a file to any AI assistant
(Claude, ChatGPT, Gemini, Copilot ...).
It replaces personal data with placeholders like [SSN_1], [PERSON_2], [EMAIL_3]
and writes a local key file that maps placeholders back to real values.
Upload ONLY the *.scrubbed.* file. NEVER upload the *.pii-key.json file.

After the AI produces a deliverable using placeholders, run `restore` locally
to put the real values back into the final document.

Usage:
  python pii_scrub.py scan     <file>                      # report only, no changes
  python pii_scrub.py scrub    <file> [--fake] [--names names.txt] [--fields fields.txt] [--keep EMAIL,PHONE]
  python pii_scrub.py restore  <file-from-claude> --key <file>.pii-key.json [--only PERSON,EMAIL]
  python pii_scrub.py flag     <field-name> <CATEGORY> [--class SPII|PHI|PII]
  python pii_scrub.py flag     --regex "<pattern>" <CATEGORY> [--class ...]
  python pii_scrub.py generate --headers "FirstName,LastName,Email,SSN__c" --rows 50 -o test.csv
  python pii_scrub.py generate --like real_export.csv --rows 100 -o test.csv   # copies header row only

--fake     : replace personal data with realistic FAKE values instead of [PLACEHOLDERS].
             Fakes are consistent (same person -> same fake), keep the original format,
             and use never-issued/reserved ranges (SSN 9xx-00-xxxx, phones 555-01xx,
             @example.com, test card numbers, 192.0.2.x IPs, ZIP 000xx).
             Secrets, health and demographic values always stay as placeholders.
flag       : add your own PII attributes. Saved to ~/.pii-privacy-guard/pii_fields.txt (or
             ./pii_fields.txt with --local). Loaded automatically on every run, along
             with pii_fields.txt in the current folder and the script's folder.
generate   : build a fully synthetic dataset for ATF tests, sandboxes, demos and
             proposal samples. No real data is read except header names.

Platform-neutral: ServiceNow, Salesforce, Workday, Dynamics 365, SuccessFactors,
Oracle HCM, HubSpot, Jira, Zendesk, or any CSV/XLSX/JSON export. Field names are
normalized (camelCase, __c, u_, dot-walked paths). Add custom fields with --fields.

Supported: .txt .md .csv .tsv .json .log .xml .html .eml (built-in)
           .docx (pip install python-docx)   .xlsx (pip install openpyxl)
           .pptx (pip install python-pptx)   .pdf  (pip install pymupdf; scanned pages need OCR)
           images .png .jpg .jpeg .tif .tiff .bmp .webp .gif
                 (pip install pillow pytesseract + the Tesseract OCR program;
                  optional opencv-python-headless to pixelate faces)
Classes: PII, SPII, PHI (HIPAA), PCI (card number, CVV, expiry).
No network access. Standard library only for text formats.
"""
import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Categories: PII (identifiers), SPII (sensitive PII, DHS definition), PHI (HIPAA)
# ---------------------------------------------------------------------------
CATEGORY_CLASS = {
    "SSN": "SPII", "ITIN": "SPII", "DOB": "SPII", "GOV_ID": "SPII",
    "BANK_ACCT": "SPII", "SECRET": "SPII",
    "CARD": "PCI", "CVV": "PCI", "CARD_EXP": "PCI",
    "MRN": "PHI", "HEALTH": "PHI", "MEDICARE_ID": "PHI",
    "PERSON": "PII", "EMAIL": "PII", "PHONE": "PII", "ADDRESS": "PII",
    "ZIP": "PII", "IP": "PII", "GPS": "PII", "EMP_ID": "PII",
}

SSN_RE = re.compile(r"\b(?!000|666|9\d\d)\d{3}[- ]?(?!00)\d{2}[- ]?(?!0000)\d{4}\b")
ITIN_RE = re.compile(r"\b9\d{2}[- ]?(?:5\d|6[0-5]|7\d|8[0-8]|9[0-2,4-9])[- ]?\d{4}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}(?!\d)")
CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
IP_RE = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
GPS_RE = re.compile(r"\b-?\d{1,2}\.\d{4,},\s*-?\d{1,3}\.\d{4,}\b")
ADDRESS_RE = re.compile(
    r"\b\d{1,6}\s+(?:[A-Z][a-zA-Z0-9.'-]*\s+){1,4}"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd|Court|Ct|"
    r"Way|Place|Pl|Terrace|Ter|Circle|Cir|Parkway|Pkwy|Highway|Hwy)\.?"
    r"(?:\s*(?:Apt|Unit|Suite|Ste|#)\s*[\w-]+)?\b"
)
DATE = r"(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|[A-Z][a-z]{2,8}\.? \d{1,2},? \d{4})"
DOB_RE = re.compile(r"(?i)\b(?:dob|d\.o\.b\.|date of birth|birth ?date|born(?: on)?)\s*[:#-]?\s*(" + DATE + ")")
LABELED = [  # (category, regex with one capture group for the value)
    ("GOV_ID", re.compile(r"(?i)\b(?:driver'?s? licen[cs]e|DL|passport|state id|a-?number|alien (?:reg(?:istration)?)? ?(?:no|number|#)?)\s*(?:no\.?|number|#)?\s*[:#-]?\s*([A-Z0-9-]{5,20})\b")),
    ("BANK_ACCT", re.compile(r"(?i)\b(?:account|acct|routing|aba)\s*(?:no\.?|number|#)?\s*[:#-]?\s*(\d{6,17})\b")),
    ("MRN", re.compile(r"(?i)\b(?:mrn|medical record(?: number| no\.?| #)?)\s*[:#-]?\s*([A-Z0-9-]{4,20})\b")),
    ("MEDICARE_ID", re.compile(r"(?i)\b(?:medicare|medicaid|member id|policy (?:no|number|#))\s*[:#-]?\s*([A-Z0-9-]{6,20})\b")),
    ("EMP_ID", re.compile(r"(?i)\b(?:employee id|emp(?:loyee)? ?(?:no|#|number))\s*[:#-]?\s*([A-Z0-9-]{3,15})\b")),
    ("HEALTH", re.compile(r"(?m)\b(?i:diagnos[ie]s|dx|condition|medical condition|medications?|meds|prescriptions?|rx|"
                          r"allerg(?:y|ies)|icd-?1[01](?: code)?|treatment|procedure|symptoms?|chief complaint|"
                          r"medical history|reason for visit|lab results?|test results?)[ \t]*[:#-][ \t]*"
                          r"((?:(?![A-Z][a-zA-Z]+(?: [A-Za-z]+)?[ \t]*:)[^\n:]){2,80}?)(?=[ \t]+[A-Z][a-zA-Z]+(?: [A-Za-z]+)?[ \t]*:|[ \t]*$)")),
    ("CVV", re.compile(r"(?i)\b(?:cvv2?|cvc2?|cw2?|cvy|cid|card security code|security code)\s*[:#-]?\s*(\d{3,4})\b")),
    ("CARD_EXP", re.compile(r"(?i)\b(?:exp(?:iry|iration)?(?: date)?|valid thru|good thru|expires)\s*[:#-]?\s*(\d{1,2}\s?/\s?\d{2,4})\b")),
    ("SECRET", re.compile(r"(?i)\b(?:password|passwd|pwd|pin|api[_ -]?key|secret|token|door code|lock code|wi-?fi password)\s*[:=]\s*(\S{3,})")),
]
NAME_PHRASE_RE = re.compile(
    r"(?:\b(?:[Mm]y name is|[Nn]ame is|[Tt]his is|I am|I'm|[Ss]igned|[Ff]rom|[Dd]ear|[Hh]i|[Hh]ello|[Rr]egards,?|"
    r"[Ss]incerely,?|[Tt]hanks,?|[Tt]hank you,?|[Cc]ontact|[Ss]poke with|[Cc]alled|[Cc]all|[Aa]sk|[Ee]mail|[Tt]ext|[Nn]otify|[Tt]ell|[Aa]ttn:?|[Cc]c:?|(?:[Aa]pproved|[Rr]eported|[Ss]ubmitted|[Rr]equested|[Ss]igned|[Pp]repared|[Rr]eviewed|[Cc]reated) by|[Aa]ssigned to|[Mm]eet with|[Ww]orking with|[Ee]mployee|[Cc]ustomer|[Pp]atient|[Uu]ser|[Gg]uest|[Tt]enant|[Mm]r\.?|[Mm]rs\.?|[Mm]s\.?|[Dd]r\.?)"
    r"[ \t]*\n?[ \t]*)((?:Mr\.?|Mrs\.?|Ms\.?|Dr\.?)?[ \t]?[A-Z][a-z]+(?:[ \t]+[A-Z]\.?)?(?:[ \t]+[A-Z][a-z'-]+){1,2})\b")
NAME_LABEL_RE = re.compile(
    r"(?i)\b(?:name|full name|employee|patient|guest|tenant|applicant|caller|requested for|contact|cardholder|card holder|"
    r"name on card|account holder|account name|beneficiary|insured|member|subscriber|customer|client|lead|project lead|"
    r"team lead|manager|supervisor|owner|author|prepared by|approved by|signed by|reviewer|poc|point of contact|"
    r"recipient|sender|attendee|candidate|key personnel|consultant|spouse|dependent|emergency contact|physician|provider)"
    r"[ \t]*[:=-][ \t]*"
    r"((?-i:[A-Z][a-zA-Z'-]+(?:[ \t]+[A-Z]\.?)?(?:[ \t]+[A-Z][a-zA-Z'-]+){1,2}))"
)

# ---------------------------------------------------------------------------
# Column/field-name hints (CSV, XLSX, JSON keys). Headers are normalized first:
#   camelCase -> snake, Salesforce "__c" removed, ServiceNow "u_" prefix removed,
#   dot-walked paths ("caller_id.email", "Owner.Email") use the last segment.
# Works for ServiceNow, Salesforce, Workday, Dynamics, SAP SuccessFactors,
# Oracle HCM, HubSpot, Jira, Zendesk, generic exports, etc.
# Add org-specific fields with --fields fields.txt  (lines: header=CATEGORY)
# ---------------------------------------------------------------------------
HEADER_HINTS = [
    # SPII
    (r"ssn|social_?sec|national_?id|tax_?id|tin$|sin$|nino", "SSN"),
    (r"itin", "ITIN"),
    (r"dob|birth", "DOB"),
    (r"licen[cs]e|passport|gov(ernment)?_?id|a_?number|alien|visa_?(no|number)|green_?card|i_?94", "GOV_ID"),
    (r"bank_?(acct|account|no|num)|routing|iban|swift|aba$|account_?(no|num)|acct_?(no|num)|direct_?deposit", "BANK_ACCT"),
    (r"card_?(no|num)|credit_?card|cc_?num|pan$", "CARD"),
    (r"cvv|cvc|card_?security", "CVV"),
    (r"card_?exp|expiration|exp_?date|valid_?thru", "CARD_EXP"),
    (r"password|passwd|pin$|token|secret|security_?answer|door_?code|lock_?code|wifi|mother.?s_?maiden", "SECRET"),
    (r"(^|_)(gender|sex)$|race|ethnic|religio|disab|veteran|marital|sexual|gender_?ident|citizenship|immigration|union_?member|criminal|background_?check|clearance_?investigation", "DEMOGRAPHIC"),
    # PHI
    (r"mrn|medical|diagnos|condition|medication|prescription|icd|allerg|health|treatment|patient_?notes|leave_?reason|accommodation", "HEALTH"),
    (r"member_?id|medicare|medicaid|insurance_?(id|no)|policy_?(no|number)|benefit_?plan_?id", "MEDICARE_ID"),
    # PII
    (r"e_?mail", "EMAIL"),
    (r"phone|mobile|cell|fax|tel(ephone)?$|whatsapp", "PHONE"),
    (r"zip|postal|postcode", "ZIP"),
    (r"street|address|addr|line_?1|line_?2|home_?location", "ADDRESS"),
    (r"latitude|longitude|^lat$|^lng$|^lon$|gps|geo_?loc|coordinates", "GPS"),
    (r"ip_?addr|^ip$|mac_?addr|device_?id|imei", "IP"),
    (r"emp(loyee)?_?(id|no|number)|worker_?id|personnel_?(no|number)|badge|user_?name$|user_?id$|login$|federation_?id", "EMP_ID"),
    (r"salary|compensation|base_?pay|bonus|wage|pay_?rate|hourly_?rate", "COMP"),
    (r"first_?name|last_?name|full_?name|middle_?name|legal_?name|preferred_?name|given_?name|family_?name|surname|nick_?name|"
     r"^name$|display_?name|^caller(_id)?$|opened_?by|requested_?for|requested_?by|^assigned_?to$|^owner(_id)?$|"
     r"(^|_)(manager|supervisor|approver)(_name|_id)?$|"
     r"(employee|emp|worker|customer|client|patient|guest|tenant|member|contact|person|requester|applicant|candidate|"
     r"student|subscriber|beneficiary|dependent|spouse|user|cardholder|account_?holder|insured|payee)_?name|"
     r"^worker$|^employee$|^contact$|^lead$|^guest$|^tenant$|^patient$|^applicant$|^candidate$|"
     r"emergency_?contact|^spouse$|^dependents?$|^beneficiary$|cardholder", "PERSON"),
]
CATEGORY_CLASS.update({"DEMOGRAPHIC": "SPII", "COMP": "PII"})
CUSTOM_FIELDS = {}  # normalized header -> category (from pii_fields.txt / --fields)
CUSTOM_REGEX = []   # (category, compiled regex) for values in free text
FIELDS_FILE = "pii_fields.txt"
USER_FIELDS = Path.home() / ".pii-privacy-guard" / FIELDS_FILE   # shared by the CLI and the MCP server


def normalize_header(h):
    h = str(h or "").strip()
    h = h.split(".")[-1]                       # dot-walk / relationship path
    h = re.sub(r"__(c|r|pc)$", "", h, flags=re.I)  # Salesforce custom suffixes
    h = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", h)  # camelCase -> snake
    h = re.sub(r"[^A-Za-z0-9]+", "_", h).strip("_").lower()
    h = re.sub(r"^u_", "", h)                   # ServiceNow custom prefix
    return h


PERSON_PARENTS = r"^(owner|contact|lead|user|caller(_id)?|created_?by|last_?modified_?by|opened_?by|requested_?for|" \
                 r"assigned_?to|manager|worker|employee|patient|guest|customer|person_?account|requester|approver)$"


def header_category(header):
    raw = str(header or "").strip().lower()
    segs = [x for x in str(header or "").split(".") if x]
    if len(segs) > 1 and normalize_header(segs[-1]) in ("name", "full_name", "display_name"):
        parent = normalize_header(segs[-2])
        if not re.search(PERSON_PARENTS, parent):
            return CUSTOM_FIELDS.get(raw)   # e.g. Account.Name, Company.Name: not a person
    if raw in CUSTOM_FIELDS:
        return CUSTOM_FIELDS[raw]
    h = normalize_header(header)
    if h in CUSTOM_FIELDS:
        return CUSTOM_FIELDS[h]
    for pat, cat in HEADER_HINTS:
        if re.search(pat, h):
            return cat
    return None


def _register(cat_spec):
    cat, _, cls = cat_spec.strip().upper().partition(":")
    cat = re.sub(r"[^A-Z0-9_]", "_", cat)
    if cls in ("PII", "SPII", "PHI"):
        CATEGORY_CLASS[cat] = cls
    elif cat not in CATEGORY_CLASS and cat != "NONE":
        CATEGORY_CLASS[cat] = "PII"
    return cat


def load_fields(path):
    """Lines:  Field_Name=CATEGORY[:CLASS]   or   regex:<pattern>=CATEGORY[:CLASS]"""
    if not path or not Path(path).exists():
        return
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        left, right = line.rsplit("=", 1)
        cat = _register(right)
        if left.lower().startswith("regex:"):
            try:
                CUSTOM_REGEX.append((cat, re.compile(left[6:].strip())))
            except re.error as e:
                print(f"Skipping bad regex in {path}: {left[6:]} ({e})")
        else:
            CUSTOM_FIELDS[left.strip().lower()] = cat
            CUSTOM_FIELDS[normalize_header(left)] = cat


def load_all_fields(extra=None):
    seen = set()
    for p in (Path(__file__).resolve().parent / FIELDS_FILE, USER_FIELDS, Path.cwd() / FIELDS_FILE,
              Path(extra) if extra else None):
        if p and p.exists() and p.resolve() not in seen:
            seen.add(p.resolve())
            load_fields(p)


def luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


# ---------------------------------------------------------------------------
# Fake data (no third-party libraries). Values are format-preserving and use
# reserved / never-issued ranges where they exist.
# ---------------------------------------------------------------------------
import hashlib
import random
import secrets as _secrets

FIRST = ["Avery", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Quinn", "Parker", "Rowan", "Skyler",
         "Elena", "Marcus", "Priya", "Daniel", "Sofia", "Omar", "Grace", "Lucas", "Amara", "Ethan",
         "Nora", "Mateo", "Leah", "Isaac", "Maya", "Henry", "Zara", "Owen", "Chloe", "Samir",
         "Ivy", "Felix", "Hana", "Caleb", "Lena", "Theo", "Ruby", "Arjun", "Clara", "Miles"]
LAST = ["Whitfield", "Okafor", "Lindqvist", "Moreno", "Castellan", "Brightwater", "Nakamura", "Delacroix",
        "Ashby", "Fairbanks", "Holloway", "Kensington", "Marlowe", "Pemberton", "Quillon", "Rutledge",
        "Sandoval", "Thornbury", "Vance", "Westbrook", "Yardley", "Abernathy", "Calloway", "Draycott",
        "Ellsworth", "Galloway", "Hartigan", "Ingram", "Jessup", "Kingsley", "Lockhart", "Merriweather",
        "Northcott", "Oakridge", "Prescott", "Ravenscroft", "Stanhope", "Tremaine", "Underwood", "Winslow"]
STREETS = ["Sample", "Testing", "Placeholder", "Fictional", "Demo", "Example", "Mockingbird", "Sandbox",
           "Synthetic", "Imaginary", "Notreal", "Dummy"]
SUFFIX = ["Street", "Avenue", "Road", "Lane", "Drive", "Court", "Way", "Place"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
NEVER_FAKE = {"SECRET", "HEALTH", "DEMOGRAPHIC", "CVV"}
CATEGORY_FORMATTED = {"EMP_ID", "GOV_ID", "MRN", "MEDICARE_ID"}


def _shape(orig, digits_fn, rng):
    """Keep letters, punctuation and layout of orig; refill the digits."""
    out = []
    for ch in orig:
        if ch.isdigit():
            out.append(digits_fn())
        else:  # keep letters (prefixes like EMP-, MRN) and punctuation
            out.append(ch)
    return "".join(out)


def _fill_digits(orig, digits):
    it = iter(digits)
    return "".join(next(it, "0") if ch.isdigit() else ch for ch in orig)


def _luhn_complete(prefix_digits):
    for d in "0123456789":
        if luhn_ok(prefix_digits + d):
            return prefix_digits + d


class Faker:
    def __init__(self, salt=None):
        self.salt = salt or _secrets.token_hex(16)   # random per run: fakes can't be reversed by re-running
        self.used = set()
        self.name_parts = {}                          # real name part (lower) -> fake part
        self.last_hint = set()                        # real parts known to be surnames
        self.counter = {}

    def rng(self, cat, value, attempt=0):
        h = hashlib.sha256(f"{self.salt}|{cat}|{value.lower()}|{attempt}".encode()).hexdigest()
        return random.Random(int(h, 16))

    def fake(self, cat, value, seed=""):
        if cat in NEVER_FAKE or CATEGORY_CLASS.get(cat) == "PHI":
            return None
        if cat == "PERSON":  # uniqueness is guaranteed per name part
            return self._make(cat, value, self.rng(cat, value + seed))
        for attempt in range(60):
            r = self.rng(cat, value + seed, attempt)
            f = self._make(cat, value, r)
            if f and f not in self.used and f.lower() != value.lower():
                self.used.add(f)
                return f
        return None

    def _name_part(self, part, pool, r):
        k = part.lower()
        if k not in self.name_parts:
            taken = set(self.name_parts.values())
            options = [x for x in pool if x not in taken and x.lower() != k] or \
                      [f"{x}{n}" for n in range(2, 99) for x in pool if f"{x}{n}" not in taken]
            self.name_parts[k] = r.choice(options)
        return self.name_parts[k]

    def _make(self, cat, v, r):
        d = lambda: str(r.randint(0, 9))
        if cat == "PERSON":
            parts = [p for p in re.split(r"\s+", v.strip()) if p]
            if len(parts) == 1:
                return self._name_part(parts[0], LAST if parts[0].lower() in self.last_hint else FIRST, r)
            for p in parts[1:]:
                self.last_hint.add(p.lower())
            out = [self._name_part(parts[0], FIRST, r)]
            out += [p if re.fullmatch(r"[A-Z]\.?", p) else self._name_part(p, LAST, r) for p in parts[1:]]
            return " ".join(out)
        if cat == "EMAIL":
            return f"{r.choice(FIRST)}.{r.choice(LAST)}{r.randint(1, 999)}@example.com".lower()
        if cat in ("SSN", "ITIN"):
            return _fill_digits(v if len(re.sub(r"\D", "", v)) == 9 else "000-00-0000",
                                f"9{r.randint(0,9)}{r.randint(0,9)}00{r.randint(0,9999):04d}")
        if cat == "PHONE":
            n = len(re.sub(r"\D", "", v))
            core = f"{r.randint(201, 989)}5550{r.randint(100, 199)}"
            return _fill_digits(v, ("1" + core) if n == 11 else core)
        if cat == "ADDRESS":
            return f"{r.randint(10, 9999)} {r.choice(STREETS)} {r.choice(SUFFIX)}"
        if cat == "ZIP":
            n = len(re.sub(r"\D", "", v))
            return _fill_digits(v, "000" + "".join(d() for _ in range(max(n, 5) - 3)))
        if cat == "DOB":
            y, m, dd = r.randint(1955, 2003), r.randint(1, 12), r.randint(1, 28)
            t = v.strip()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", t):
                return f"{y}-{m:02d}-{dd:02d}"
            if re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}", t):
                sep = "/" if "/" in t else "-"
                return f"{m:02d}{sep}{dd:02d}{sep}{y}"
            if re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{2}", t):
                sep = "/" if "/" in t else "-"
                return f"{m:02d}{sep}{dd:02d}{sep}{y % 100:02d}"
            return f"{MONTHS[m - 1]} {dd}, {y}"
        if cat == "CARD":
            n = len(re.sub(r"\D", "", v)) or 16
            first = re.sub(r"\D", "", v)[:1]
            pre = {"3": "370000", "5": "510000", "6": "601100"}.get(first, "400000")
            body = pre + "".join(d() for _ in range(n - 7))
            return _fill_digits(v, _luhn_complete(body))
        if cat == "CARD_EXP":
            m, y = r.randint(1, 12), r.randint(28, 35)
            return f"{m:02d}/20{y}" if re.search(r"\d{4}\s*$", v) else f"{m:02d}/{y}"
        if cat == "IP":
            return f"{r.choice(['192.0.2', '198.51.100', '203.0.113'])}.{r.randint(1, 254)}"
        if cat == "GPS":
            return f"{r.uniform(-0.5, 0.5):.6f}, {r.uniform(-0.5, 0.5):.6f}"
        if cat == "BANK_ACCT":
            n = len(re.sub(r"\D", "", v)) or 10
            return _fill_digits(v, "00" + "".join(d() for _ in range(n - 2)))
        if cat == "COMP":
            digits = re.sub(r"\D", "", v)
            if not digits:
                return _shape(v, d, r)
            new = str(r.randint(1, 9)) + "".join(d() for _ in range(len(digits) - 1))
            return _fill_digits(v, new)
        # EMP_ID, GOV_ID, MRN, MEDICARE_ID and any custom category: same shape, new characters
        if (" " in v.strip() or not re.search(r"\d", v)) and cat not in CATEGORY_FORMATTED:
            self.counter[cat] = self.counter.get(cat, 0) + 1
            return f"Sample {cat.replace('_', ' ').title()} {self.counter[cat]}"
        return _shape(v, d, r)

    def generate(self, cat, i, header=""):
        """Brand-new synthetic value for the generate command."""
        seed = f"gen{i}"
        samples = {"PERSON": ("Last" if re.search(r"last|surname|family", normalize_header(header)) else
                              "First" if re.search(r"first|given|preferred", normalize_header(header)) else "Full"),
                   "EMAIL": "a@b.com", "SSN": "000-00-0000", "ITIN": "900-70-0000", "PHONE": "(000) 000-0000",
                   "ADDRESS": "1 A St", "ZIP": "00000", "DOB": "2000-01-01", "CARD": "0000 0000 0000 0000",
                   "IP": "0.0.0.0", "GPS": "0,0", "BANK_ACCT": "0000000000", "COMP": "85000",
                   "EMP_ID": "E000000", "GOV_ID": "S0000000", "MRN": "MRN000000", "MEDICARE_ID": "0AA0AA0AA00"}
        if cat == "PERSON":
            r = self.rng(cat, seed)
            kind = samples["PERSON"]
            return r.choice(FIRST) if kind == "First" else r.choice(LAST) if kind == "Last" else \
                f"{r.choice(FIRST)} {r.choice(LAST)}"
        if cat in NEVER_FAKE:
            return f"[{cat}]"
        return self.fake(cat, samples.get(cat, "X0000000"), seed=seed) or f"[{cat}]"


class Scrubber:
    def __init__(self, names=None, keep=None, fake=False, faker=None):
        self.map = {}        # (category, real value) -> (placeholder, real value)
        self.counts = {}     # category -> n
        self.fake_mode = fake
        self.faker = faker or (Faker() if fake else None)
        self.fake_of = {}    # placeholder -> fake value
        self.names = sorted({n.strip() for n in (names or []) if n.strip()}, key=len, reverse=True)
        self.keep = {k.upper() for k in (keep or [])}

    def token(self, cat, value):
        value = value.strip()
        if not value or cat in self.keep:
            return value
        key = (cat, value.lower())
        if key not in self.map:
            self.counts[cat] = self.counts.get(cat, 0) + 1
            self.map[key] = (f"[{cat}_{self.counts[cat]}]", value)
        return self.map[key][0]

    def finalize(self, text):
        """In --fake mode swap placeholders for consistent fake values (done last so
        fake values are never re-scanned by the detectors)."""
        if not self.fake_mode or not isinstance(text, str) or "[" not in text:
            return text
        by_tok = {tok: (cat, val) for (cat, _), (tok, val) in self.map.items()}

        def sub(m):
            tok = m.group(0)
            if tok not in by_tok:
                return tok
            if tok not in self.fake_of:
                cat, val = by_tok[tok]
                self.fake_of[tok] = self.faker.fake(cat, val) or tok
            return self.fake_of[tok]
        return re.sub(r"\[[A-Z][A-Z0-9_]*_\d+\]", sub, text)

    def learn_name(self, value):
        parts = [value.strip()] + [w for w in re.split(r"[\s,]+", value) if len(w) >= 3 and w[:1].isupper()]
        for n in parts:
            if n and n not in self.names:
                self.names.append(n)
        self.names.sort(key=len, reverse=True)

    def _sub_group(self, cat, regex, text):
        def repl(m):
            full, val = m.group(0), m.group(1)
            return full.replace(val, self.token(cat, val))
        return regex.sub(repl, text)

    def scrub_text(self, text):
        # learn labeled names first so every later mention is masked too
        for rx in (NAME_LABEL_RE, NAME_PHRASE_RE):
            for m in rx.finditer(text):
                n = re.sub(r"^(Mr|Mrs|Ms|Dr)\.?\s+", "", m.group(1).strip())
                ws = n.split()
                while ws and re.fullmatch(r"(Team|Department|Desk|Group|Inc|LLC|Corp|Support|Service|Services|Office|Bank|Center|Centre|Help|Hub|Portal|Agency|Program|Project|Board|Committee|Division|Unit|Branch|Federal|State|County|City|University|Hospital|Clinic|Practice|Health|Company|Partners|Solutions|Consulting|Systems|Technologies|Platform|Employee|Customer|Patient|Member|Name|ID|Number|No|Date|Phone|Mobile|Email|Address|SSN|DOB|Account|Routing|Card|Dept|Title|Role|Status|Type|Officer|Specialist|Director|Manager|Lead|Analyst|Engineer|Architect|Developer|Representative|Coordinator|Administrator|Admin|Contracting|Contract|Chief|Senior|Principal|Assistant|Officers|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|January|February|March|April|May|June|July|August|September|October|November|December)", ws[-1]):
                    ws.pop()
                if len(ws) >= 1 and not any(re.fullmatch(r"(Team|Department|Desk|Group|Inc|LLC|Corp|Support|Service|Services|Office|Bank|Center|Centre|Help|Hub|Portal|Agency|Program|Project|Board|Committee|Division|Unit|Branch|Federal|State|County|City|University|Hospital|Clinic|Practice|Health|Company|Partners|Solutions|Consulting|Systems|Technologies|Platform|Employee|Customer|Patient|Member|Name|ID|Number|No|Date|Phone|Mobile|Email|Address|SSN|DOB|Account|Routing|Card|Dept|Title|Role|Status|Type|Officer|Specialist|Director|Manager|Lead|Analyst|Engineer|Architect|Developer|Representative|Coordinator|Administrator|Admin|Contracting|Contract|Chief|Senior|Principal|Assistant|Officers|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|January|February|March|April|May|June|July|August|September|October|November|December)", w) for w in ws) \
                        and (len(ws) >= 2 or m.group(1).startswith(("Mr", "Mrs", "Ms", "Dr"))):
                    self.learn_name(" ".join(ws))
        text = EMAIL_RE.sub(lambda m: self.token("EMAIL", m.group(0)), text)  # before names
        for name in self.names:  # user-supplied names first
            text = re.sub(r"\b" + re.escape(name) + r"\b", lambda m: self.token("PERSON", m.group(0)), text, flags=re.I)
        for cat, rx in CUSTOM_REGEX:  # user-flagged patterns
            if rx.groups:
                text = self._sub_group(cat, rx, text)
            else:
                text = rx.sub(lambda m, c=cat: self.token(c, m.group(0)), text)
        for cat, rx in LABELED:
            text = self._sub_group(cat, rx, text)
        text = self._sub_group("DOB", DOB_RE, text)
        text = EMAIL_RE.sub(lambda m: self.token("EMAIL", m.group(0)), text)
        text = GPS_RE.sub(lambda m: self.token("GPS", m.group(0)), text)
        text = IP_RE.sub(lambda m: self.token("IP", m.group(0)), text)
        text = ADDRESS_RE.sub(lambda m: self.token("ADDRESS", m.group(0)), text)

        def card(m):
            d = re.sub(r"\D", "", m.group(0))
            return self.token("CARD", m.group(0)) if 13 <= len(d) <= 19 and luhn_ok(d) else m.group(0)
        text = CARD_RE.sub(card, text)
        text = ITIN_RE.sub(lambda m: self.token("ITIN", m.group(0)), text)
        text = SSN_RE.sub(lambda m: self.token("SSN", m.group(0)), text)
        text = PHONE_RE.sub(lambda m: self.token("PHONE", m.group(0)), text)
        return self.finalize(text)

    def scrub_cell(self, header, value):
        if value is None or str(value).strip() == "":
            return value
        cat = header_category(header)
        if cat == "NONE":
            return value
        if cat:
            if cat == "PERSON":
                self.learn_name(str(value))
                if self.faker and re.search(r"last|surname|family", normalize_header(header)):
                    self.faker.last_hint.add(str(value).strip().lower())
            return self.finalize(self.token(cat, str(value)))
        return self.scrub_text(str(value))

    def summary(self):
        out = {}
        for (cat, _), (tok, _) in self.map.items():
            cls = CATEGORY_CLASS.get(cat, "PII")
            out.setdefault(cls, {}).setdefault(cat, 0)
            out[cls][cat] += 1
        return out

    def key_json(self):
        out = {}
        for (cat, _), (tok, val) in self.map.items():
            shown = self.fake_of.get(tok, tok) if self.fake_mode else tok
            out[shown] = {"value": val, "category": cat, "class": CATEGORY_CLASS.get(cat, "PII"),
                          "placeholder": tok}
        return out


# ---------------------------------------------------------------------------
# File handlers
# ---------------------------------------------------------------------------
TEXT_EXT = {".txt", ".md", ".json", ".log", ".xml", ".html", ".htm", ".yaml", ".yml"}


def process(path: Path, s: Scrubber):
    ext = path.suffix.lower()
    try:
        from pii_media import process_media
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from pii_media import process_media
    media = process_media(path, s)
    if media is not None:
        return media
    if ext in (".csv", ".tsv"):
        delim = "\t" if ext == ".tsv" else ","
        rows = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig")), delimiter=delim))
        if not rows:
            return ""
        header, out = rows[0], [rows[0]]
        for r in rows[1:]:
            out.append([s.scrub_cell(header[i] if i < len(header) else "", v) for i, v in enumerate(r)])
        buf = io.StringIO()
        csv.writer(buf, delimiter=delim).writerows(out)
        return buf.getvalue()
    if ext == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return s.scrub_text(path.read_text(encoding="utf-8", errors="replace"))

        def walk(o, key=""):
            if isinstance(o, dict):
                # ServiceNow reference objects: {"display_value": ..., "link": ...}
                return {k: walk(v, "" if k == "link" else (key if k in ("display_value", "value") else k)) for k, v in o.items()}
            if isinstance(o, list):
                return [walk(v, key) for v in o]
            if isinstance(o, str):
                return s.scrub_cell(key, o)
            if isinstance(o, (int, float)) and not isinstance(o, bool) and header_category(key) not in (None, "NONE"):
                return s.scrub_cell(key, str(o))
            return o
        return json.dumps(walk(data), indent=2)
    if ext in TEXT_EXT:
        return s.scrub_text(path.read_text(encoding="utf-8", errors="replace"))
    if ext == ".docx":
        try:
            import docx  # python-docx
        except ImportError:
            sys.exit("For .docx run: pip install python-docx")
        d = docx.Document(str(path))
        paras = list(d.paragraphs)
        for t in d.tables:
            for row in t.rows:
                for c in row.cells:
                    paras.extend(c.paragraphs)
        for sec in d.sections:
            paras.extend(sec.header.paragraphs)
            paras.extend(sec.footer.paragraphs)
        for p in paras:
            new = s.scrub_text(p.text)
            if new != p.text:
                for r in p.runs[1:]:
                    r.text = ""
                if p.runs:
                    p.runs[0].text = new
        return d
    if ext == ".xlsx":
        try:
            import openpyxl
        except ImportError:
            sys.exit("For .xlsx run: pip install openpyxl")
        wb = openpyxl.load_workbook(str(path))
        for ws in wb.worksheets:
            headers = [str(c.value or "") for c in next(ws.iter_rows(min_row=1, max_row=1), [])]
            for row in ws.iter_rows(min_row=2):
                for i, c in enumerate(row):
                    if isinstance(c.value, str) or (c.value is not None and not isinstance(c.value, bool)):
                        if isinstance(c.value, str) and c.value.startswith("="):
                            continue
                        c.value = s.scrub_cell(headers[i] if i < len(headers) else "", c.value)
        return wb
    sys.exit(f"Unsupported file type: {ext}. Supported: text, csv, json, docx, xlsx, pptx, pdf, eml, and images.")


def save(result, path: Path, out: Path):
    if isinstance(result, str):
        out.write_text(result, encoding="utf-8")
    else:
        result.save(str(out))


def print_summary(s: Scrubber, label):
    summ = s.summary()
    total = sum(n for cats in summ.values() for n in cats.values())
    print(f"\n{label}: {total} unique sensitive values")
    for cls in ("SPII", "PCI", "PHI", "PII"):
        if cls in summ:
            print(f"  {cls}: " + ", ".join(f"{c} x{n}" for c, n in sorted(summ[cls].items())))
    if total == 0:
        print("  Nothing detected. Still review names and free-text notes by eye.")


def cmd_scan(a):
    load_all_fields(a.fields)
    s = Scrubber(names=_names(a.names))
    process(Path(a.file), s)
    s = Scrubber(names=s.names)
    process(Path(a.file), s)
    print_summary(s, "Scan")


def cmd_scrub(a):
    load_all_fields(a.fields)
    p = Path(a.file)
    keep = a.keep.split(",") if a.keep else []
    s = Scrubber(names=_names(a.names), keep=keep)
    process(p, s)                                   # pass 1: learn names
    s = Scrubber(names=s.names, keep=keep, fake=a.fake)
    result = process(p, s)                          # pass 2: scrub consistently
    out = p.with_name(f"{p.stem}.scrubbed{p.suffix}")
    key = p.with_name(f"{p.stem}.pii-key.json")
    save(result, p, out)
    key.write_text(json.dumps(s.key_json(), indent=2), encoding="utf-8")
    print_summary(s, "Scrubbed with FAKE data" if a.fake else "Scrubbed")
    for k, v in (getattr(result, "info", None) or {}).items():
        print(f"  {k}: {v}")
    if a.fake:
        print("  Secrets, health and demographic values stay as [PLACEHOLDERS].")
    print(f"\n  Upload to the AI : {out}")
    print(f"  KEEP LOCAL ONLY  : {key}   (do NOT upload, share, or commit)")
    print("  Tip: open the scrubbed file and check free-text fields before uploading.")


def cmd_restore(a):
    p = Path(a.file)
    keymap = json.loads(Path(a.key).read_text(encoding="utf-8"))
    only = {x.strip().upper() for x in a.only.split(",")} if a.only else None
    pairs = [(t, v["value"]) for t, v in keymap.items()
             if not only or v["category"] in only or v["class"] in only]
    pairs.sort(key=lambda x: len(x[0]), reverse=True)  # [PERSON_10] before [PERSON_1]

    def fill(text):
        for t, v in pairs:
            text = text.replace(t, v)
        return text

    ext = p.suffix.lower()
    out = p.with_name(f"{p.stem}.restored{p.suffix}")
    from pii_media import IMAGE_EXT, restore_pptx
    if ext in IMAGE_EXT or ext == ".pdf":
        sys.exit("Images and PDFs are redacted one-way (pixels/text removed). Use your original file; "
                 "restore works on documents drafted from them.")
    if ext == ".pptx":
        restore_pptx(p, fill, out)
        print(f"Restored {len(pairs)} placeholder types -> {out}  (local file; review before sending)")
        return
    if ext == ".eml":
        import email as _e, email.policy as _ep
        msg = _e.message_from_bytes(p.read_bytes(), policy=_ep.default)
        for h in ("From", "To", "Cc", "Bcc", "Reply-To", "Subject"):
            if msg[h]:
                v = fill(str(msg[h])); del msg[h]; msg[h] = v
        for part in msg.walk():
            if not part.is_multipart() and part.get_content_maintype() == "text":
                part.set_content(fill(part.get_content()), subtype=part.get_content_subtype())
        out.write_bytes(msg.as_bytes())
        print(f"Restored {len(pairs)} placeholder types -> {out}  (local file; review before sending)")
        return
    if ext == ".docx":
        import docx
        d = docx.Document(str(p))
        paras = list(d.paragraphs) + [pp for t in d.tables for r in t.rows for c in r.cells for pp in c.paragraphs]
        for para in paras:
            new = fill(para.text)
            if new != para.text and para.runs:
                for r in para.runs[1:]:
                    r.text = ""
                para.runs[0].text = new
        d.save(str(out))
    elif ext == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(str(p))
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str):
                        c.value = fill(c.value)
        wb.save(str(out))
    else:
        out.write_text(fill(p.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"Restored {len(pairs)} placeholder types -> {out}  (local file; review before sending)")


def cmd_flag(a):
    target = Path.cwd() / FIELDS_FILE if a.local else USER_FIELDS
    target.parent.mkdir(parents=True, exist_ok=True)
    cat = a.category.upper() + (f":{a.cls.upper()}" if a.cls else "")
    if a.regex:
        re.compile(a.regex)
        line = f"regex:{a.regex}={cat}"
    elif a.field:
        line = f"{a.field}={cat}"
    else:
        sys.exit("Give a field name or --regex")
    existing = target.read_text(encoding="utf-8").splitlines() if target.exists() else \
        ["# pii-privacy-guard custom attributes. Field=CATEGORY[:CLASS] or regex:<pattern>=CATEGORY[:CLASS]",
         "# CLASS is PII, SPII or PHI. Use CATEGORY NONE to never mask a field. Keep this file local."]
    if line in existing:
        print(f"Already flagged: {line}")
        return
    existing.append(line)
    target.write_text("\n".join(existing) + "\n", encoding="utf-8")
    print(f"Flagged: {line}\n  saved to {target} (loaded automatically by scan/scrub/generate)")


def cmd_generate(a):
    load_all_fields(a.fields)
    if a.like:
        with open(a.like, encoding="utf-8-sig", newline="") as fh:
            headers = next(csv.reader(fh))       # header row only; no values are read
    elif a.headers:
        headers = [h.strip() for h in a.headers.split(",") if h.strip()]
    else:
        sys.exit("Give --headers or --like")
    fk = Faker()
    rows = []
    people = []
    for i in range(1, a.rows + 1):
        r = fk.rng("ROW", str(i))
        first, last = r.choice(FIRST), r.choice(LAST)
        people.append((first, last))
        row = []
        for h in headers:
            cat = header_category(h)
            nh = normalize_header(h)
            if cat == "PERSON":
                row.append(last if re.search(r"last|surname|family", nh) else
                           first if re.search(r"first|given|preferred", nh) else f"{first} {last}")
            elif cat == "EMAIL":
                row.append(f"{first}.{last}{i}@example.com".lower())
            elif cat and cat != "NONE":
                row.append(fk.generate(cat, i, h))
            elif re.search(r"(^|_)id$|number$|^sys_id$", nh):
                row.append(f"TEST{i:05d}")
            else:
                row.append(f"Sample {h} {i}")
        rows.append(row)
    out = Path(a.out)
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(rows)
    print(f"Generated {a.rows} synthetic rows -> {out}  (all values fake; safe to upload)")


def _names(path):
    return Path(path).read_text(encoding="utf-8").splitlines() if path else []


def main():
    ap = argparse.ArgumentParser(description="Local PII/SPII/PHI scrubber (pii-privacy-guard)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("scan", "scrub"):
        sp = sub.add_parser(name)
        if name == "scrub":
            sp.add_argument("--fake", action="store_true", help="use realistic fake values instead of placeholders")
        sp.add_argument("file")
        sp.add_argument("--names", help="text file with one person name per line to always mask")
        sp.add_argument("--fields", help="text file of org-specific fields: header=CATEGORY (CATEGORY=NONE to never mask)")
        if name == "scrub":
            sp.add_argument("--keep", help="comma list of categories to leave unmasked, e.g. ZIP,EMAIL")
    rp = sub.add_parser("restore")
    rp.add_argument("file")
    rp.add_argument("--key", required=True)
    rp.add_argument("--only", help="restore only these categories/classes, e.g. PERSON,EMAIL or PII")
    fp = sub.add_parser("flag", help="mark an extra field or value pattern as PII")
    fp.add_argument("field", nargs="?")
    fp.add_argument("category", nargs="?", help="e.g. CLEARANCE, EMP_ID, SSN, PERSON, or NONE")
    fp.add_argument("--regex", help="value pattern for free text, e.g. 'EMP-\\d{6}'")
    fp.add_argument("--class", dest="cls", choices=["PII", "SPII", "PHI", "pii", "spii", "phi"])
    fp.add_argument("--local", action="store_true", help="save to ./pii_fields.txt instead of ~/.pii-privacy-guard/")
    gp = sub.add_parser("generate", help="create a fully synthetic dataset")
    gp.add_argument("--headers")
    gp.add_argument("--like", help="CSV whose header row to copy (values are not read)")
    gp.add_argument("--rows", type=int, default=25)
    gp.add_argument("--fields")
    gp.add_argument("-o", "--out", default="synthetic.csv")
    a = ap.parse_args()
    if a.cmd == "flag":
        if a.regex and a.field and not a.category:
            a.category, a.field = a.field, None
        if not a.category:
            ap.error("flag needs a CATEGORY")
    {"scan": cmd_scan, "scrub": cmd_scrub, "restore": cmd_restore,
     "flag": cmd_flag, "generate": cmd_generate}[a.cmd](a)


if __name__ == "__main__":
    main()
