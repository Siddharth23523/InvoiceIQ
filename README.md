# InvoiceIQ — beginner starter

A working Python decision engine with a Streamlit interface. Synthetic records only. No payments are initiated.

## Run locally
Install Python 3.11 or 3.12. Open a terminal in this extracted folder.

Windows: `py -m pip install -r requirements.txt` then `py -m streamlit run app.py`.
Mac/Linux: `python3 -m pip install -r requirements.txt` then `python3 -m streamlit run app.py`.
Open the local URL printed in the terminal.

## Demo sequence (fresh database)
Select 01_happy.pdf and process: Approved. Process it again: Rejected duplicate.
Select 02_overbill.pdf: Needs review.
Select 03_partial_a.pdf: Approved (60,000 against 100,000 PO).
Select 04_partial_b.pdf: Needs review (45,000 exceeds remaining 40,000).
Select 05_missing.pdf: Needs review (missing invoice number).
To reset demo, stop app and delete runs.db. This erases demo history; do not use on production data.

## Design decisions and limitations
- PDF text extraction uses PyMuPDF and labeled-field patterns, not AI or OCR. Scans and unfamiliar formats go to review. No API key needed. Date must be YYYY-MM-DD and currency INR.
- Vendor and currency must match the synthetic PO. Duplicate key is vendor + invoice number among approved runs. Partial invoices allowed; no overbilling tolerance. SQLite transaction protects the balance check and write.
- Approval means recommendation only, not payment. No tax/line item reconciliation, goods receipt verification or real ERP integration yet.
- History persists locally in SQLite. Cloud hosting may reset local storage; public app needs access controls and durable storage before real use.
- Six core engine runs were tested successfully. Streamlit UI was not executed in the build environment; verify locally before submission.

## Suggested next steps
Add AI/OCR extraction with structured output and evidence, test additional invoice layouts, deploy and verify the public URL, record your own demo. Never upload real confidential invoices to the public demo.
