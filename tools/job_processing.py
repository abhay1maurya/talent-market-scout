
import re
from typing import Any


def normalize_text(value: str) -> str:
    value = (value or "").lower().strip()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def job_fingerprint(job: dict[str, Any]) -> tuple[str, str, str]:
    return (
        normalize_text(job.get("title", "")),
        normalize_text(job.get("company", "")),
        normalize_text(job.get("location", "")),
    )


DATA_ANALYST_ADJACENT_TITLES = (
    "business intelligence analyst",
    "bi analyst",
    "reporting analyst",
    "data reporting analyst",
    "data management analyst",
    "analyst data management",
    "product analyst",
    "market analyst",
    "gis analyst",
    "business and growth analyst",
    "data governance analyst",
)


def search_terms_for_role(requested_role: str) -> list[str]:
    """Return bounded query variants supported by existing role classification."""

    role = requested_role.strip()
    if normalize_text(role) == "data analyst":
        return [
            role,
            "Business Intelligence Analyst",
            "Reporting Analyst",
        ]
    return [role] if role else []


def deduplicate_jobs(
    jobs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    unique_jobs, _ = deduplicate_jobs_with_counts(jobs)
    return unique_jobs


def deduplicate_jobs_with_counts(
    jobs: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """
    Remove duplicate IDs and identical syndicated listings, reporting the
    duplicate source without changing the existing matching rules.

    The fingerprint fallback can occasionally merge two genuinely
    separate vacancies with identical titles, companies and locations.
    """

    seen_ids = set()
    seen_fingerprints = set()
    unique_jobs = []
    duplicate_job_id_count = 0
    duplicate_fingerprint_count = 0

    for job in jobs:
        job_id = str(job.get("job_id") or "").strip()

        if job_id and job_id in seen_ids:
            duplicate_job_id_count += 1
            continue

        fingerprint = job_fingerprint(job)

        if fingerprint in seen_fingerprints:
            duplicate_fingerprint_count += 1
            continue

        if job_id:
            seen_ids.add(job_id)

        seen_fingerprints.add(fingerprint)
        unique_jobs.append(job)

    return unique_jobs, {
        "duplicate_count": (
            duplicate_job_id_count + duplicate_fingerprint_count
        ),
        "duplicate_job_id_count": duplicate_job_id_count,
        "duplicate_fingerprint_count": duplicate_fingerprint_count,
    }


def classify_job(
    job: dict[str, Any],
    requested_role: str
) -> dict[str, str]:
    title = normalize_text(job.get("title", ""))
    role = normalize_text(requested_role)

    if not title:
        return {
            "classification": "excluded",
            "reason": "Missing job title"
        }

    # Direct match for the Data Analyst hiring market.
    if role == "data analyst":
        if "data analyst" in title:
            return {
                "classification": "direct",
                "reason": "Title explicitly contains Data Analyst"
            }

        # Related analytical job families, reported separately.
        if any(pattern in title for pattern in DATA_ANALYST_ADJACENT_TITLES):
            return {
                "classification": "adjacent",
                "reason": "Related analytical job family"
            }

        return {
            "classification": "excluded",
            "reason": "Does not match the requested role family"
        }

    # Conservative fallback for other requested roles.
    role_terms = set(role.split())
    title_terms = set(title.split())

    meaningful_terms = {
        term for term in role_terms if len(term) > 2
    }

    if meaningful_terms.intersection(title_terms):
        return {
            "classification": "direct",
            "reason": "Requested role keywords found in title"
        }

    return {
        "classification": "excluded",
        "reason": "No meaningful role keyword match"
    }


def process_jobs(
    jobs: list[dict[str, Any]],
    requested_role: str
) -> dict[str, Any]:

    unique_jobs, duplicate_counts = deduplicate_jobs_with_counts(jobs)

    direct_jobs = []
    adjacent_jobs = []
    excluded_jobs = []

    for job in unique_jobs:
        classification = classify_job(job, requested_role)

        enriched_job = {
            **job,
            "relevance": classification["classification"],
            "relevance_reason": classification["reason"]
        }

        if classification["classification"] == "direct":
            direct_jobs.append(enriched_job)

        elif classification["classification"] == "adjacent":
            adjacent_jobs.append(enriched_job)

        else:
            excluded_jobs.append(enriched_job)

    return {
        "retrieved_count": len(jobs),
        "unique_count": len(unique_jobs),
        **duplicate_counts,
        "unique_jobs": unique_jobs,
        "direct_count": len(direct_jobs),
        "adjacent_count": len(adjacent_jobs),
        "excluded_count": len(excluded_jobs),
        "jobs": direct_jobs + adjacent_jobs,
        "direct_jobs": direct_jobs,
        "adjacent_jobs": adjacent_jobs,
        "excluded_jobs": excluded_jobs
    }
