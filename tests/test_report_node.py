import json

from analysis.market_analyzer import analyze_market
from analysis.salary_analyzer import analyze_salaries
from analysis.skills_analyzer import analyze_skills
from graph import analysis_nodes
from graph.analysis_nodes import report_generation_node
from schemas.market_report import MarketReport


def test_report_node_validates_and_stores_all_report_formats():
    direct = [{
        "job_id": "1",
        "title": "Data Analyst",
        "description": "Python and SQL",
    }]
    adjacent = [{
        "job_id": "2",
        "title": "Reporting Analyst",
        "description": "Tableau",
    }]
    raw = direct + adjacent
    state = {
        "original_request": "Hire a data analyst in Austin.",
        "role": "Data Analyst",
        "location": "Austin",
        "clarification_questions": ["Which city?"],
        "clarification_answers": {"location": "Austin"},
        "search_attempts": 2,
        "search_runs": [
            {
                "attempt": 1,
                "role_searched": "Data Analyst",
                "location_searched": "Austin",
                "api_total_matches": 4,
                "retrieved_count": 1,
                "new_unique_count": 1,
                "error": None,
            },
            {
                "attempt": 2,
                "role_searched": "Reporting Analyst",
                "location_searched": "Austin",
                "api_total_matches": 2,
                "retrieved_count": 1,
                "new_unique_count": 1,
                "error": None,
            },
        ],
        "raw_job_postings": raw,
        "direct_job_postings": direct,
        "adjacent_job_postings": adjacent,
        "excluded_job_postings": [],
        "market_analysis": analyze_market(raw, direct, adjacent),
        "salary_analysis": analyze_salaries(raw),
        "skills_analysis": analyze_skills(direct, adjacent),
        "errors": ["Search timed out on an earlier attempt."],
        "analysis_errors": [],
        "assumptions": ["The search was limited to the requested location."],
    }

    result = report_generation_node(state)

    assert isinstance(MarketReport.model_validate(result["final_report"]), MarketReport)
    assert json.loads(result["json_report"])["run_notes"]["search_attempts"] == 2
    assert "# Talent Market Scout Report" in result["markdown_report"]
    assert (
        "Search timed out on an earlier attempt."
        in result["final_report"]["run_notes"]["errors"]
    )
    assert result["final_report"]["run_notes"]["original_request"] == (
        "Hire a data analyst in Austin."
    )


def test_report_node_records_generation_failure(monkeypatch):
    def fail_report(*_args):
        raise ValueError("invalid report input")

    monkeypatch.setattr(analysis_nodes, "generate_report", fail_report)
    result = report_generation_node({})

    assert result["final_report"] is None
    assert result["json_report"] is None
    assert result["markdown_report"] is None
    assert result["report_errors"] == [
        "Report generation failed: ValueError: invalid report input"
    ]
