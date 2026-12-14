
from graph.workflow import build_graph

app = build_graph()

config = {
    "configurable": {
        "thread_id": "data-analyst-bangalore-test"
    }
}

initial_state = {
    "role": "Data Analyst",
    "location": "Bangalore",
    "seniority": "Any",
    "work_mode": "Any",
    "currency": "INR",
    "additional_details": ""
}

print("STARTING TALENT MARKET SCOUT\n")

result = app.invoke(initial_state, config=config)

print("\n========== RELEVANCE SUMMARY ==========")

print("Raw postings:", len(result.get("raw_job_postings", [])))
print("Direct matches:", len(result.get("direct_job_postings", [])))
print("Adjacent matches:", len(result.get("adjacent_job_postings", [])))
print("Excluded:", result.get("excluded_job_count", 0))

print("\nDIRECT MATCHES")
for job in result.get("direct_job_postings", []):
    print("-", job["title"], "|", job["company"])

print("\nADJACENT MATCHES")
for job in result.get("adjacent_job_postings", []):
    print("-", job["title"], "|", job["company"])

print("\nSEARCH ATTEMPTS:", result.get("search_attempts", 0))
print("RETRIES:", result.get("retry_count", 0))
