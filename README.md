# Invoice IQ
*Intelligent invoice verification, simplified.*

Invoice IQ is an AI-powered invoice processing system that automates document extraction, purchase order verification and exception detection. It supports individual and batch invoice processing with explainable decisions and an interactive analytics dashboard.

## Sample Dataset

The dataset consists of 17 synthetic invoices across 15 distinct suppliers, featuring varied document layouts, billing structures and scanned documents to simulate real-world invoice submissions.

## Edge Cases Covered

- Duplicate invoice submission
- Overbilling against purchase orders
- Cumulative overbilling across split invoices
- Missing critical information
- Vendor mismatch
- Unknown purchase order
- Scanned invoice requiring manual verification

## Key Features

- AI-powered extraction using Google Gemini
- Individual PDF and batch ZIP processing
- Automated purchase order and balance verification
- Explainable approval, rejection and review recommendations
- Interactive analytics and historical audit records
- Individual decision inspection and CSV report exports

## Technology Stack

- **Python:** Processing and business validation logic
- **Google Gemini:** Multimodal document understanding
- **PyMuPDF:** Independent PDF text verification
- **SQLite:** Processing history and duplicate detection
- **Streamlit:** Interactive interface and cloud deployment

## Live Application

[Launch Invoice IQ](https://invoiceiq-siddharth.streamlit.app/)

*The system uses simulated procurement records and provides verification recommendations rather than payment authorization.*