from analysis.market_analyzer import analyze_market


def test_analyze_market_counts_unique_and_relevance_distribution():
    raw_jobs = [
        {"job_id": "1", "title": "Data Analyst", "company": "A", "location": "X"},
        {"job_id": "2", "title": "Reporting Analyst", "company": "B", "location": "X"},
        {"job_id": "3", "title": "Software Engineer", "company": "C", "location": "X"},
        {"job_id": "1", "title": "Data Analyst", "company": "A", "location": "X"},
    ]
    direct_jobs = [raw_jobs[0]]
    adjacent_jobs = [raw_jobs[1]]

    result = analyze_market(
        raw_jobs,
        direct_jobs,
        adjacent_jobs,
        [raw_jobs[2]],
    )

    assert result["counts"] == {
        "retrieved": 4,
        "unique": 3,
        "duplicate_count": 1,
        "duplicate_job_id_count": 1,
        "duplicate_fingerprint_count": 0,
        "direct": 1,
        "adjacent": 1,
        "excluded": 1,
        "unclassified": 0,
        "relevant": 2,
    }
    assert result["counts"]["retrieved"] >= result["counts"]["unique"]
    assert result["counts"]["unique"] == (
        result["counts"]["direct"]
        + result["counts"]["adjacent"]
        + result["counts"]["excluded"]
    )
    assert result["relevance_distribution"] == {
        "direct": {"count": 1, "percentage": 50.0},
        "adjacent": {"count": 1, "percentage": 50.0},
    }
    assert all(
        pattern["evidence_count"] == 2
        for pattern in result["demand_patterns"]
    )


def test_analyze_market_empty_data_returns_zero_counts_and_no_patterns():
    result = analyze_market([], [], [])

    assert result["counts"] == {
        "retrieved": 0,
        "unique": 0,
        "duplicate_count": 0,
        "duplicate_job_id_count": 0,
        "duplicate_fingerprint_count": 0,
        "direct": 0,
        "adjacent": 0,
        "excluded": 0,
        "unclassified": 0,
        "relevant": 0,
    }
    assert result["relevance_distribution"] == {
        "direct": {"count": 0, "percentage": None},
        "adjacent": {"count": 0, "percentage": None},
    }
    assert result["demand_patterns"] == []


def test_analyze_market_reports_direct_dominance_with_evidence_count():
    raw_jobs = [
        {"job_id": "1", "title": "Data Analyst"},
        {"job_id": "2", "title": "Senior Data Analyst"},
        {"job_id": "3", "title": "Reporting Analyst"},
    ]

    result = analyze_market(
        raw_jobs,
        raw_jobs[:2],
        raw_jobs[2:],
        [],
    )

    assert result["relevance_distribution"]["direct"]["percentage"] == 66.67
    assert result["relevance_distribution"]["adjacent"]["percentage"] == 33.33
    assert result["demand_patterns"][0]["evidence_count"] == 3


def test_posting_cannot_have_multiple_classifications():
    import pytest

    with pytest.raises(ValueError, match="multiple classifications"):
        analyze_market(
            [{"job_id": "1", "title": "Data Analyst"}],
            [{"job_id": "1", "title": "Data Analyst"}],
            [{"job_id": "1", "title": "Data Analyst"}],
            [],
        )


def test_unclassified_unique_postings_are_reported_explicitly():
    raw_jobs = [
        {"job_id": "1", "title": "Data Analyst"},
        {"job_id": "2", "title": "Software Engineer"},
    ]

    result = analyze_market(raw_jobs, raw_jobs[:1], [], [])

    assert result["counts"]["unique"] == 2
    assert result["counts"]["direct"] == 1
    assert result["counts"]["adjacent"] == 0
    assert result["counts"]["excluded"] == 0
    assert result["counts"]["unclassified"] == 1
