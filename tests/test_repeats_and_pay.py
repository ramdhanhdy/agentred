"""Repeated listings, mapper notes and pay currency."""

import json

from agentred.collect import HimalayasCollector, JobicyCollector, merge_copies
from agentred.map import build_mapper_prompt
from agentred.orchestrator import run_mapreduce
from agentred.reduce import build_reducer_prompt
from agentred.schemas import BudgetType, JobPost, MapResult, Source

TEXT = "We need builders who can use AI to automate real workflows. " * 5


def post(job_id, title="AI Engineer", company="Bjak", description=TEXT, **extra):
    return JobPost(
        job_id=job_id,
        title=title,
        url=f"https://example.com/{job_id}",
        source=Source.HIMALAYAS,
        company=company,
        description=description,
        **extra,
    )


class TestMergeCopies:
    def test_keeps_one_listing_and_all_locations(self):
        posts = [
            post("a", locations=["Germany"]),
            post("b", company=" BJAK ", locations=["Japan"]),
            post("c", description=TEXT.replace(" ", "\n"), locations=["Germany", "Sweden"]),
        ]
        [job] = merge_copies(posts)
        assert job.job_id == "a"
        assert job.copy_ids == ["b", "c"]
        assert job.locations == ["Germany", "Japan", "Sweden"]
        assert posts[0].copy_ids == [] and posts[0].locations == ["Germany"]

    def test_country_in_title(self):
        titles = ["LLM Engineer (Remote - Georgia)", "LLM Engineer (Remote - Czech Republic)"]
        assert len(merge_copies([post(t, title=t) for t in titles])) == 1

    def test_different_jobs_with_the_same_company_introduction(self):
        titles = ["Strategic Partner Director", "Research Staff, Voice AI Foundations"]
        assert len(merge_copies([post(t, title=t) for t in titles])) == 2

    def test_different_company_or_text(self):
        posts = [post("a"), post("b", company="Other"), post("c", description=TEXT + "Extra")]
        assert len(merge_copies(posts)) == 3

    def test_too_little_to_compare(self):
        posts = [post("a", company=""), post("b", company="")]
        posts += [post("c", description="Python"), post("d", description="Python")]
        assert len(merge_copies(posts)) == 4


def test_run_counts_a_repeated_job_once():
    prompts = []

    def llm(system, user):
        prompts.append(user)
        return json.dumps({"demand_signals": [], "processing_notes": "two posts look alike"})

    _, report = run_mapreduce([post("aaa"), post("bbb"), post("ccc", company="Other")], llm)
    assert report.total_posts_collected == 3
    assert report.total_posts_after_dedup == 2
    assert "bbb" not in prompts[0]
    assert "two posts look alike" in prompts[-1]


def test_reducer_receives_mapper_notes():
    prompt = build_reducer_prompt(
        [MapResult(batch_id="batch-005", processing_notes="Duplicate job posts detected")], 59
    )
    assert "batch-005" in prompt and "Duplicate job posts detected" in prompt


class TestHimalayasPay:
    def parse(self, **job):
        return HimalayasCollector()._parse_job({"guid": "1", "title": "Engineer", **job})

    def test_keeps_currency_and_period(self):
        job = self.parse(
            minSalary=3300, maxSalary=4500, currency="EUR", salaryPeriod="monthly",
            locationRestrictions=["Lithuania"],
        )
        assert job.budget == "EUR 3300-4500 (monthly)"
        assert job.budget_currency == "EUR"
        assert job.budget_type == BudgetType.SALARY
        assert job.locations == ["Lithuania"]
        assert "EUR 3300-4500 (monthly)" in build_mapper_prompt([job], "batch-001")

    def test_does_not_assume_dollars(self):
        job = self.parse(minSalary=10, maxSalary=20, salaryPeriod="hourly")
        assert "$" not in job.budget and "USD" not in job.budget
        assert job.budget_type == BudgetType.HOURLY

    def test_no_pay(self):
        job = self.parse(currency="USD", salaryPeriod="annual")
        assert job.budget == "" and job.budget_type == BudgetType.UNKNOWN


class TestJobicyPay:
    def parse(self, **job):
        return JobicyCollector()._parse_job({"id": 1, "jobTitle": "Engineer", **job})

    def test_range(self):
        job = self.parse(
            salaryMin=240000, salaryMax=265000, salaryCurrency="USD", salaryPeriod="yearly"
        )
        assert job.budget == "USD 240000-265000 (yearly)"
        assert (job.budget_min, job.budget_max, job.budget_currency) == (240000, 265000, "USD")
        assert job.budget_type == BudgetType.SALARY

    def test_only_a_minimum(self):
        job = self.parse(salaryMin=50, salaryCurrency="EUR", salaryPeriod="hourly")
        assert job.budget == "EUR from 50 (hourly)"
        assert job.budget_max is None
        assert job.budget_type == BudgetType.HOURLY

    def test_no_pay(self):
        job = self.parse()
        assert job.budget == "" and job.budget_type == BudgetType.UNKNOWN
