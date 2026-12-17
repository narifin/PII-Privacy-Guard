"""PII Privacy Guard self-test. All data below is invented. Run: python test_pii_privacy_guard.py
Needs python-docx and openpyxl for the Word and Excel cases."""
import csv, json, subprocess, sys, shutil
from pathlib import Path

S = str(Path(__file__).resolve().parent / "pii_scrub.py")
import tempfile
W = Path(tempfile.gettempdir()) / "pii_privacy_guard_tests"
shutil.rmtree(W, ignore_errors=True); W.mkdir(parents=True)


def write_csv(name, rows):
    with open(W / name, "w", newline="") as f:
        csv.writer(f).writerows(rows)


# ---------------------------------------------------------------- datasets
# each: file, list of values that MUST disappear, list of values that MUST stay
cases = []

# 1 Customer data (Salesforce Contact export)
write_csv("customers_salesforce.csv", [
    ["Id", "FirstName", "LastName", "Email", "MobilePhone", "MailingStreet", "MailingCity", "MailingPostalCode", "Birthdate", "Industry", "Account.Name"],
    ["0035g01", "Marisol", "Quintero", "marisol.q@brightmail.com", "(617) 555-2398", "77 Harbor View Drive", "Boston", "02110", "1982-07-19", "Retail", "Acme Retail"],
    ["0035g02", "Devon", "Achterberg", "devon.a@corpmail.net", "312-555-7741", "1200 Lakeshore Blvd Apt 4B", "Chicago", "60611-2204", "11/03/1975", "Finance", "Northwind Bank"],
])
cases.append(("Customer data (Salesforce)", "customers_salesforce.csv",
              ["Marisol", "Quintero", "marisol.q@brightmail.com", "(617) 555-2398", "77 Harbor View Drive", "02110", "1982-07-19",
               "Devon", "Achterberg", "devon.a@corpmail.net", "312-555-7741", "1200 Lakeshore Blvd Apt 4B", "60611-2204", "11/03/1975"],
              ["0035g01", "Retail", "Boston", "Acme Retail", "Finance"]))

# 2 HR data (Workday worker export)
write_csv("hr_workday.csv", [
    ["Worker_ID", "Legal_Name", "Preferred_Name", "Date_of_Birth", "National_ID", "Home_Address", "Personal_Email", "Ethnicity", "Gender", "Veteran_Status", "Disability_Status", "Job_Profile", "Supervisory_Org", "Hire_Date", "Emergency_Contact"],
    ["W-204471", "Tobias Rennick", "Toby", "04/22/1988", "345-67-8901", "9 Birch Hollow Lane", "trennick88@gmail.com", "Hispanic or Latino", "Male", "Protected Veteran", "Yes", "ServiceNow Developer", "IT Platform", "2021-06-01", "Ellen Rennick"],
    ["W-204472", "Anjali Merchant", "Anjali", "1993-12-05", "456-78-9012", "310 Quarry Road Unit 2", "anjali.m@yahoo.com", "Asian", "Female", "Not a Veteran", "No", "Business Analyst", "Finance Ops", "2023-01-09", "Raj Merchant"],
])
cases.append(("HR data (Workday)", "hr_workday.csv",
              ["Tobias Rennick", "Toby", "04/22/1988", "345-67-8901", "9 Birch Hollow Lane", "trennick88@gmail.com", "Hispanic or Latino",
               "Protected Veteran", "Ellen Rennick", "Anjali Merchant", "1993-12-05", "456-78-9012", "310 Quarry Road Unit 2", "anjali.m@yahoo.com", "Raj Merchant", "W-204471"],
              ["ServiceNow Developer", "IT Platform", "Business Analyst", "Finance Ops", "2021-06-01"]))

