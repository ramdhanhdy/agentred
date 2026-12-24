"""Jobicy remote job board collector.

Uses the free Jobicy REST API (no auth required).
API docs: https://jobicy.com/api/v2/remote-jobs
"""

from __future__ import annotations

import json
import urllib.request
from typing import Optional

from agentred.collect.base import BaseCollector, make_job_id
from agentred.schemas import BudgetType, JobPost, Source

JOBICY_API = "https://jobicy.com/api/v2/remote-jobs"


class JobicyCollector(BaseCollector):
    """Collect job posts from Jobicy remote job board."""

    source_name = "jobicy"

    def __init__(self, count: int = 100):
        self.count = min(count, 100)  # API caps at 100

    def _fetch(self) -> list[dict]:
        """Fetch jobs from Jobicy API."""
        url = f"{JOBICY_API}?count={self.count}"
        req = urllib.request.Request(
            url, headers={"User-Agent": "AgentRed/0.1"}
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
                return data.get("jobs", [])
        except Exception as e:
            print(f"  Jobicy error: {e}", flush=True)
            return []

    def _parse_job(self, job: dict) -> JobPost | None:
        """Parse a Jobicy job dict into a JobPost."""
        raw_id = str(job.get("id", job.get("jobSlug", "")))
        if not raw_id:
            return None

        title = job.get("jobTitle", job.get("title", "Untitled"))
        url = job.get("url", job.get("jobUrl", ""))

        # Build description
        description = job.get("jobExcerpt", "") or job.get("description", "")
        if job.get("jobDescription"):
            description = f"{description}\n\n{job['jobDescription']}"[:3000]

        # Skills from tags
        skills = []
        tags = job.get("tags", [])
        if isinstance(tags, list):
            skills = [t if isinstance(t, str) else t.get("name", str(t)) for t in tags[:10]]

        # Company
        company = job.get("companyName", job.get("company", ""))

        # Salary (min, max or both may be present)
        salary_min = job.get("salaryMin")
        salary_max = job.get("salaryMax")
        currency = job.get("salaryCurrency") or ""
        period = job.get("salaryPeriod") or ""
        budget = ""
        budget_type = BudgetType.UNKNOWN
        if salary_min or salary_max:
            if salary_min and salary_max:
                amount = f"{salary_min}-{salary_max}"
            else:
                amount = f"from {salary_min}" if salary_min else f"up to {salary_max}"
            budget = f"{currency or 'currency not given:'} {amount}"
            if period:
                budget += f" ({period})"
                budget_type = BudgetType.HOURLY if period == "hourly" else BudgetType.SALARY

        # Industry as category
        industry = job.get("industry", "")
        if isinstance(industry, list):
            industry = ", ".join(industry[:3])

        return JobPost(
            job_id=make_job_id("jobicy", raw_id),
            title=title,
            url=url,
            source=Source.JOBICY,
            description=description,
            company=company,
            skills=skills,
            budget=budget,
            budget_type=budget_type,
            budget_min=float(salary_min) if salary_min else None,
            budget_max=float(salary_max) if salary_max else None,
            budget_currency=currency,
            category=industry,
        )

    def collect(self, **kwargs) -> list[JobPost]:
        """Collect job posts from Jobicy."""
        print(f"  Collecting from Jobicy (count={self.count})...", flush=True)
        jobs = self._fetch()
        posts = []
        for job_data in jobs:
            post = self._parse_job(job_data)
            if post:
                posts.append(post)
        print(f"    Parsed {len(posts)} job posts", flush=True)
        return self.dedup(posts)
