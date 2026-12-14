import json

import tools.adzuna as adzuna
from analysis.skills_analyzer import analyze_skills


def test_search_jobs_tool_normalizes_response_and_bounds_parameters(
    monkeypatch,
):
    calls = []
    description = (
        "Summary " + ("additional details " * 120)
        + "<p>Skills include Python and SQL.</p>"
    )

    class MockResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "count": 1,
                "results": [{
                    "id": 123,
                    "title": "Data Analyst",
                    "company": {"display_name": "Example Co"},
                    "location": {"display_name": "Delhi"},
                    "description": description,
                    "salary_min": 50000,
                    "salary_max": 70000,
                    "created": "2026-01-01",
                    "redirect_url": "https://example.test/jobs/123",
                    "category": {"label": "Analytics"},
                    "contract_type": "permanent",
                    "contract_time": "full_time",
                }],
            }

    def fake_get(url, *, params, timeout):
        calls.append({
            "url": url,
            "params": params,
            "timeout": timeout,
        })
        return MockResponse()

    monkeypatch.setattr(adzuna, "ADZUNA_APP_ID", "test-app-id")
    monkeypatch.setattr(adzuna, "ADZUNA_APP_KEY", "test-app-key")
    monkeypatch.setattr(adzuna.requests, "get", fake_get)

    result = json.loads(adzuna.search_jobs.invoke({
        "role": "Data Analyst",
        "location": "Delhi",
        "results_per_page": 100,
        "max_days_old": 500,
    }))

    assert result["total_matches"] == 1
    assert result["retrieved_count"] == 1
    assert result["jobs"][0]["job_id"] == "123"
    assert result["jobs"][0]["company"] == "Example Co"
    assert result["jobs"][0]["description"] == description
    assert calls[0]["url"].endswith("/search/1")
    assert calls[0]["params"]["results_per_page"] == 50
    assert calls[0]["params"]["max_days_old"] == 365
    assert calls[0]["timeout"] == 30

    skills = analyze_skills(result["jobs"], [])
    assert {
        skill["skill_name"]
        for skill in skills["direct"]["skills"]
    } >= {"Python", "SQL"}
