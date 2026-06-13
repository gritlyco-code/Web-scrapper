import unittest

from src.sarkari_scraper import parse_homepage_links, parse_job_page


class SarkariScraperTests(unittest.TestCase):
    def test_parse_homepage_links_filters_non_jobs(self):
        html = """
        <a href="https://www.sarkariresult.com/2026/example-job/">Example Recruitment Online Form</a>
        <a href="https://www.sarkariresult.com/result/example-result/">Example Result</a>
        """

        self.assertEqual(
            parse_homepage_links(html),
            [("Example Recruitment Online Form", "https://www.sarkariresult.com/2026/example-job/")],
        )

    def test_parse_job_page_extracts_core_fields(self):
        html = """
        <html><body>
          <h1>Example Board Clerk Recruitment 2026</h1>
          Organization: Example Board
          Post Date: 01 June 2026
          Last Date: 30 June 2026
          Application Fee General / OBC : 500 SC / ST : 250 Age Limit Minimum Age : 18 Years Maximum Age : 30 Years
          <a href="https://apply.example.gov/form">Apply Online</a>
        </body></html>
        """

        job = parse_job_page("fallback", "https://www.sarkariresult.com/example/", html)

        self.assertEqual(job.job_title, "Example Board Clerk Recruitment 2026")
        self.assertEqual(job.organization_name, "Example Board")
        self.assertEqual(job.apply_link, "https://apply.example.gov/form")
        self.assertEqual(job.minimum_age, "18 Years")
        self.assertEqual(job.maximum_age, "30 Years")
        self.assertIn("General / OBC", job.application_fee)


if __name__ == "__main__":
    unittest.main()