# 3 Payroll data (Excel)
import openpyxl
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Payroll"
ws.append(["Employee_ID", "Employee_Name", "SSN", "Base_Pay", "Bonus", "Bank_Name", "Routing_Number", "Account_Number", "Pay_Period", "Department", "Gross"])
ws.append(["E10045", "Claudia Ferreira", "567-89-0123", 98500, 5000, "First Harbor Bank", "021000021", "4471209938", "2026-12-15", "Engineering", "=D2+E2"])
ws.append(["E10046", "Marcus Bellweather", "678-90-1234", 74250, 2500, "Union Valley CU", "011000138", "889120004571", "2026-12-15", "Support", "=D3+E3"])
wb.save(W / "payroll.xlsx")
cases.append(("Payroll data (Excel)", "payroll.xlsx",
              ["E10045", "Claudia Ferreira", "567-89-0123", "98500", "021000021", "4471209938", "Marcus Bellweather", "678-90-1234", "74250", "889120004571", "011000138"],
              ["Engineering", "Support", "=D2+E2", "2026-12-15", "First Harbor Bank"]))

# 4 Credit card / bank data in free text (support ticket / email)
(W / "card_bank_email.txt").write_text("""Subject: Refund request
Hi team, my name is Gabriel Okonjo. Please refund to my Visa 4532 0151 1283 0366 (exp 08/28, CVV 731)
or to my Mastercard 5425-2334-3010-9903. If cards fail, use direct deposit:
Routing number: 026009593  Account number: 3301874456
You can reach me at gabriel.okonjo@outlook.com or 646.555.3021.
Amex on file: 3714 496353 98431. Order number ORD-88213 for $249.99.
""")
cases.append(("Credit card / bank (free text)", "card_bank_email.txt",
              ["Gabriel Okonjo", "4532 0151 1283 0366", "5425-2334-3010-9903", "026009593", "3301874456",
               "gabriel.okonjo@outlook.com", "646.555.3021", "3714 496353 98431", "CVV 731", "08/28"],
              ["ORD-88213", "$249.99", "Refund request"]))

# 5 HIPAA / PHI (patient record JSON)
(W / "patient_phi.json").write_text(json.dumps({"patients": [
    {"patient_name": "Lorraine Vasquez", "mrn": "MRN-00482917", "dob": "1961-02-14", "ssn": "789-01-2345",
     "address": "45 Elmwood Terrace", "phone": "(860) 555-8890", "email": "lvasquez61@aol.com",
     "insurance_member_id": "XKH448120937", "diagnosis": "Type 2 diabetes mellitus", "medications": "Metformin 500mg",
     "icd10": "E11.9", "allergies": "Penicillin", "visit_type": "Follow-up", "clinic": "Riverside Family Practice"},
]}, indent=2))
cases.append(("HIPAA / PHI (patient JSON)", "patient_phi.json",
              ["Lorraine Vasquez", "MRN-00482917", "1961-02-14", "789-01-2345", "45 Elmwood Terrace", "(860) 555-8890",
               "lvasquez61@aol.com", "XKH448120937", "Type 2 diabetes mellitus", "Metformin 500mg", "E11.9", "Penicillin"],
              ["Follow-up", "Riverside Family Practice"]))

# 6 ServiceNow incident export (JSON with reference fields + free text)
(W / "servicenow_incidents.json").write_text(json.dumps({"result": [
    {"number": "INC0045512", "short_description": "Payroll portal locked for Priscilla Naidoo",
     "description": "User Priscilla Naidoo (employee id: 88231) cannot log in. Callback 704-555-6612. Home IP 73.162.45.201",
     "caller_id": {"display_value": "Priscilla Naidoo", "link": "https://dev.service-now.com/api/now/table/sys_user/abc"},
     "caller_id.email": "pnaidoo@contoso.com", "u_ssn_last4": "6612", "assignment_group": {"display_value": "HR Service Desk"},
     "state": "2", "priority": "3"}]}, indent=2))
cases.append(("ServiceNow incidents (JSON)", "servicenow_incidents.json",
              ["Priscilla Naidoo", "88231", "704-555-6612", "73.162.45.201", "pnaidoo@contoso.com"],
              ["INC0045512", "HR Service Desk", "Payroll portal locked for", "https://dev.service-now.com"]))

