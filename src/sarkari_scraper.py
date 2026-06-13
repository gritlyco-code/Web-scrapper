#!/usr/bin/env python3
"""Scrape latest job posts from sarkariresult.com and export to CSV or Google Sheets."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin

from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

BASE_URL = "https://www.sarkariresult.com/"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
    )
}
FIELDNAMES = [
    "job_title",
    "organization_name",
    "apply_link",
    "minimum_age",
    "maximum_age",
    "application_fee",
    "post_date",
    "last_date",
    "source_url",
]


class LinkTextParser(HTMLParser):
    """Small HTML parser that collects page text, headings, and links."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self._current_href: str | None = None
        self._current_text: list[str] = []
        self.text_parts: list[str] = []
        self.headings: list[str] = []
        self._heading_tag: str | None = None
        self._heading_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        if tag == "a" and attrs_dict.get("href"):
            self._current_href = attrs_dict["href"]
            self._current_text = []
        if tag in {"h1", "h2"}:
            self._heading_tag = tag
            self._heading_text = []

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)
        if self._current_href is not None:
            self._current_text.append(data)
        if self._heading_tag is not None:
            self._heading_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._current_href is not None:
            self.links.append({"href": self._current_href, "text": clean_text(" ".join(self._current_text))})
            self._current_href = None
            self._current_text = []
        if tag == self._heading_tag:
            heading = clean_text(" ".join(self._heading_text))
            if heading:
                self.headings.append(heading)
            self._heading_tag = None
            self._heading_text = []

    @property
    def page_text(self) -> str:
        return clean_text(" ".join(self.text_parts))


def parse_html(html: str) -> LinkTextParser:
    parser = LinkTextParser()
    parser.feed(html)
    return parser


@dataclass
class JobPost:
    job_title: str
    organization_name: str
    apply_link: str
    minimum_age: str
    maximum_age: str
    application_fee: str
    post_date: str
    last_date: str
    source_url: str


def fetch_html(url: str, timeout: int = 30) -> str:
    request = Request(url, headers=HEADERS)
    with urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" :-\t\n\r")


def parse_homepage_links(html: str, base_url: str = BASE_URL) -> list[tuple[str, str]]:
    """Return likely latest-job detail page links from the Sarkari Result homepage."""
    parser = parse_html(html)
    links: list[tuple[str, str]] = []
    seen: set[str] = set()

    for anchor in parser.links:
        title = clean_text(anchor["text"])
        href = urljoin(base_url, anchor["href"])
        if not title or href in seen:
            continue
        if not href.startswith(base_url):
            continue
        lowered = href.lower()
        if any(skip in lowered for skip in ("answerkey", "answer-key", "admitcard", "admit-card", "/result/")):
            continue
        seen.add(href)
        links.append((title, href))
    return links


def first_match(patterns: Iterable[str], text: str, default: str = "") -> str:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return clean_text(match.group(1))
    return default


def extract_labeled_value(text: str, labels: Iterable[str]) -> str:
    escaped = "|".join(re.escape(label) for label in labels)
    pattern = rf"(?:{escaped})\s*[:\-]?\s*(.+?)(?=\s{{2,}}| Post Date| Last Date| Application Fee| Age Limit| Important Dates| Vacancy Details|$)"
    return first_match([pattern], text)


def parse_age(text: str) -> tuple[str, str]:
    minimum = first_match([
        r"Minimum Age\s*[:\-]?\s*(\d+\s*Years?)",
        r"Min(?:imum)?\.?\s*Age\s*[:\-]?\s*(\d+\s*Years?)",
    ], text)
    maximum = first_match([
        r"Maximum Age\s*[:\-]?\s*(\d+\s*Years?)",
        r"Max(?:imum)?\.?\s*Age\s*[:\-]?\s*(\d+\s*Years?)",
    ], text)
    return minimum, maximum


def parse_application_fee(text: str) -> str:
    fee_section = first_match([
        r"Application Fee\s*(.+?)(?=\s*Age Limit|\s*Important Dates|\s*Payment Mode|\s*Vacancy Details|$)",
        r"Application Fees\s*(.+?)(?=\s*Age Limit|\s*Important Dates|\s*Payment Mode|\s*Vacancy Details|$)",
    ], text)
    return fee_section[:500] if fee_section else ""


