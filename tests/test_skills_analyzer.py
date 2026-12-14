from analysis.skills_analyzer import analyze_skills


def skill_counts(skills):
    return {
        skill["skill_name"]: skill
        for skill in skills
    }


def test_extracts_skills_from_title_and_description():
    result = analyze_skills(
        [{
            "title": "Python Data Analyst",
            "description": (
                "Perform data analysis and build dashboards with Tableau. "
                "Develop models using scikit-learn and PostgreSQL."
            ),
        }],
        [],
    )
    counts = skill_counts(result["direct"]["skills"])

    assert set(counts) >= {
        "Python",
        "Data Analysis",
        "Tableau",
        "scikit-learn",
        "PostgreSQL",
    }
    assert result["direct"]["total_postings_analyzed"] == 1


def test_extracts_known_skills_across_html_markup_and_entities():
    result = analyze_skills(
        [{
            "title": "Data Analyst",
            "description": (
                "<p>Build dashboards with Power</p><strong> BI</strong> "
                "and <em>Tableau</em>. Use SQL &amp; PostgreSQL."
                "<script>Python should not be counted from script text.</script>"
            ),
        }],
        [],
    )
    counts = skill_counts(result["direct"]["skills"])

    assert set(counts) >= {
        "Power BI",
        "Tableau",
        "SQL",
        "PostgreSQL",
    }
    assert "Python" not in counts


def test_normalizes_aliases_to_canonical_skill_names():
    result = analyze_skills(
        [{
            "description": (
                "Use sklearn, Postgres, JS, Amazon Web Services, "
                "Microsoft Azure, and NLP."
            ),
        }],
        [],
    )
    counts = skill_counts(result["direct"]["skills"])

    assert set(counts) == {
        "scikit-learn",
        "PostgreSQL",
        "JavaScript",
        "Amazon Web Services",
        "Microsoft Azure",
        "Natural Language Processing",
    }


def test_repeated_mentions_and_aliases_count_once_per_posting():
    result = analyze_skills(
        [{
            "title": "Python Engineer",
            "description": (
                "Python and PYTHON; experience with python programming."
            ),
        }],
        [],
    )
    counts = skill_counts(result["direct"]["skills"])

    assert counts["Python"]["posting_count"] == 1
    assert counts["Python"]["evidence_count"] == 1
    assert counts["Python"]["frequency_percentage"] == 100.0


def test_skill_posting_frequency_counts_separate_postings():
    result = analyze_skills(
        [
            {"description": "Python, SQL, and Tableau."},
            {"description": "Python and PostgreSQL."},
            {"description": "Java only."},
        ],
        [],
    )
    counts = skill_counts(result["overall"]["skills"])

    assert counts["Python"]["posting_count"] == 2
    assert counts["Python"]["frequency_percentage"] == 66.67
    assert counts["SQL"]["posting_count"] == 1


def test_direct_and_adjacent_postings_are_reported_separately():
    result = analyze_skills(
        [{"description": "Python and SQL."}],
        [
            {"description": "Tableau and SQL."},
            {"description": "Python and Tableau."},
        ],
    )

    direct = skill_counts(result["direct"]["skills"])
    adjacent = skill_counts(result["adjacent"]["skills"])
    overall = skill_counts(result["overall"]["skills"])

    assert result["direct_posting_count"] == 1
    assert result["adjacent_posting_count"] == 2
    assert direct["Python"]["frequency_percentage"] == 100.0
    assert adjacent["Tableau"]["posting_count"] == 2
    assert overall["Python"]["posting_count"] == 2
    assert result["denominators"]["overall"].endswith("(3 postings)")


def test_word_boundaries_prevent_unrelated_substring_matches():
    result = analyze_skills(
        [],
        [{
            "title": "Programmer",
            "description": (
                "Requirements include R&D, writing reports, and "
                "supporting rural teams."
            ),
        }],
    )
    counts = skill_counts(result["adjacent"]["skills"])

    assert "R" not in counts
    assert "Go" not in counts
    assert "Python" not in counts


def test_empty_description_and_missing_text_are_handled():
    result = analyze_skills(
        [{"title": "", "description": ""}],
        [{"job_id": "missing-text"}],
    )

    assert result["total_postings_analyzed"] == 2
    assert result["overall"]["skills"] == []
    assert any("2 posting(s)" in item for item in result["limitations"])


def test_empty_datasets_return_empty_skill_lists_and_zero_denominators():
    result = analyze_skills([], [])

    assert result["total_postings_analyzed"] == 0
    assert result["direct"]["denominator"] == 0
    assert result["adjacent"]["denominator"] == 0
    assert result["overall"]["denominator"] == 0
    assert result["overall"]["skills"] == []
    assert all(
        not skills
        for skills in result["overall"]["top_skills_by_category"].values()
    )


def test_unknown_or_irrelevant_skills_are_not_invented():
    result = analyze_skills(
        [{"description": "Expert in proprietary system ZetaSuite."}],
        [],
    )

    assert result["direct"]["skills"] == []
    assert result["overall"]["skills"] == []


def test_taxonomy_can_be_extended_by_caller():
    result = analyze_skills(
        [{"description": "Hands-on experience with ZetaSuite."}],
        [],
        taxonomy={
            "Specialized Tools": {
                "ZetaSuite": ("ZetaSuite", "Zeta Suite"),
            },
        },
    )

    assert result["direct"]["skills"] == [{
        "skill_name": "ZetaSuite",
        "skill_category": "Specialized Tools",
        "posting_count": 1,
        "frequency_percentage": 100.0,
        "evidence_count": 1,
    }]
