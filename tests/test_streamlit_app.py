from pathlib import Path
import inspect
import tomllib

import streamlit as st
from streamlit.testing.v1 import AppTest

import graph.workflow as workflow
from analysis.market_analyzer import analyze_market
from analysis.salary_analyzer import analyze_salaries
from analysis.skills_analyzer import analyze_skills
from report.report_generator import (
    generate_report,
    report_to_json,
    report_to_markdown,
)


APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"
THEME_PATH = APP_PATH.parent / ".streamlit" / "config.toml"


def test_dashboard_renders_research_inputs_without_live_api_calls():
    app = AppTest.from_file(APP_PATH).run()

    assert not app.exception
    assert any(element.label == "Job role" for element in app.text_input)
    assert any(element.label == "Location" for element in app.text_input)
    assert any(
        element.label == "Run market research"
        for element in app.button
    )


def test_streamlit_theme_uses_light_high_contrast_colors():
    with THEME_PATH.open("rb") as theme_file:
        theme = tomllib.load(theme_file)["theme"]

    assert theme["base"] == "light"
    assert theme["backgroundColor"] == "#F5F7FB"
    assert theme["secondaryBackgroundColor"] == "#FFFFFF"
    assert theme["textColor"] == "#172B4D"


def test_dashboard_uses_streamlit_width_api_without_deprecation():
    source = APP_PATH.read_text(encoding="utf-8")

    assert "use_container_width" not in source
    for function in (
        st.dataframe,
        st.download_button,
        st.form_submit_button,
    ):
        assert "width" in inspect.signature(function).parameters


def test_dashboard_renders_unavailable_salary_and_report_downloads():
    market = analyze_market([], [], [])
    salary = analyze_salaries([])
    skills = analyze_skills([], [])
    report = generate_report(
        market,
        salary,
        skills,
        {"original_request": "Synthetic empty sample."},
    )
    app = AppTest.from_file(APP_PATH)
    app.session_state["workflow_result"] = {
        "market_analysis": market,
        "salary_analysis": salary,
        "skills_analysis": skills,
        "final_report": report.model_dump(mode="json"),
        "json_report": report_to_json(report),
        "markdown_report": report_to_markdown(report),
        "errors": [],
    }

    app.run()

    assert not app.exception
    assert any(
        "Comparable salary statistics are unavailable" in element.value
        for element in app.info
    )
    assert any(
        "No relevant postings were available for salary analysis"
        in element.value
        for element in app.info
    )
    metric_labels = {element.label for element in app.metric}
    assert {
        "Total analyzed",
        "Salary disclosed",
        "Valid salary amounts",
        "Comparable metadata",
        "Excluded / incomparable",
        "Without salary disclosure",
        "Salary disclosure rate",
        "Duplicates removed",
        "Duplicate job IDs",
        "Duplicate fingerprints",
    }.issubset(metric_labels)
    metric_values = {element.label: element.value for element in app.metric}
    assert metric_values["Total analyzed"] == "0"
    assert metric_values["Salary disclosed"] == "0 / 0"
    assert metric_values["Without salary disclosure"] == "0 / 0"
    assert metric_values["Salary disclosure rate"] == "N/A"
    assert any(
        "zero postings analyzed is different from postings with no salary "
        "disclosure" in element.value
        for element in app.info
    )
    download_labels = {element.label for element in app.download_button}
    assert download_labels == {
        "Download JSON report",
        "Download Markdown report",
    }


