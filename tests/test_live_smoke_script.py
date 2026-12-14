from analysis.market_analyzer import analyze_market
from analysis.salary_analyzer import analyze_salaries
from analysis.skills_analyzer import analyze_skills
from report.report_generator import (
    generate_report,
    report_to_json,
    report_to_markdown,
)
from schemas.market_report import MarketReport
from scripts.live_smoke_test import (
    _check_credentials,
    _parse_args,
    _redact_credentials,
    _validate_result,
)


def test_credential_check_reports_missing_names_without_values(monkeypatch):
    for name in (
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
        "ADZUNA_APP_ID",
        "ADZUNA_APP_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    assert _check_credentials() == [
        "GOOGLE_API_KEY or GEMINI_API_KEY",
        "ADZUNA_APP_ID",
        "ADZUNA_APP_KEY",
    ]


def test_redaction_removes_configured_secret_values(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_KEY", "synthetic-secret")

    assert _redact_credentials("request failed: synthetic-secret") == (
        "request failed: [REDACTED]"
    )


def test_live_smoke_arguments_reproduce_submission_clear_request(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        [
            "live_smoke_test.py",
            "--role",
            "Data Analyst",
            "--location",
            "Bengaluru, India",
            "--seniority",
            "Senior",
            "--work-mode",
            "On-site",
            "--currency",
            "INR",
            "--results-per-page",
            "1",
        ],
    )

    args = _parse_args()

    assert args.role == "Data Analyst"
    assert args.location == "Bengaluru, India"
    assert args.seniority == "Senior"
    assert args.work_mode == "On-site"
    assert args.currency == "INR"
    assert args.results_per_page == 1


def test_result_validation_accepts_empty_search_and_salary_schema(capsys):
    market = analyze_market([], [], [])
    salary = analyze_salaries([])
    skills = analyze_skills([], [])
    report = generate_report(
        market,
        salary,
        skills,
        {"original_request": "Synthetic empty-result test."},
    )
    serialized = report_to_json(report)
    state = {
        "market_analysis": market,
        "salary_analysis": salary,
        "skills_analysis": skills,
        "final_report": report.model_dump(mode="json"),
        "json_report": serialized,
        "markdown_report": report_to_markdown(report),
        "search_attempts": 0,
        "errors": [],
        "analysis_errors": [],
        "report_errors": [],
    }

    assert MarketReport.model_validate(state["final_report"])
    assert _validate_result(state, "Synthetic empty") is True
    output = capsys.readouterr().out
    assert "Salary disclosure rate: N/A" in output
    assert "Salary postings analyzed: 0" in output
    assert "Salary disclosures: 0" in output
    assert "None%" not in output