def find_apply_link(parser: LinkTextParser, source_url: str) -> str:
    apply_keywords = ("apply online", "registration", "online form", "candidate login")
    for anchor in parser.links:
        label = clean_text(anchor["text"]).lower()
        if any(keyword in label for keyword in apply_keywords):
            return urljoin(source_url, anchor["href"])
    return source_url


def infer_organization(title: str, text: str) -> str:
    org = extract_labeled_value(text, ["Organization", "Recruitment Organization", "Department"])
    if org:
        return org
    separators = [" Recruitment", " Online", " Various", " Vacancy", " Form"]
    for sep in separators:
        if sep in title:
            return clean_text(title.split(sep, 1)[0])
    return ""


def parse_job_page(source_title: str, source_url: str, html: str) -> JobPost:
    parser = parse_html(html)
    page_text = parser.page_text
    job_title = parser.headings[0] if parser.headings else source_title

    minimum_age, maximum_age = parse_age(page_text)
    return JobPost(
        job_title=job_title,
        organization_name=infer_organization(job_title, page_text),
        apply_link=find_apply_link(parser, source_url),
        minimum_age=minimum_age,
        maximum_age=maximum_age,
        application_fee=parse_application_fee(page_text),
        post_date=extract_labeled_value(page_text, ["Post Date", "Date of Post"]),
        last_date=extract_labeled_value(page_text, ["Last Date", "Last Date for Apply Online"]),
        source_url=source_url,
    )


def scrape_jobs(limit: int) -> list[JobPost]:
    links = parse_homepage_links(fetch_html(BASE_URL))[:limit]
    jobs: list[JobPost] = []
    for title, url in links:
        try:
            jobs.append(parse_job_page(title, url, fetch_html(url)))
        except (HTTPError, URLError, TimeoutError) as exc:
            print(f"Skipping {url}: {exc}", file=sys.stderr)
    return jobs


def write_csv(jobs: Iterable[JobPost], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        for job in jobs:
            writer.writerow(asdict(job))


def write_google_sheet(jobs: Iterable[JobPost], spreadsheet_id: str, worksheet_name: str, credentials_path: Path) -> None:
    import gspread
    from google.oauth2.service_account import Credentials

    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    credentials = Credentials.from_service_account_file(credentials_path, scopes=scopes)
    client = gspread.authorize(credentials)
    spreadsheet = client.open_by_key(spreadsheet_id)
    try:
        worksheet = spreadsheet.worksheet(worksheet_name)
    except gspread.WorksheetNotFound:
        worksheet = spreadsheet.add_worksheet(title=worksheet_name, rows=1000, cols=len(FIELDNAMES))

    rows = [FIELDNAMES] + [[asdict(job)[field] for field in FIELDNAMES] for job in jobs]
    worksheet.clear()
    worksheet.update(rows, value_input_option="USER_ENTERED")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Scrape Sarkari Result jobs into CSV or Google Sheets.")
    parser.add_argument("--limit", type=int, default=10, help="Maximum job detail pages to scrape.")
    parser.add_argument("--csv", type=Path, default=Path("output/jobs.csv"), help="CSV output path.")
    parser.add_argument("--sheet-id", help="Google Sheets spreadsheet ID for your master sheet.")
    parser.add_argument("--worksheet", default="Jobs", help="Worksheet/tab name to update.")
    parser.add_argument("--credentials", type=Path, default=Path("service_account.json"), help="Google service account JSON path.")
    parser.add_argument("--json", action="store_true", help="Print scraped rows as JSON.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    jobs = scrape_jobs(args.limit)
    write_csv(jobs, args.csv)
    if args.sheet_id:
        write_google_sheet(jobs, args.sheet_id, args.worksheet, args.credentials)
    if args.json:
        print(json.dumps([asdict(job) for job in jobs], indent=2, ensure_ascii=False))
    print(f"Saved {len(jobs)} job rows to {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