def test_dashboard_warns_about_small_samples_and_missing_reports():
    direct_jobs = [{
        "job_id": "1",
        "title": "Data Analyst",
        "company": "One",
        "description": "Python",
    }]
    market = analyze_market(direct_jobs, direct_jobs, [])
    salary = analyze_salaries(direct_jobs)
    skills = analyze_skills(direct_jobs, [])
    report = generate_report(
        market,
        salary,
        skills,
        {"original_request": "Synthetic one-posting sample."},
    )
    app = AppTest.from_file(APP_PATH)
    app.session_state["workflow_result"] = {
        "market_analysis": market,
        "salary_analysis": salary,
        "skills_analysis": skills,
        "final_report": report.model_dump(mode="json"),
        "json_report": report_to_json(report),
        "markdown_report": report_to_markdown(report),
        "errors": [],
    }

    app.run()

    assert not app.exception
    assert any("Small retrieved sample: 1 relevant posting" in item.value
               for item in app.warning)

    failed_app = AppTest.from_file(APP_PATH)
    failed_app.session_state["workflow_result"] = {
        "final_report": None,
        "report_errors": [],
        "errors": ["Adzuna request timed out."],
    }
    failed_app.run()

    assert not failed_app.exception
    assert any("No validated final report was produced" in item.value
               for item in failed_app.warning)
    assert any("Adzuna request timed out" in item.value
               for item in failed_app.error)


def test_salary_dashboard_values_match_report_counts():
    relevant_jobs = [
        {"job_id": "1", "title": "Data Analyst", "company": "One"},
        {"job_id": "2", "title": "Data Analyst", "company": "Two"},
    ]
    market = analyze_market(relevant_jobs, relevant_jobs, [])
    salary = analyze_salaries(relevant_jobs)
    skills = analyze_skills(relevant_jobs, [])
    report = generate_report(
        market,
        salary,
        skills,
        {"original_request": "Synthetic salary-count sample."},
    )
    app = AppTest.from_file(APP_PATH)
    app.session_state["workflow_result"] = {
        "final_report": report.model_dump(mode="json"),
        "json_report": report_to_json(report),
        "markdown_report": report_to_markdown(report),
        "errors": [],
    }

    app.run()

    assert not app.exception
    metric_values = {
        element.label: element.value
        for element in app.metric
    }
    report_salary = report.model_dump(mode="json")["salary_analysis"]
    assert metric_values["Total analyzed"] == "2"
    assert metric_values["Salary disclosed"] == "0 / 2"
    assert metric_values["Valid salary amounts"] == "0 / 2"
    assert metric_values["Comparable metadata"] == "0 / 2"
    assert metric_values["Excluded / incomparable"] == "0 / 0"
    assert metric_values["Without salary disclosure"] == "2 / 2"
    assert report_salary["total_postings"] == 2
    assert report_salary["disclosed_salary_count"] == 0
    assert report_salary["salary_disclosure_percentage"] == 0.0


def test_failed_new_request_clears_previous_report_and_downloads(monkeypatch):
    class FailingGraph:
        def stream(self, *_args, **_kwargs):
            raise RuntimeError("synthetic search failure")

    monkeypatch.setattr(workflow, "build_graph", FailingGraph)
    st.cache_resource.clear()
    report = generate_report(
        analyze_market([], [], []),
        analyze_salaries([]),
        analyze_skills([], []),
        {"original_request": "Previous completed request."},
    )
    app = AppTest.from_file(APP_PATH)
    app.session_state["workflow_result"] = {
        "final_report": report.model_dump(mode="json"),
        "json_report": report_to_json(report),
        "markdown_report": report_to_markdown(report),
    }
    app.session_state["workflow_state"] = dict(
        app.session_state["workflow_result"]
    )

    app.run()
    for element in app.text_input:
        if element.label == "Job role":
            element.set_value("Civil Engineer")
        elif element.label == "Location":
            element.set_value("Chennai")
    next(
        element
        for element in app.button
        if element.label == "Run market research"
    ).click()
    app.run()

    assert not app.exception
    assert app.session_state["workflow_result"] is None
    assert app.session_state["workflow_state"] == {}
    assert app.session_state["workflow_error"]
    assert not app.download_button
    assert not any(
        element.value == "Executive summary"
        for element in app.subheader
    )
    st.cache_resource.clear()
