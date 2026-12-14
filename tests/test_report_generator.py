import json

import pytest

from analysis.market_analyzer import analyze_market
from analysis.salary_analyzer import analyze_salaries
from analysis.skills_analyzer import analyze_skills
from pydantic import ValidationError
from report.report_generator import (
    generate_report,
    report_to_json,
    report_to_markdown,
)
from schemas.market_report import HiringOutlookStatus, MarketReport


def make_analyzer_outputs():
    direct_jobs = [
        {
            "job_id": "1",
            "title": "Data Analyst",
            "description": "Python, SQL, and Tableau.",
            "salary_min": 80000,
            "salary_max": 100000,
            "currency": "INR",
            "pay_period": "annual",
        },
        {
            "job_id": "2",
            "title": "Senior Data Analyst",
            "description": "Python and scikit-learn.",
            "salary_min": 100000,
            "salary_max": 120000,
            "currency": "INR",
            "pay_period": "annual",
        },
    ]
    adjacent_jobs = [{
        "job_id": "3",
        "title": "Reporting Analyst",
        "description": "Tableau and SQL.",
    }]
    all_jobs = direct_jobs + adjacent_jobs

    return (
        analyze_market(all_jobs, direct_jobs, adjacent_jobs),
        analyze_salaries(all_jobs),
        analyze_skills(direct_jobs, adjacent_jobs),
        {
            "original_request": (
                "Hire a data analyst in Bangalore, India."
            ),
            "role": "Data Analyst",
            "location": "Bangalore",
            "clarification_questions": ["Which city?"],
            "clarification_answers": {"location": "Bangalore"},
            "search_attempts": 2,
            "search_runs": [
                {
                    "attempt": 1,
                    "role_searched": "Data Analyst",
                    "location_searched": "Bangalore",
                    "api_total_matches": 20,
                    "retrieved_count": 2,
                    "new_unique_count": 2,
                    "error": None,
                },
                {
                    "attempt": 2,
                    "role_searched": "Business Analyst",
                    "location_searched": "Bangalore",
                    "api_total_matches": 10,
                    "retrieved_count": 1,
                    "new_unique_count": 1,
                    "error": None,
                },
            ],
            "raw_job_postings": all_jobs,
            "direct_job_postings": direct_jobs,
            "errors": [],
        },
    )


def test_generator_creates_valid_report_with_grounded_recommendations():
    market, salary, skills, context = make_analyzer_outputs()
    report = generate_report(market, salary, skills, context)

    assert isinstance(report, MarketReport)
    assert report.market_overview.unique_postings == 3
    assert report.salary_analysis.usable_salary_count == 2
    assert report.recommendations.salary_positioning is not None
    assert report.recommendations.skills_to_prioritize[0].recommendation == "Python"
    assert report.run_notes.search_attempts == 2
    assert report.run_notes.original_request == "Hire a data analyst in Bangalore, India."
    assert report.hiring_outlook.provisional is True
    assert report.hiring_outlook.confidence.value == "Low"


def test_missing_salary_statistics_are_reported_without_salary_positioning():
    market, _, skills, context = make_analyzer_outputs()
    salary = analyze_salaries([{"job_id": "1"}])

    report = generate_report(market, salary, skills, context)

    assert report.salary_analysis.median is None
    assert report.recommendations.salary_positioning is None
    assert any("No postings disclosed salary" in item
               for item in report.run_notes.limitations)


def test_known_salary_counts_are_completed_and_match_serialized_report():
    market, _, skills, context = make_analyzer_outputs()
    legacy_salary_output = {
        "total_postings": 2,
        "disclosed_salary_count": 0,
        "salary_disclosure_percentage": 0.0,
        "limitations": ["2 posting(s) did not disclose salary."],
    }

    report = generate_report(
        market,
        legacy_salary_output,
        skills,
        context,
    )
    serialized = json.loads(report_to_json(report))["salary_analysis"]

    assert report.salary_analysis.disclosed_salary_count == 0
    assert report.salary_analysis.undisclosed_salary_count == 2
    assert report.salary_analysis.valid_salary_amount_count == 0
    assert report.salary_analysis.usable_salary_count == 0
    assert report.salary_analysis.excluded_salary_count == 0
    assert serialized["disclosed_salary_count"] == 0
    assert serialized["undisclosed_salary_count"] == 2
    assert serialized["valid_salary_amount_count"] == 0
    assert serialized["usable_salary_count"] == 0
    assert serialized["excluded_salary_count"] == 0


