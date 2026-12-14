
import os
import json
import requests

from dotenv import load_dotenv
from langchain_core.tools import tool

load_dotenv()

ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID")
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY")
ADZUNA_COUNTRY = os.getenv("ADZUNA_COUNTRY", "in")


@tool
def search_jobs(
    role: str,
    location: str,
    results_per_page: int = 50,
    max_days_old: int = 30,
) -> str:
    """
    Search real job postings using the Adzuna Jobs API.

    Args:
        role: Job title or search keywords.
        location: City, state or region.
        results_per_page: Number of postings, maximum 50.
        max_days_old: Maximum age of postings in days.

    Returns:
        JSON containing job postings and total matching count.
    """

    if not ADZUNA_APP_ID or not ADZUNA_APP_KEY:
        return json.dumps({
            "error": "Adzuna API credentials are missing.",
            "jobs": []
        })

    if not role.strip() or not location.strip():
        return json.dumps({
            "error": "Role and location are required.",
            "jobs": []
        })

    results_per_page = max(
        1, min(results_per_page, 50)
    )

    max_days_old = max(
        1, min(max_days_old, 365)
    )

    url = (
        f"https://api.adzuna.com/v1/api/"
        f"jobs/{ADZUNA_COUNTRY}/search/1"
    )

    params = {
        "app_id": ADZUNA_APP_ID,
        "app_key": ADZUNA_APP_KEY,
        "what": role,
        "where": location,
        "results_per_page": results_per_page,
        "max_days_old": max_days_old,
        "sort_by": "date",
        "content-type": "application/json"
    }

    try:
        response = requests.get(
            url,
            params=params,
            timeout=30
        )

        response.raise_for_status()

        data = response.json()

        jobs = []

        for item in data.get("results", []):

            jobs.append({
                "job_id": str(item.get("id", "")),
                "title": item.get("title"),
                "company": item.get(
                    "company", {}
                ).get("display_name"),
                "location": item.get(
                    "location", {}
                ).get("display_name"),
                "description": item.get("description") or "",
                "salary_min": item.get("salary_min"),
                "salary_max": item.get("salary_max"),
                "created": item.get("created"),
                "job_url": item.get("redirect_url"),
                "category": item.get(
                    "category", {}
                ).get("label"),
                "contract_type": item.get("contract_type"),
                "contract_time": item.get("contract_time")
            })

        return json.dumps({
            "source": "Adzuna",
            "role": role,
            "location": location,
            "total_matches": data.get("count", 0),
            "retrieved_count": len(jobs),
            "jobs": jobs
        })

    except requests.Timeout:
        return json.dumps({
            "error": "Adzuna API request timed out.",
            "jobs": []
        })

    except requests.HTTPError as error:
        status = (
            error.response.status_code
            if error.response is not None
            else None
        )

        return json.dumps({
            "error": "Adzuna API returned an HTTP error.",
            "status_code": status,
            "jobs": []
        })

    except (requests.RequestException, ValueError):
        return json.dumps({
            "error": "Unable to retrieve valid job data.",
            "jobs": []
        })
