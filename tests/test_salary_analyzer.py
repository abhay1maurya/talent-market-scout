from analysis.salary_analyzer import analyze_salaries


def posting(
    salary_min=None,
    salary_max=None,
    *,
    salary=None,
    currency="INR",
    pay_period="annual",
):
    return {
        "job_id": "job",
        "salary": salary,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "currency": currency,
        "pay_period": pay_period,
    }


def test_valid_salary_ranges_use_midpoints_for_statistics():
    result = analyze_salaries([
        posting(100, 200),
        posting(200, 400),
        posting(400, 600),
        posting(800, 800),
    ])

    assert result["usable_salary_count"] == 4
    assert result["median"] == 400.0
    assert result["p25"] == 262.5
    assert result["p75"] == 575.0
    assert result["observed_minimum"] == 100.0
    assert result["observed_maximum"] == 800.0
    assert result["salary_records"][0]["salary_min"] == 100
    assert result["salary_records"][0]["salary_max"] == 200
    assert result["salary_records"][0]["midpoint"] == 150.0


def test_single_salary_values_are_supported():
    result = analyze_salaries([
        posting(salary=50000),
        posting(salary=70000),
    ])

    assert result["median"] == 60000.0
    assert result["observed_minimum"] == 50000.0
    assert result["observed_maximum"] == 70000.0


def test_missing_salary_fields_are_not_disclosed_or_counted_as_excluded():
    result = analyze_salaries([
        {"job_id": "1"},
        posting(),
        posting(100, None),
    ])

    assert result["total_postings"] == 3
    assert result["disclosed_salary_count"] == 1
    assert result["undisclosed_salary_count"] == 2
    assert result["valid_salary_amount_count"] == 0
    assert result["excluded_salary_count"] == 1
    assert result["usable_salary_count"] == 0
    assert result["median"] is None
    assert any("did not disclose salary" in item for item in result["limitations"])
    assert any("Both salary_min and salary_max" in item for item in result["limitations"])


def test_zero_negative_and_malformed_salary_values_are_excluded():
    result = analyze_salaries([
        posting(0, 100),
        posting(-10, 100),
        posting("not-a-number", 100),
        posting("NaN", 100),
        posting("Infinity", 100),
        posting("1e10000", "1e10000"),
    ])

    assert result["disclosed_salary_count"] == 6
    assert result["valid_salary_amount_count"] == 0
    assert result["usable_salary_count"] == 0
    assert result["excluded_salary_count"] == 6
    assert result["median"] is None


def test_minimum_greater_than_maximum_is_excluded():
    result = analyze_salaries([
        posting(200, 100),
        posting(100, 200),
    ])

    assert result["usable_salary_count"] == 1
    assert result["excluded_salary_count"] == 1
    assert any("salary_min exceeds salary_max" in item for item in result["limitations"])


def test_mixed_currencies_do_not_produce_combined_statistics():
    result = analyze_salaries([
        posting(100, 200, currency="INR"),
        posting(100, 200, currency="USD"),
    ])

    assert result["usable_salary_count"] == 0
    assert result["excluded_salary_count"] == 2
    assert result["currency"] is None
    assert result["median"] is None
    assert any("multiple currencies" in item for item in result["limitations"])


def test_mixed_pay_periods_do_not_produce_combined_statistics():
    result = analyze_salaries([
        posting(100, 200, pay_period="hourly"),
        posting(100, 200, pay_period="monthly"),
    ])

    assert result["usable_salary_count"] == 0
    assert result["excluded_salary_count"] == 2
    assert result["pay_period"] is None
    assert result["median"] is None


def test_unknown_currency_or_pay_period_is_excluded():
    result = analyze_salaries([
        posting(100, 200, currency="XYZ"),
        posting(100, 200, pay_period="per project"),
        posting(100, 200, currency=None),
        posting(100, 200, pay_period=None),
    ])

    assert result["usable_salary_count"] == 0
    assert result["excluded_salary_count"] == 4
    assert result["median"] is None
    assert any("Currency is not a recognized" in item for item in result["limitations"])
    assert any("Pay period is unknown" in item for item in result["limitations"])


def test_empty_job_list_returns_null_statistics():
    result = analyze_salaries([])

    assert result["total_postings"] == 0
    assert result["disclosed_salary_count"] == 0
    assert result["undisclosed_salary_count"] == 0
    assert result["valid_salary_amount_count"] == 0
    assert result["usable_salary_count"] == 0
    assert result["salary_disclosure_percentage"] is None
    assert result["median"] is None
    assert result["p25"] is None
    assert result["p75"] is None
    assert result["observed_minimum"] is None
    assert result["observed_maximum"] is None
    assert any(
        "No relevant postings were available for salary analysis"
        in item
        for item in result["limitations"]
    )


def test_valid_amount_missing_currency_is_not_comparable():
    result = analyze_salaries([
        posting(100, 200, currency=None),
        {"job_id": "2"},
        posting(200, 300),
    ])

    assert result["total_postings"] == 3
    assert result["disclosed_salary_count"] == 2
    assert result["undisclosed_salary_count"] == 1
    assert result["valid_salary_amount_count"] == 2
    assert result["usable_salary_count"] == 1
    assert result["excluded_salary_count"] == 1
    assert result["salary_disclosure_percentage"] == 66.67


def test_one_usable_salary_is_insufficient_for_statistics():
    result = analyze_salaries([posting(salary=50000)])

    assert result["usable_salary_count"] == 1
    assert result["median"] is None
    assert any("at least 2 are required" in item for item in result["limitations"])


def test_salary_disclosure_percentage_uses_all_postings():
    result = analyze_salaries([
        posting(100, 200),
        {"job_id": "2"},
        posting(0, 300),
        {"job_id": "4", "salary": ""},
    ])

    assert result["total_postings"] == 4
    assert result["disclosed_salary_count"] == 2
    assert result["undisclosed_salary_count"] == 2
    assert result["valid_salary_amount_count"] == 1
    assert result["salary_disclosure_percentage"] == 50.0
