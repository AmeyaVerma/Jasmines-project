# CreatorHub

CreatorHub is a web app for content creators to manage their brand collaborations in one place.
Made as my final year B.Sc. IT project (KC College, 2026-27).

What it does:

- **Campaigns** - add every brand deal with the fee, deliverables, platform, posting date and status (Pitched, Negotiating, Confirmed, In Progress, Posted, Paid)
- **Scripts** - write scripts for a campaign, paste the brand's feedback, and go back to older versions if the brand changes their mind
- **Deadlines** - script, shoot, draft and posting dates, grouped into overdue / today / this week / later
- **Moodboards** - upload reference images and add colours, notes and links for each campaign
- **Invoice generator** - fill in your details and the brand's, add line items and GST, and download the invoice as a PDF

## Tech used

Python (Flask), SQLite, HTML, CSS, JavaScript, ReportLab (for the PDF invoice)

## How to run it

You need Python 3.10 or newer.

```bash
git clone <repo link>
cd creatorhub
python -m venv venv
venv\Scripts\activate        # on Windows
# source venv/bin/activate   # on Mac / Linux
pip install -r requirements.txt
python seed.py               # optional, adds a demo account with sample data
python app.py
```

Then open http://127.0.0.1:5000 in the browser.

Demo login (after running seed.py): `demo@creatorhub.in` / `demo1234`

To run the tests:

```bash
python -m pytest
```

## Screenshots

Dashboard
![Dashboard](docs/screenshots/dashboard.png)

Campaign page
![Campaign](docs/screenshots/campaign.png)

Script editor
![Script editor](docs/screenshots/script_editor.png)

Moodboard
![Moodboard](docs/screenshots/moodboard.png)

New invoice
![Invoice form](docs/screenshots/invoice_form.png)

Downloaded PDF
![Invoice PDF](docs/screenshots/invoice_pdf.png)

## Folder structure

```
app.py            all the routes
db.py             database connection and small query helpers
schema.sql        tables
helpers.py        money formatting, amount in words, date helpers
invoice_pdf.py    builds the invoice PDF with ReportLab
seed.py           demo data
templates/        HTML pages (Jinja)
static/           CSS and JS
tests/            pytest tests
```

## Author

Jasmine Airy, T.Y. B.Sc. IT, Kishinchand Chellaram College, Mumbai
Guide: Dr. Pragati Thawani
