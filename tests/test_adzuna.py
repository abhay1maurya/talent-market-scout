import os
import requests
from dotenv import load_dotenv

load_dotenv()

app_id = os.getenv("ADZUNA_APP_ID")
app_key = os.getenv("ADZUNA_APP_KEY")
country = os.getenv("ADZUNA_COUNTRY", "in")

if not app_id or not app_key:
    raise ValueError("Adzuna credentials missing in .env")

url = (
    f"https://api.adzuna.com/v1/api/"
    f"jobs/{country}/search/1"
)

params = {
    "app_id": app_id,
    "app_key": app_key,
    "what": "Data Analyst",
    "where": "Bangalore",
    "results_per_page": 5,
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

    jobs = data.get("results", [])

    print(f"Total matching jobs: {data.get('count', 0)}")
    print(f"Jobs retrieved: {len(jobs)}")

    for index, job in enumerate(jobs, start=1):
        print(f"\nJob {index}")
        print("Title:", job.get("title"))
        print("Company:", job.get("company", {}).get("display_name"))
        print("Location:", job.get("location", {}).get("display_name"))
        print("Salary:", job.get("salary_min"), "-", job.get("salary_max"))
        print("URL:", job.get("redirect_url"))

except requests.RequestException as error:
    print("Adzuna API request failed:", error)