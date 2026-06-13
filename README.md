# Sarkari Result Job Scraper

This project scrapes job-posting details from [sarkariresult.com](https://www.sarkariresult.com/) and exports them to a CSV file or to a Google Sheets master sheet for your Instagram job-posting workflow.

## Data captured

The scraper creates these columns:

- `job_title`
- `organization_name`
- `apply_link`
- `minimum_age`
- `maximum_age`
- `application_fee`
- `post_date`
- `last_date`
- `source_url`

> Note: Sarkari Result pages do not all use identical HTML or labels, so some fields can be blank when a post does not publish that value in a predictable format.

## Setup

CSV export uses only the Python standard library. Create a virtual environment if you also want direct Google Sheets export:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Export to CSV

```bash
python src/sarkari_scraper.py --limit 10 --csv output/jobs.csv
```

The generated CSV can be imported into your master sheet manually.

## Export directly to Google Sheets

1. Create a Google Cloud service account.
2. Enable the Google Sheets API for that project.
3. Download the service account JSON key and save it as `service_account.json` in this repository.
4. Share your master spreadsheet with the service account email address.
5. Run:

```bash
python src/sarkari_scraper.py \
  --limit 10 \
  --sheet-id YOUR_SPREADSHEET_ID \
  --worksheet Jobs \
  --credentials service_account.json
```

The script still writes `output/jobs.csv` by default as a backup when it updates Google Sheets.

## Instagram workflow suggestion

Use the Google Sheet as the single source of truth for your Instagram page. After review, copy each row into your caption or design template. Because government job pages may change or get corrected, verify each scraped row before publishing.

## Legal and operational notes

- Respect the target site's terms and robots rules.
- Keep the scrape limit reasonable and avoid frequent automated runs.
- Treat scraped data as draft content; review the official notification and apply link before posting.
