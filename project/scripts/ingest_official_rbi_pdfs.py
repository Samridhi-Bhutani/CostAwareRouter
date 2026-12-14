"""
ingest_official_rbi_pdfs.py
Extracts unedited text from official RBI PDF documents using pypdf,
cleans letterhead font artifacts, writes .txt files to local_documents/rbi_kb/,
and updates manifest.json with official titles, dates, and RBI portal URLs.

Usage:
    python scripts/ingest_official_rbi_pdfs.py [SOURCE_DIR]
If SOURCE_DIR is omitted, looks in os.environ.get('RBI_PDF_DIR') or local_documents/input_pdfs or local_documents/rbi_kb.
"""

import os
import sys
import shutil
import json
import re
import pypdf

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB_DIR = os.path.join(BASE_DIR, "local_documents", "rbi_kb")
DEFAULT_SOURCE_DIR = os.path.join(BASE_DIR, "local_documents", "input_pdfs")

# Registry of known official RBI document metadata (exactly 18 canonical documents)
KNOWN_DOC_METADATA = {
    "MonetaryPolicyStatement_2024.pdf": {
        "title": "Monetary Policy Statement, 2024-25 Resolution of the Monetary Policy Committee December 4 to 6, 2024",
        "date": "2024-12-06",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59244"
    },
    "RBI_Governors_Statement_Dec2024.pdf": {
        "title": "Governor’s Statement: December 6, 2024",
        "date": "2024-12-06",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59246"
    },
    "RBI_Statement_Developmental_Regulatory_Policies_Dec2024.pdf": {
        "title": "Statement on Developmental and Regulatory Policies - December 6, 2024",
        "date": "2024-12-06",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59245"
    },
    "Finance_Stability_report_2024.pdf": {
        "title": "RBI Releases the Financial Stability Report, December 2024",
        "date": "2024-12-30",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59409"
    },
    "RBI_Financial_Stability_Report_Dec2024.pdf": {
        "title": "RBI Financial Stability Report (Dec 2024) - Overview & Financial Institutions Soundness and Resilience",
        "date": "2024-12-30",
        "url": "https://www.rbi.org.in/Scripts/PublicationReportDetails.aspx?UrlPage=&ID=1283"
    },
    "SectoralDeploymentOfBankCredit_Nov2024.pdf": {
        "title": "Sectoral Deployment of Bank Credit – November 2024",
        "date": "2024-12-31",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59430"
    },
    "PrepaymentChargesOnLoans_2025.pdf": {
        "title": "Reserve Bank of India (Pre-payment Charges on Loans) Directions, 2025",
        "date": "2025-07-02",
        "url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12878&Mode=0"
    },
    "MasterDirections_2025.pdf": {
        "title": "Reserve Bank of India (Commercial Banks - Interest Rates on Advances) Directions, 2025",
        "date": "2025-11-28",
        "url": "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12952&Mode=0"
    },
    "LevyOfForeclosureCharges_2019.pdf": {
        "title": "Levy of Foreclosure Charges / Pre-payment Penalty on Floating Rate Term Loans (2019)",
        "date": "2019-08-02",
        "url": "https://www.rbi.org.in/scripts/NotificationUser.aspx?Id=11646&Mode=0"
    },
    "LendingDepositingRates_Mar2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – March 2024",
        "date": "2024-03-28",
        "url": "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=57590"
    },
    "LendingDepositingRates_Apr2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – April 2024",
        "date": "2024-04-30",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=57788"
    },
    "LendingDepositingRates_May2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – May 2024",
        "date": "2024-05-31",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=57956"
    },
    "LendingDepositingRates_Jun2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – June 2024",
        "date": "2024-06-28",
        "url": "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=58185"
    },
    "LendingDepositingRates_Jul2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – July 2024",
        "date": "2024-07-31",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=58404"
    },
    "LendingDepositingRates_Aug2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – August 2024",
        "date": "2024-08-30",
        "url": "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=58609"
    },
    "LendingDepositingRates_Sept2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – September 2024",
        "date": "2024-09-30",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=58790"
    },
    "LendingDepositingRates_Oct2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – October 2024",
        "date": "2024-10-31",
        "url": "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=59009"
    },
    "LendingDepositingRates_Dec2024.pdf": {
        "title": "Lending and Deposit Rates of Scheduled Commercial Banks – December 2024",
        "date": "2024-12-31",
        "url": "https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59426"
    }
}

