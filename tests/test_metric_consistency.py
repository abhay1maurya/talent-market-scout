import pytest
from pydantic import ValidationError

from analysis.market_analyzer import analyze_market
from analysis.salary_analyzer import analyze_salaries
from analysis.skills_analyzer import analyze_skills
from report.report_generator import generate_report


def test_analyzer_metrics_use_their_documented_denominators():
    direct_jobs = [
        {
            "job_id": "direct-1",
            "title": "Data Analyst",
            "company": "One",
            "description": "Python and SQL",
            "salary_min": 100,
            "salary_max": 200,
            "currency": "INR",
            "pay_period": "annual",
        },
        {
            "job_id": "direct-2",
            "title": "Data Analyst",
            "company": "Two",
            "description": "Python",
            "salary": 300,
            "pay_period": "annual",
        },
    ]
    adjacent_jobs = [{
        "job_id": "adjacent-1",
        "title": "Reporting Analyst",
        "company": "Three",
        "description": "SQL",
    }]
    raw_jobs = [*direct_jobs, *adjacent_jobs, direct_jobs[0].copy()]

    market = analyze_market(raw_jobs, direct_jobs, adjacent_jobs)
    salary = analyze_salaries(direct_jobs + adjacent_jobs)
    skills = analyze_skills(direct_jobs, adjacent_jobs)

    assert market["counts"]["retrieved"] >= market["counts"]["unique"]
    assert market["counts"]["unique"] == (
        market["counts"]["direct"]
        + market["counts"]["adjacent"]
        + market["counts"]["excluded"]
    )
    assert market["relevance_distribution"]["direct"]["percentage"] == 66.67
    assert market["relevance_distribution"]["adjacent"]["percentage"] == 33.33

    for group_name, expected_count in (("direct", 2), ("adjacent", 1), ("overall", 3)):
        group = skills[group_name]
        assert group["denominator"] == expected_count
        for skill in group["skills"]:
            assert skill["posting_count"] <= expected_count
            assert skill["frequency_percentage"] == round(
                skill["posting_count"] / expected_count * 100,
                2,
            )

    assert salary["total_postings"] == 3
    assert salary["disclosed_salary_count"] == 2
    assert salary["valid_salary_amount_count"] == 2
    assert salary["usable_salary_count"] == 1
    assert salary["excluded_salary_count"] == 1
    assert salary["salary_disclosure_percentage"] == round(2 / 3 * 100, 2)


def test_empty_and_failed_runs_keep_undefined_metrics_unavailable():
    market = analyze_market([], [], [])
    salary = analyze_salaries([])
    skills = analyze_skills([], [])
    report = generate_report(
        market,
        salary,
        skills,
        {
            "original_request": "Synthetic failed search.",
            "errors": ["Adzuna request timed out."],
        },
    )

    assert market["relevance_distribution"]["direct"]["percentage"] is None
    assert salary["salary_disclosure_percentage"] is None
    assert all(not skills[group]["skills"] for group in (
        "direct",
        "adjacent",
        "overall",
    ))
    assert report.salary_analysis.salary_disclosure_percentage is None
    assert report.run_notes.errors == ["Adzuna request timed out."]
    assert report.market_overview.unique_postings == 0


def test_report_rejects_skill_frequency_with_wrong_denominator():
    direct_jobs = [{
        "job_id": "1",
        "title": "Data Analyst",
        "company": "One",
        "description": "Python",
    }]
    skills = analyze_skills(direct_jobs, [])
    skills["direct"]["skills"][0]["frequency_percentage"] = 99.0

    with pytest.raises(ValidationError, match="Skill frequency must use"):
        generate_report(
            analyze_market(direct_jobs, direct_jobs, []),
            analyze_salaries(direct_jobs),
            skills,
        )
