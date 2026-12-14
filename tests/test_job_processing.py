from tools.job_processing import (
    deduplicate_jobs,
    deduplicate_jobs_with_counts,
    process_jobs,
)


def test_deduplication_counts_id_and_fingerprint_matches_separately():
    jobs = [
        {
            "job_id": "id-1",
            "title": "Data Analyst",
            "company": "Example",
            "location": "Delhi",
        },
        {
            "job_id": "id-1",
            "title": "Different title",
            "company": "Different company",
            "location": "Delhi",
        },
        {
            "job_id": "id-2",
            "title": "DATA-ANALYST",
            "company": "Example",
            "location": "Delhi",
        },
        {
            "job_id": "id-3",
            "title": "Data Analyst",
            "company": "Other Company",
            "location": "Delhi",
        },
        {
            "title": "Reporting Analyst",
            "company": "Example",
            "location": "Delhi",
        },
        {
            "title": "Reporting-Analyst",
            "company": "Example",
            "location": "Delhi",
        },
    ]

    unique_jobs, counts = deduplicate_jobs_with_counts(jobs)

    assert len(unique_jobs) == 3
    assert counts == {
        "duplicate_count": 3,
        "duplicate_job_id_count": 1,
        "duplicate_fingerprint_count": 2,
    }
    assert deduplicate_jobs(jobs) == unique_jobs
    assert process_jobs(jobs, "Data Analyst")["duplicate_fingerprint_count"] == 2
