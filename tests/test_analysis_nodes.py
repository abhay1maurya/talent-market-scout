from graph import analysis_nodes
from graph.analysis_nodes import analysis_node


def test_analysis_node_runs_all_analyzers_on_separate_relevance_groups():
    direct = [{
        "job_id": "1",
        "title": "Data Analyst",
        "description": "Python SQL",
        "salary_min": 50000,
        "salary_max": 60000,
        "currency": "INR",
        "pay_period": "annual",
    }]
    adjacent = [{
        "job_id": "2",
        "title": "Reporting Analyst",
        "description": "Tableau",
    }]
    excluded = [{"job_id": "3", "title": "Software Engineer"}]

    result = analysis_node({
        "raw_job_postings": direct + adjacent + excluded,
        "direct_job_postings": direct,
        "adjacent_job_postings": adjacent,
        "excluded_job_postings": excluded,
    })

    assert result["market_analysis"]["counts"] == {
        "retrieved": 3,
        "unique": 3,
        "duplicate_count": 0,
        "duplicate_job_id_count": 0,
        "duplicate_fingerprint_count": 0,
        "direct": 1,
        "adjacent": 1,
        "excluded": 1,
        "unclassified": 0,
        "relevant": 2,
    }
    assert result["salary_analysis"]["total_postings"] == 2
    assert result["skills_analysis"]["direct_posting_count"] == 1
    assert result["skills_analysis"]["adjacent_posting_count"] == 1
    assert result["analysis_errors"] == []


def test_analysis_node_handles_empty_posting_lists():
    result = analysis_node({})

    assert result["market_analysis"]["counts"]["retrieved"] == 0
    assert result["salary_analysis"]["total_postings"] == 0
    assert result["skills_analysis"]["total_postings_analyzed"] == 0
    assert result["analysis_errors"] == []


def test_analysis_node_records_failure_and_runs_other_analyzers(monkeypatch):
    def fail_analyzer(_postings):
        raise ValueError("invalid test input")

    monkeypatch.setattr(analysis_nodes, "analyze_salaries", fail_analyzer)

    result = analysis_node({
        "raw_job_postings": [],
        "direct_job_postings": [],
        "adjacent_job_postings": [],
    })

    assert result["market_analysis"] is not None
    assert result["salary_analysis"] is None
    assert result["skills_analysis"] is not None
    assert result["analysis_errors"] == [
        "Salary analyzer failed: ValueError: invalid test input"
    ]
