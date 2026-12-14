import pytest
from pydantic import ValidationError

from schemas.market_report import MarketReport


def valid_report_data():
    return {
        "executive_summary": (
            "The search retrieved 3 postings, including 2 direct matches. "
            "Python appeared in 2 direct postings."
        ),
        "market_overview": {
            "retrieved_postings": 3,
            "unique_postings": 3,
            "duplicate_postings": 0,
            "duplicate_job_id_count": 0,
            "duplicate_fingerprint_count": 0,
            "relevant_postings": 3,
            "direct_postings": 2,
            "adjacent_postings": 1,
            "excluded_postings": 0,
            "deduplication_methodology": "ID then title/company/location.",
            "direct_percentage": 66.67,
            "adjacent_percentage": 33.33,
        },
        "salary_analysis": {
            "currency": None,
            "pay_period": None,
            "total_postings": 3,
            "disclosed_salary_count": 0,
            "undisclosed_salary_count": 3,
            "valid_salary_amount_count": 0,
            "median": None,
            "p25": None,
            "p75": None,
            "salary_disclosure_percentage": 0.0,
            "usable_salary_count": 0,
            "excluded_salary_count": 0,
            "limitations": ["Salary currency and pay period are unavailable."],
        },
        "skills_analysis": None,
        "insights": [{
            "description": "Python appeared in 2 direct postings.",
            "evidence_count": 2,
            "confidence": "Low",
            "supporting_evidence": [{
                "source": "skills_analysis.direct",
                "metric": "Python posting count",
                "value": "2 of 2 postings",
                "evidence_count": 2,
            }],
        }],
        "recommendations": {
            "recommended_job_titles": [],
            "salary_positioning": None,
            "skills_to_prioritize": [],
        },
        "hiring_outlook": {
            "status": "Competitive",
            "reason": (
                "A market-wide outlook cannot be inferred from this sample; "
                "Competitive is a provisional neutral label."
            ),
            "supporting_evidence": [],
        },
        "run_notes": {
            "original_request": None,
            "clarification_questions": [],
            "clarification_answers": {},
            "search_attempts": 1,
            "search_runs": [],
            "postings_retrieved": 3,
            "postings_analyzed": 3,
            "assumptions": [],
            "limitations": [],
            "errors": [],
        },
    }


def test_valid_report_creation_with_missing_salary_statistics():
    report = MarketReport.model_validate(valid_report_data())

    assert report.salary_analysis.median is None
    assert report.salary_analysis.usable_salary_count == 0
    assert report.insights[0].evidence_count == 2


def test_empty_dataset_report_is_valid():
    data = valid_report_data()
    data["executive_summary"] = (
        "No postings were retrieved for analysis. "
        "Salary and skill statistics are unavailable."
    )
    data["market_overview"] = {
        "retrieved_postings": 0,
        "unique_postings": 0,
        "duplicate_postings": 0,
        "duplicate_job_id_count": 0,
        "duplicate_fingerprint_count": 0,
        "relevant_postings": 0,
        "direct_postings": 0,
        "adjacent_postings": 0,
        "excluded_postings": 0,
        "deduplication_methodology": "ID then title/company/location.",
        "direct_percentage": None,
        "adjacent_percentage": None,
    }
    data["salary_analysis"].update({
        "total_postings": 0,
        "disclosed_salary_count": 0,
        "undisclosed_salary_count": 0,
        "valid_salary_amount_count": 0,
        "salary_disclosure_percentage": None,
        "usable_salary_count": 0,
        "excluded_salary_count": 0,
    })
    data["insights"] = []
    data["run_notes"]["postings_retrieved"] = 0
    data["run_notes"]["postings_analyzed"] = 0

    report = MarketReport.model_validate(data)

    assert report.market_overview.retrieved_postings == 0
    assert report.insights == []


def test_invalid_hiring_outlook_value_is_rejected():
    data = valid_report_data()
    data["hiring_outlook"]["status"] = "Unknown"

    with pytest.raises(ValidationError):
        MarketReport.model_validate(data)


def test_missing_insight_evidence_count_is_rejected():
    data = valid_report_data()
    del data["insights"][0]["evidence_count"]

    with pytest.raises(ValidationError):
        MarketReport.model_validate(data)


def test_incomplete_salary_statistics_are_rejected():
    data = valid_report_data()
    data["salary_analysis"].update({
        "currency": "INR",
        "pay_period": "annual",
        "median": 100000,
        "p25": None,
        "p75": 150000,
        "usable_salary_count": 3,
    })

    with pytest.raises(ValidationError):
        MarketReport.model_validate(data)


def test_executive_summary_must_have_two_or_three_sentences():
    data = valid_report_data()
    data["executive_summary"] = "Only one sentence."

    with pytest.raises(ValidationError):
        MarketReport.model_validate(data)


def test_report_schema_serializes_to_json():
    report = MarketReport.model_validate(valid_report_data())

    serialized = report.model_dump_json()

    assert '"status":"Competitive"' in serialized
    assert '"median":null' in serialized


def test_salary_schema_checks_disclosure_denominator_and_funnel_counts():
    data = valid_report_data()
    data["salary_analysis"].update({
        "total_postings": 3,
        "disclosed_salary_count": 1,
        "undisclosed_salary_count": 2,
        "valid_salary_amount_count": 1,
        "usable_salary_count": 0,
        "excluded_salary_count": 1,
        "salary_disclosure_percentage": 50.0,
    })

    with pytest.raises(ValidationError):
        MarketReport.model_validate(data)


@pytest.mark.parametrize(
    "changes",
    [
        {"retrieved_postings": 2, "unique_postings": 3},
        {"unique_postings": 3, "direct_postings": 2,
         "adjacent_postings": 1, "excluded_postings": 1},
        {"relevant_postings": 3, "direct_percentage": 100.0},
    ],
)
def test_market_schema_rejects_inconsistent_counts_or_denominators(changes):
    data = valid_report_data()
    data["market_overview"].update(changes)

    with pytest.raises(ValidationError):
        MarketReport.model_validate(data)
