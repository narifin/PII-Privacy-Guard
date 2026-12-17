"""pii-privacy-guard media self-test: builds invented images, PDFs, a deck and an email, scrubs each
in placeholder and fake mode, then re-reads the output (OCR / text extraction) to confirm no
original value survives. Needs: pillow pytesseract pymupdf python-pptx + Tesseract.
Run: python test_pii_media.py"""
import warnings
warnings.filterwarnings("ignore")
from pathlib import Path
import shutil, sys

from pathlib import Path
import shutil
from PIL import Image, ImageDraw, ImageFont
import pymupdf

import sys, tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pii_media import _font
W = Path(tempfile.gettempdir()) / "pii_privacy_guard_media_tests"; shutil.rmtree(W, ignore_errors=True); W.mkdir(parents=True)
F = FB = _font

# 1 credit card photo-style image
img = Image.new("RGB", (1012, 638), (28, 64, 120)); d = ImageDraw.Draw(img)
d.rounded_rectangle([20, 20, 992, 618], 30, fill=(36, 82, 150))
d.text((60, 60), "FIRST HARBOR BANK", font=FB(40), fill="white")
d.rectangle([60, 170, 170, 250], fill=(212, 175, 55))
d.text((60, 300), "4532 0151 1283 0366", font=FB(64), fill="white")
d.text((60, 410), "VALID THRU 08/28", font=F(34), fill="white")
d.text((60, 470), "Cardholder: Gabriel Okonjo", font=F(38), fill="white")
d.text((60, 540), "CVV: 731", font=F(30), fill="white")
img.save(W / "credit_card.png")

# 2 patient intake form (HIPAA)
img = Image.new("RGB", (1400, 1000), "white"); d = ImageDraw.Draw(img)
rows = ["PATIENT INTAKE FORM - Riverside Family Practice",
        "Patient name: Lorraine Vasquez",
        "DOB: 02/14/1961        SSN: 789-01-2345",
        "Address: 45 Elmwood Terrace, Hartford CT",
        "Phone: (860) 555-8890   Email: lvasquez61@aol.com",
        "MRN: MRN-00482917   Member ID: XKH448120937",
        "Diagnosis: Type 2 diabetes   Medication: Metformin 500mg",
        "Visit type: Follow-up   Clinic: Riverside Family Practice"]
for i, t in enumerate(rows):
    d.text((60, 60 + i * 110), t, font=FB(40) if i == 0 else F(36), fill="black")
img.save(W / "patient_intake.jpg", quality=95)

# 3 employee badge PNG with EXIF GPS
img = Image.new("RGB", (900, 560), (245, 245, 245)); d = ImageDraw.Draw(img)
d.text((40, 40), "CONTOSO EMPLOYEE ID", font=FB(40), fill="black")
d.text((40, 140), "Name: Tobias Rennick", font=F(40), fill="black")
d.text((40, 220), "Employee ID: 88231", font=F(40), fill="black")
d.text((40, 300), "DOB: 04/22/1988", font=F(40), fill="black")
d.text((40, 380), "Dept: IT Platform", font=F(40), fill="black")
exif = Image.Exif(); exif[0x8825] = {1: "N", 2: (41.0, 40.0, 30.0), 3: "W", 4: (72.0, 56.0, 40.0)}
exif[0x010F] = "PhoneMaker"
img.save(W / "badge.jpg", exif=exif, quality=95)

# 4 text PDF (HR letter with bank details)
doc = pymupdf.open(); p = doc.new_page()
y = 72
for t in ["Direct Deposit Authorization", "Employee: Claudia Ferreira   Employee ID: E10045",
          "SSN: 567-89-0123   DOB: 1990-06-02", "Bank: First Harbor Bank", "Routing number: 021000021",
          "Account number: 4471209938", "Corporate card 5425-2334-3010-9903 exp 11/27",
          "Approved by Harold Whitcombe, Payroll Manager", "Department: Engineering"]:
    p.insert_text((72, y), t, fontsize=12); y += 24
doc.set_metadata({"author": "Claudia Ferreira", "title": "DD form"}); doc.save(W / "direct_deposit.pdf")

# 5 scanned PDF (page is only an image)
doc = pymupdf.open(); p = doc.new_page()
p.insert_image(p.rect, filename=str(W / "patient_intake.jpg")); doc.save(W / "scanned_intake.pdf")

# 6 PowerPoint
from pptx import Presentation
from pptx.util import Inches
prs = Presentation(); s = prs.slides.add_slide(prs.slide_layouts[1])
s.shapes.title.text = "Key Personnel"
s.placeholders[1].text = "Project lead: Harold Whitcombe\nSSN: 890-12-3456\nEmail hwhitcombe@gmail.com"
tbl = s.shapes.add_table(2, 2, Inches(1), Inches(5), Inches(6), Inches(1)).table
tbl.cell(0, 0).text = "Name: Anjali Merchant"; tbl.cell(0, 1).text = "Clearance: Active Secret"
tbl.cell(1, 0).text = "Card 4111 1111 1111 1111"; tbl.cell(1, 1).text = "Role: Business Analyst"
s.notes_slide.notes_text_frame.text = "Call Anjali Merchant at 860-555-0199 before the orals."
prs.save(W / "key_personnel.pptx")