# 7 Key-personnel resume for an RFQ (Word)
import docx
d = docx.Document()
d.add_heading("Key Personnel Resume", 1)
d.add_paragraph("Name: Harold Whitcombe")
d.add_paragraph("DOB: 09/30/1979   SSN: 890-12-3456")
d.add_paragraph("Home address: 18 Cedar Ridge Court, Hartford CT")
d.add_paragraph("Personal email: hwhitcombe@gmail.com  Cell: (959) 555-4410")
d.add_paragraph("Clearance: Active Secret. Certifications: ServiceNow CTA, CSA, CAD.")
d.add_paragraph("Harold Whitcombe led the CMDB modernization for a federal agency.")
t = d.add_table(rows=2, cols=2)
t.cell(0, 0).text = "Passport No: X44820193"; t.cell(0, 1).text = "Driver's License: 228193004"
t.cell(1, 0).text = "Bank account: 7711290043"; t.cell(1, 1).text = "Years of experience: 15"
d.save(W / "resume_rfq.docx")
cases.append(("RFQ key-personnel resume (Word)", "resume_rfq.docx",
              ["Harold Whitcombe", "09/30/1979", "890-12-3456", "18 Cedar Ridge Court", "hwhitcombe@gmail.com",
               "(959) 555-4410", "X44820193", "228193004", "7711290043"],
              ["Active Secret", "ServiceNow CTA", "CMDB modernization", "Years of experience: 15", "Hartford CT"]))


# ---------------------------------------------------------------- helpers
def read_any(p):
    p = Path(p)
    if p.suffix == ".docx":
        dd = docx.Document(str(p))
        parts = [x.text for x in dd.paragraphs] + [c.text for tb in dd.tables for r in tb.rows for c in r.cells]
        return "\n".join(parts)
    if p.suffix == ".xlsx":
        wbk = openpyxl.load_workbook(str(p))
        return "\n".join(str(c.value) for s in wbk.worksheets for r in s.iter_rows() for c in r if c.value is not None)
    return p.read_text()


def run(*args):
    r = subprocess.run([sys.executable, S, *args], cwd=W, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr)
    return r.stdout


results = []
for title, fname, secret, keep in cases:
    stem, ext = Path(fname).stem, Path(fname).suffix
    for mode in ("placeholder", "fake"):
        for f in W.glob(f"{stem}.*"):
            if f.name != fname and "PREVIEW" not in f.name:
                f.unlink()
        out = run("scrub", fname, *(["--fake"] if mode == "fake" else []))
        scrubbed = read_any(W / f"{stem}.scrubbed{ext}")
        leaks = [v for v in secret if v.lower() in scrubbed.lower()]
        lost = [v for v in keep if v.lower() not in scrubbed.lower()]
        run("restore", f"{stem}.scrubbed{ext}", "--key", f"{stem}.pii-key.json")
        restored = read_any(W / f"{stem}.scrubbed.restored{ext}")
        orig = read_any(W / fname)
        roundtrip = restored == orig if ext != ".json" else json.loads(restored) == json.loads(orig)
        summary = " | ".join(l.strip() for l in out.splitlines()[1:5] if l.strip().startswith(("SPII", "PHI", "PII")))
        results.append(dict(case=title, mode=mode, leaks=leaks, lost=lost, roundtrip=roundtrip, summary=summary,
                            file=f"{stem}.scrubbed{ext}"))
        if mode == "fake":
            (W / f"{stem}.FAKE_PREVIEW.txt").write_text(scrubbed)
        else:
            (W / f"{stem}.PLACEHOLDER_PREVIEW.txt").write_text(scrubbed)

json.dump(results, open(W / "results.json", "w"), indent=2)
for r in results:
    status = "PASS" if not r["leaks"] and not r["lost"] and r["roundtrip"] else "FAIL"
    print(f"{status}  {r['case']:<34} {r['mode']:<11} leaks={r['leaks'] or 0}  lost={r['lost'] or 0}  restore={'ok' if r['roundtrip'] else 'MISMATCH'}")
    print(f"      found: {r['summary']}")
