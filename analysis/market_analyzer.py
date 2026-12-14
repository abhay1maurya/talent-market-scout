from typing import Any

from tools.job_processing import deduplicate_jobs_with_counts, job_fingerprint


DEDUPLICATION_METHODOLOGY = (
    "Repeated non-empty job IDs are removed first. Remaining records are "
    "compared by normalized title, company, and location; the first record "
    "is retained. Fingerprint matching can merge distinct vacancies with "
    "identical title, company, and location."
)


def analyze_market(
    raw_job_postings: list[dict[str, Any]],
    direct_job_postings: list[dict[str, Any]],
    adjacent_job_postings: list[dict[str, Any]],
    excluded_job_postings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Summarize retrieved posting counts and observed role relevance."""

    unique_job_postings, duplicate_counts = deduplicate_jobs_with_counts(
        raw_job_postings
    )
    retrieved_count = len(raw_job_postings)
    unique_count = len(unique_job_postings)
    classified_groups = {
        "direct": direct_job_postings,
        "adjacent": adjacent_job_postings,
        "excluded": excluded_job_postings or [],
    }
    unique_fingerprints = {
        job_fingerprint(job)
        for job in unique_job_postings
    }
    classifications: dict[tuple[str, str, str], str] = {}
    for classification, postings in classified_groups.items():
        for posting in postings:
            fingerprint = job_fingerprint(posting)
            if fingerprint not in unique_fingerprints:
                raise ValueError(
                    f"{classification.capitalize()} classification contains "
                    "a posting outside the unique retrieved sample."
                )
            previous_classification = classifications.get(fingerprint)
            if previous_classification is not None:
                raise ValueError(
                    f"A posting has multiple classifications: "
                    f"{previous_classification} and {classification}."
                )
            classifications[fingerprint] = classification

    direct_count = sum(
        classification == "direct"
        for classification in classifications.values()
    )
    adjacent_count = sum(
        classification == "adjacent"
        for classification in classifications.values()
    )
    excluded_count = sum(
        classification == "excluded"
        for classification in classifications.values()
    )
    unclassified_count = unique_count - len(classifications)
    relevant_count = direct_count + adjacent_count

    if relevant_count:
        direct_percentage = round(direct_count / relevant_count * 100, 2)
        adjacent_percentage = round(adjacent_count / relevant_count * 100, 2)
        demand_patterns = [
            {
                "insight": (
                    f"Direct-role postings account for "
                    f"{direct_percentage:.2f}% of the relevant retrieved sample."
                ),
                "evidence_count": relevant_count,
            },
            {
                "insight": (
                    f"Adjacent-role postings account for "
                    f"{adjacent_percentage:.2f}% of the relevant retrieved sample."
                ),
                "evidence_count": relevant_count,
            },
        ]
    else:
        direct_percentage = None
        adjacent_percentage = None
        demand_patterns = []

    return {
        "counts": {
            "retrieved": retrieved_count,
            "unique": unique_count,
            **duplicate_counts,
            "direct": direct_count,
            "adjacent": adjacent_count,
            "excluded": excluded_count,
            "unclassified": unclassified_count,
            "relevant": relevant_count,
        },
        "deduplication_methodology": DEDUPLICATION_METHODOLOGY,
        "relevance_distribution": {
            "direct": {
                "count": direct_count,
                "percentage": direct_percentage,
            },
            "adjacent": {
                "count": adjacent_count,
                "percentage": adjacent_percentage,
            },
        },
        "demand_patterns": demand_patterns,
    }