# 7 email with attachment
from email.message import EmailMessage
m = EmailMessage(); m["From"] = "Gabriel Okonjo <gabriel.okonjo@outlook.com>"; m["To"] = "support@contoso.com"
m["Subject"] = "Refund for Gabriel Okonjo"
m.set_content("Hi team, my name is Gabriel Okonjo. Card 4532 0151 1283 0366, CVV 731.\nRouting number: 026009593 Account number: 3301874456\nOrder ORD-88213.")
m.add_attachment((W / "credit_card.png").read_bytes(), maintype="image", subtype="png", filename="card.png")
(W / "refund.eml").write_bytes(m.as_bytes())


import subprocess, email, email.policy
warnings.filterwarnings("ignore")
import pytesseract, pymupdf
from PIL import Image, ImageOps
from pptx import Presentation

S = str(Path(__file__).resolve().parent / "pii_scrub.py")
CASES = {
 "credit_card.png": (["4532", "0366", "08/28", "Gabriel", "Okonjo", "731"], ["FIRST HARBOR BANK", "Cardholder"]),
 "patient_intake.jpg": (["Lorraine", "Vasquez", "02/14/1961", "789-01-2345", "Elmwood", "555-8890", "lvasquez61",
                         "00482917", "XKH448120937", "diabetes", "Metformin"], ["PATIENT INTAKE FORM", "Follow-up"]),
 "badge.jpg": (["Tobias", "Rennick", "88231", "04/22/1988"], ["CONTOSO EMPLOYEE ID", "IT Platform"]),
 "direct_deposit.pdf": (["Claudia", "Ferreira", "E10045", "567-89-0123", "1990-06-02", "021000021", "4471209938",
                         "5425-2334-3010-9903", "11/27", "Harold Whitcombe"], ["Direct Deposit Authorization", "First Harbor Bank", "Engineering", "Payroll Manager", "exp"]),
 "scanned_intake.pdf": (["Lorraine", "Vasquez", "789-01-2345", "Elmwood", "lvasquez61", "00482917", "diabetes", "Metformin"], ["PATIENT INTAKE FORM", "Riverside Family Practice"]),
 "key_personnel.pptx": (["Harold", "Whitcombe", "890-12-3456", "hwhitcombe", "Anjali", "Merchant", "4111 1111", "860-555-0199"],
                        ["Key Personnel", "Active Secret", "Business Analyst"]),
 "refund.eml": (["Gabriel", "Okonjo", "gabriel.okonjo", "4532 0151", "731", "026009593", "3301874456"], ["ORD-88213"]),
}


def read_back(p: Path):
    ext = p.suffix.lower()
    if ext in (".png", ".jpg"):
        return pytesseract.image_to_string(ImageOps.grayscale(Image.open(p)), config="--psm 6")
    if ext == ".pdf":
        d = pymupdf.open(str(p))
        txt = "\n".join(pg.get_text() for pg in d)
        ocr = "\n".join(pytesseract.image_to_string(Image.frombytes("RGB", (px.width, px.height), px.samples))
                        for px in (pg.get_pixmap(dpi=150) for pg in d))
        return txt + "\n" + ocr
    if ext == ".pptx":
        prs = Presentation(str(p)); out = []
        for sl in prs.slides:
            for sh in list(sl.shapes) + list(sl.notes_slide.shapes):
                if sh.has_text_frame: out.append(sh.text_frame.text)
                if getattr(sh, "has_table", False) and sh.has_table:
                    out += [c.text for r in sh.table.rows for c in r.cells]
        return "\n".join(out)
    m = email.message_from_bytes(p.read_bytes(), policy=email.policy.default)
    return "\n".join([str(m[h]) for h in ("From", "To", "Subject") if m[h]] +
                     [pt.get_content() for pt in m.walk() if not pt.is_multipart()])


ok_all = 0; total = 0
for fname, (secrets, keep) in CASES.items():
    p = W / fname
    for mode in ("placeholder", "fake"):
        for f in W.glob(f"{p.stem}.*"):
            if f.name != fname and "PREVIEW" not in f.name: f.unlink()
        subprocess.run([sys.executable, "-W", "ignore", S, "scrub", fname] + (["--fake"] if mode == "fake" else []),
                       cwd=W, capture_output=True, text=True)
        out = W / f"{p.stem}.scrubbed{p.suffix}"
        text = read_back(out)
        low = text.lower()
        leaks = [x for x in secrets if x.lower() in low]
        lost = [x for x in keep if x.lower() not in low]
        extra = ""
        if p.suffix == ".jpg":
            ex = Image.open(out).getexif(); extra = f" exif_tags={len(ex)}"
            leaks += ["EXIF/GPS"] if len(ex) else []
        if p.suffix == ".pdf":
            md = pymupdf.open(str(out)).metadata; extra = f" author='{md.get('author','')}'"
            leaks += ["metadata"] if md.get("author") else []
        good = not leaks and not lost
        ok_all += good; total += 1
        print(f"{'PASS' if good else 'FAIL'}  {fname:<22} {mode:<11} leaks={leaks or 0} lost={lost or 0}{extra}")
        if mode == "fake":
            (W / f"{p.stem}.FAKE_PREVIEW.txt").write_text(text)
        out.rename(W / f"{p.stem}.{mode}.out{p.suffix}")
print(f"\n{ok_all}/{total} passed")