def test_missing_disclosure_count_is_not_inferred_from_rounded_percentage():
    with pytest.raises(ValidationError, match="Salary counts must be present"):
        generate_report(
            analyze_market([], [], []),
            {
                "total_postings": 100_000,
                "salary_disclosure_percentage": 0.0,
            },
            analyze_skills([], []),
        )


def test_salary_without_currency_is_disclosed_but_not_comparable():
    market, _, skills, context = make_analyzer_outputs()
    salary = analyze_salaries([
        {
            "job_id": "amount-no-currency",
            "salary_min": 50000,
            "salary_max": 60000,
        },
        {"job_id": "no-salary"},
    ])

    report = generate_report(market, salary, skills, context)

    assert report.salary_analysis.total_postings == 2
    assert report.salary_analysis.disclosed_salary_count == 1
    assert report.salary_analysis.undisclosed_salary_count == 1
    assert report.salary_analysis.valid_salary_amount_count == 1
    assert report.salary_analysis.usable_salary_count == 0
    assert report.salary_analysis.excluded_salary_count == 1
    assert report.salary_analysis.salary_disclosure_percentage == 50.0
    assert any("Currency is missing" in item for item in salary["limitations"])


def test_empty_analyzer_outputs_generate_honest_report():
    report = generate_report(
        analyze_market([], [], []),
        analyze_salaries([]),
        analyze_skills([], []),
    )

    assert report.market_overview.retrieved_postings == 0
    assert report.skills_analysis is not None
    assert report.skills_analysis.total_postings_analyzed == 0
    assert report.insights == []
    assert report.recommendations.salary_positioning is None
    assert report.hiring_outlook.status == HiringOutlookStatus.COMPETITIVE
    assert report.hiring_outlook.provisional is True
    assert report.hiring_outlook.confidence.value == "Low"
    assert "candidate supply" in report.hiring_outlook.reason

    markdown = report_to_markdown(report)
    assert "Salary disclosed postings: 0 of 0; disclosure rate: N/A." in markdown
    assert "No relevant postings were available for salary analysis." in markdown
    assert "None%" not in markdown
    assert "0.00%." not in markdown


def test_generator_accepts_missing_analyzer_data_and_marks_it():
    report = generate_report(None, None, None)

    assert report.market_overview.retrieved_postings is None
    assert report.salary_analysis.median is None
    assert report.skills_analysis is None
    assert any("Market posting counts were not supplied"
               in item for item in report.run_notes.limitations)
    assert any("Skills analysis output was not supplied"
               in item for item in report.run_notes.limitations)


def test_recommendations_group_title_case_and_punctuation_variants():
    market, salary, skills, context = make_analyzer_outputs()
    context["direct_job_postings"] = [
        {"title": "Data Analyst"},
        {"title": " DATA   ANALYST! "},
        {"title": "Data-Analyst"},
        {"title": "Senior Data Analyst"},
    ]

    report = generate_report(market, salary, skills, context)

    titles = report.recommendations.recommended_job_titles
    assert len(titles) == 2
    assert titles[0].recommendation == "Data Analyst"
    assert titles[0].evidence_count == 3
    assert titles[1].recommendation == "Senior Data Analyst"


def test_executive_summary_identifies_tied_top_skills():
    direct_jobs = [
        {
            "job_id": "tie-1",
            "title": "Data Analyst",
            "company": "Example One",
            "description": "Python and SQL",
        },
        {
            "job_id": "tie-2",
            "title": "Data Analyst",
            "company": "Example Two",
            "description": "SQL and Python",
        },
    ]
    market = analyze_market(direct_jobs, direct_jobs, [])
    salary = analyze_salaries(direct_jobs)
    skills = analyze_skills(direct_jobs, [])

    report = generate_report(market, salary, skills)

    assert "skills were Python, SQL, each found in 2 of 2 postings" in (
        report.executive_summary
    )


def test_json_serialization_round_trips_report():
    market, salary, skills, context = make_analyzer_outputs()
    report = generate_report(market, salary, skills, context)

    serialized = report_to_json(report)
    parsed = json.loads(serialized)

    assert parsed["market_overview"]["retrieved_postings"] == 3
    assert parsed["hiring_outlook"]["status"] == "Competitive"
    assert parsed["run_notes"]["search_attempts"] == 2


def test_markdown_generation_includes_analysis_and_evidence():
    market, salary, skills, context = make_analyzer_outputs()
    report = generate_report(market, salary, skills, context)

    markdown = report_to_markdown(report)

    assert "# Talent Market Scout Report" in markdown
    assert "## Salary Analysis" in markdown
    assert "## Skills Analysis" in markdown
    assert "## Hiring Outlook" in markdown
    assert "evidence:" in markdown
    assert "Competitive" in markdown