def clean_extracted_text(text: str) -> str:
    """Removes font-rendering artifacts, page headers, and stray ? while keeping body text intact."""
    # 1. Strip browser print and PDF page headers: e.g. '...Page X of Y...'
    text = re.sub(r'(?m)^.*Page\s*\d+\s*of\s*\d+.*$\n?', '', text)

    # 2. Currency symbol before numbers: ?1.16 lakh -> ₹1.16 lakh, ?1 lakh -> ₹1 lakh, ?2 lakh -> ₹2 lakh
    text = re.sub(r'\?(\d+(?:\.\d+)?\s*(?:lakh|crore))', r'₹\1', text)

    # 3. Specific headings / known phrases with ?
    text = text.replace('Financial Stability Report ? December 2024', 'Financial Stability Report – December 2024')
    text = text.replace('Resilience ? Macro Stress Tests', 'Resilience – Macro Stress Tests')
    text = text.replace('?? Enhancement of Limit', '– Enhancement of Limit')

    # 4. Apostrophe in possessives/plurals before ?
    # e.g., RBI?s -> RBI's, India?s -> India's
    text = re.sub(r'(\b[A-Za-z]+)\?s\b', r"\1's", text)
    # e.g., banks? aggregate -> banks' aggregate, SCBs? balance -> SCBs' balance, borrowers? cohort -> borrowers' cohort
    text = re.sub(r'(\b(?:banks|SCBs|borrowers))\?(?=\s)', r"\1'", text)

    # 5. Paired quotes around phrases: ?medium? -> "medium", ?required stable funding? -> "required stable funding"
    text = re.sub(r'\?([A-Za-z0-9\- ]+)\?', r'"\1"', text)

    # 6. Isolated ? acting as dash between words, brackets, or quotes: ' ) ? a ' -> ' ) – a '
    text = re.sub(r'(?<=\S)\s+\?+\s+(?=\S)', ' – ', text)

    # 7. Leading and trailing quotes written as ?: ?Credit Loss... -> "Credit Loss..., Framework?, -> Framework",
    text = re.sub(r'(?<=[(\s,])\?([A-Za-z])', r'"\1', text)
    text = re.sub(r'([A-Za-z,\.])\?(?=[)\s,;.]|$)', r'\1"', text)

    # 8. Prepayment directions address / caution cleaning: strip postal address and email caution before RESERVE BANK OF INDIA
    if 'Pre-payment Charges on Loans' in text:
        m = re.search(r'(RESERVE\s*BANK\s*OF\s*INDIA[\s\S]*)', text, re.IGNORECASE)
        if m:
            text = m.group(1)

    # 9. Strip garbled Devanagari letterhead before Department of Regulation if present in MasterDirections
    idx = text.find('Department of Regulation')
    if idx != -1 and idx < 400:
        text = text[idx:]

    # 10. Strip bottom letterhead banner from press releases, strictly preserving footnotes and PR numbers
    banner_pattern = r'\n[^\n]*?PRESS RELEASE\s*\n\s*भारतीय[\s\S]*?(?:helpdoc@rbi\.org\.in|022\s*-\s*2266\s*0502)[^\n]*'
    text = re.sub(banner_pattern, '', text, flags=re.IGNORECASE)
    banner_pattern2 = r'\n\s*भारतीय\s*[\s\S]*?(?:helpdoc@rbi\.org\.in|022\s*-\s*2266\s*0502)[^\n]*'
    text = re.sub(banner_pattern2, '', text, flags=re.IGNORECASE)

    # 11. Strip any remaining Devanagari characters
    text = re.sub(r'[\u0900-\u097F]+', '', text)

    # 12. Remove replacement character \uFFFD
    text = text.replace('\uFFFD', '')

    # 13. Strip isolated trailing PRESS RELEASE banner artifact (without colon/number)
    text = re.sub(r'(?m)^\s*PRESS RELEASE\s*$', '', text)

    # 14. Minor formatting cleanup
    text = text.replace('Reser\nve Bank of India', 'Reserve Bank of India')
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

def process_pdf(pdf_path: str, kb_dir: str):
    fname = os.path.basename(pdf_path)
    base_name, _ = os.path.splitext(fname)
    dest_pdf = os.path.join(kb_dir, fname)
    dest_txt = os.path.join(kb_dir, f"{base_name}.txt")

    # Copy PDF to KB dir if not already there
    if os.path.abspath(pdf_path) != os.path.abspath(dest_pdf):
        shutil.copyfile(pdf_path, dest_pdf)

    # Extract text with pypdf
    reader = pypdf.PdfReader(pdf_path)
    raw_pages = [page.extract_text() or "" for page in reader.pages]
    raw_text = "\n\n".join(raw_pages)

    cleaned = clean_extracted_text(raw_text)

    with open(dest_txt, "w", encoding="utf-8") as f:
        f.write(cleaned)

    meta = KNOWN_DOC_METADATA.get(fname, {})
    print(f"[Ingested] {fname} -> {len(reader.pages)} pages, {len(cleaned)} chars saved to {dest_txt}")
    return {
        "filename": f"{base_name}.txt",
        "title": meta.get("title", base_name.replace("_", " ")),
        "date": meta.get("date", "2024-12-01"),
        "url": meta.get("url", "https://www.rbi.org.in")
    }

def main():
    source_dir = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("RBI_PDF_DIR", KB_DIR)
    if not os.path.exists(source_dir):
        source_dir = KB_DIR

    os.makedirs(KB_DIR, exist_ok=True)
    manifest_path = os.path.join(KB_DIR, "manifest.json")

    # Find all PDFs in source directory
    pdf_files = [f for f in os.listdir(source_dir) if f.lower().endswith(".pdf")]
    print(f"Found {len(pdf_files)} PDF file(s) in {source_dir}: {pdf_files}")

    manifest_map = {}
    for pdf in pdf_files:
        full_path = os.path.join(source_dir, pdf)
        entry = process_pdf(full_path, KB_DIR)
        manifest_map[entry["filename"]] = entry

    # Only retain entries where both the .txt and .pdf exist in KB_DIR
    valid_entries = []
    for entry in manifest_map.values():
        txt_path = os.path.join(KB_DIR, entry["filename"])
        pdf_name = os.path.splitext(entry["filename"])[0] + ".pdf"
        pdf_path = os.path.join(KB_DIR, pdf_name)
        if os.path.exists(txt_path) and os.path.exists(pdf_path):
            valid_entries.append(entry)

    # Sort entries deterministically by filename
    valid_entries.sort(key=lambda x: x["filename"])

    # Write updated manifest
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(valid_entries, f, indent=2)

    print(f"\nManifest updated successfully at {manifest_path} ({len(valid_entries)} total entries).")

if __name__ == "__main__":
    main()
