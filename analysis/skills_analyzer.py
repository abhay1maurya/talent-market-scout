import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from html.parser import HTMLParser
from typing import Any


SkillTaxonomy = Mapping[str, Mapping[str, Sequence[str]]]

TOP_SKILLS_PER_CATEGORY = 5

SKILL_TAXONOMY: dict[str, dict[str, tuple[str, ...]]] = {
    "Programming Languages": {
        "Python": ("python",),
        "Java": ("java",),
        "JavaScript": ("javascript", "js"),
        "TypeScript": ("typescript", "ts"),
        "Go": ("golang", "go language", "go programming"),
        "R": ("r", "r language", "r programming"),
        "C++": ("c++",),
        "C#": ("c#", "c sharp"),
        "Rust": ("rust",),
        "PHP": ("php",),
        "Ruby": ("ruby",),
        "Scala": ("scala",),
        "Kotlin": ("kotlin",),
        "Swift": ("swift",),
        "SQL": ("sql",),
    },
    "Data Analysis & Visualization": {
        "Data Analysis": ("data analysis",),
        "Data Visualization": ("data visualization", "data viz"),
        "Microsoft Excel": ("microsoft excel", "excel"),
        "Tableau": ("tableau",),
        "Power BI": ("power bi", "powerbi"),
        "Looker": ("looker",),
        "Qlik Sense": ("qlik sense",),
        "Matplotlib": ("matplotlib",),
        "Seaborn": ("seaborn",),
        "Plotly": ("plotly",),
    },
    "Machine Learning": {
        "Machine Learning": ("machine learning", "ml"),
        "scikit-learn": ("scikit-learn", "scikit learn", "sklearn"),
        "TensorFlow": ("tensorflow",),
        "PyTorch": ("pytorch",),
        "XGBoost": ("xgboost",),
        "Natural Language Processing": (
            "natural language processing",
            "nlp",
        ),
        "Computer Vision": ("computer vision",),
        "Deep Learning": ("deep learning",),
    },
    "Generative AI & LLMs": {
        "Generative AI": ("generative ai", "gen ai", "genai"),
        "Large Language Models": (
            "large language models",
            "large language model",
            "llms",
            "llm",
        ),
        "Prompt Engineering": ("prompt engineering",),
        "LangChain": ("langchain",),
        "LangGraph": ("langgraph",),
        "Retrieval-Augmented Generation": (
            "retrieval augmented generation",
            "retrieval-augmented generation",
            "rag",
        ),
    },
    "Cloud Platforms": {
        "Amazon Web Services": ("amazon web services", "aws"),
        "Microsoft Azure": ("microsoft azure", "azure"),
        "Google Cloud Platform": (
            "google cloud platform",
            "google cloud",
            "gcp",
        ),
    },
    "Databases": {
        "PostgreSQL": ("postgresql", "postgres"),
        "MySQL": ("mysql",),
        "Microsoft SQL Server": ("microsoft sql server", "sql server"),
        "MongoDB": ("mongodb", "mongo db"),
        "Redis": ("redis",),
        "Snowflake": ("snowflake",),
        "BigQuery": ("bigquery", "big query"),
        "Oracle Database": ("oracle database", "oracle db"),
        "DynamoDB": ("dynamodb", "dynamo db"),
    },
    "Data Engineering": {
        "Apache Spark": ("apache spark", "spark"),
        "PySpark": ("pyspark",),
        "Apache Kafka": ("apache kafka", "kafka"),
        "Apache Airflow": ("apache airflow", "airflow"),
        "dbt": ("dbt", "data build tool"),
        "ETL": ("etl", "extract transform load"),
        "Data Pipelines": ("data pipeline", "data pipelines"),
        "Data Warehousing": ("data warehouse", "data warehousing"),
    },
    "Frameworks & Tools": {
        "Pandas": ("pandas",),
        "NumPy": ("numpy",),
        "Hugging Face": ("hugging face", "huggingface"),
        "Docker": ("docker",),
        "Kubernetes": ("kubernetes", "k8s"),
        "Git": ("git",),
        "Jupyter": ("jupyter",),
        "FastAPI": ("fastapi", "fast api"),
        "Flask": ("flask",),
        "Django": ("django",),
        "React": ("react", "react.js", "reactjs"),
    },
    "Soft Skills": {
        "Communication": (
            "communication",
            "written communication",
            "verbal communication",
        ),
        "Collaboration": ("collaboration", "teamwork", "team work"),
        "Problem Solving": ("problem solving", "problem-solving"),
        "Critical Thinking": ("critical thinking",),
        "Leadership": ("leadership",),
        "Stakeholder Management": ("stakeholder management",),
        "Attention to Detail": ("attention to detail",),
    },
}


class _DescriptionTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._ignored_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._ignored_depth:
            self._ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth and data.strip():
            self.parts.append(data)


def _compile_alias(alias: str) -> re.Pattern[str]:
    words = re.split(r"\s+", alias.strip())
    expression = r"\s+".join(re.escape(word) for word in words)

    if alias.strip().casefold() == "r":
        expression += r"(?!\s*&\s*d\b)"

    return re.compile(
        rf"(?<![A-Za-z0-9_]){expression}(?![A-Za-z0-9_])",
        re.IGNORECASE,
    )


def _compile_taxonomy(
    taxonomy: SkillTaxonomy,
) -> dict[str, list[tuple[str, re.Pattern[str]]]]:
    compiled: dict[str, list[tuple[str, re.Pattern[str]]]] = {}
    seen_skills: set[str] = set()

    for category, skills in taxonomy.items():
        if not category.strip():
            raise ValueError("Skill taxonomy categories cannot be empty.")

        compiled[category] = []
        for skill_name, aliases in skills.items():
            normalized_name = skill_name.casefold()
            if not skill_name.strip():
                raise ValueError("Canonical skill names cannot be empty.")
            if normalized_name in seen_skills:
                raise ValueError(
                    f"Skill name appears in multiple categories: {skill_name}"
                )
            seen_skills.add(normalized_name)

            if isinstance(aliases, str):
                raise TypeError(
                    f"Aliases for {skill_name} must be a sequence of strings."
                )

            for alias in aliases:
                if not alias.strip():
                    raise ValueError(
                        f"Aliases for {skill_name} cannot be empty."
                    )
                compiled[category].append(
                    (skill_name, _compile_alias(alias))
                )

    return compiled


def _posting_text(posting: dict[str, Any]) -> str:
    title = posting.get("title")
    description = posting.get("description")
    text_parts = []
    if isinstance(title, str) and title.strip():
        text_parts.append(title)
    if isinstance(description, str) and description.strip():
        parser = _DescriptionTextParser()
        parser.feed(description)
        parser.close()
        text_parts.append(" ".join(parser.parts))
    return "\n".join(text_parts)


def _summarize_postings(
    postings: list[dict[str, Any]],
    compiled_taxonomy: dict[str, list[tuple[str, re.Pattern[str]]]],
) -> dict[str, Any]:
    posting_count = len(postings)
    skill_counts: dict[str, dict[str, int]] = defaultdict(
        lambda: defaultdict(int)
    )

    for posting in postings:
        text = _posting_text(posting)
        found_skills: set[tuple[str, str]] = set()

        for category, skills in compiled_taxonomy.items():
            for skill_name, pattern in skills:
                if pattern.search(text):
                    found_skills.add((category, skill_name))

        for category, skill_name in found_skills:
            skill_counts[category][skill_name] += 1

    skill_results = []
    for category, skills in skill_counts.items():
        for skill_name, count in skills.items():
            skill_results.append({
                "skill_name": skill_name,
                "skill_category": category,
                "posting_count": count,
                "frequency_percentage": round(
                    count / posting_count * 100,
                    2,
                ),
                "evidence_count": count,
            })

    skill_results.sort(
        key=lambda item: (
            -item["posting_count"],
            item["skill_category"].casefold(),
            item["skill_name"].casefold(),
        )
    )

    top_skills_by_category = {
        category: [
            skill
            for skill in skill_results
            if skill["skill_category"] == category
        ][:TOP_SKILLS_PER_CATEGORY]
        for category in compiled_taxonomy
    }

    return {
        "total_postings_analyzed": posting_count,
        "denominator": posting_count,
        "skills": skill_results,
        "top_skills_by_category": top_skills_by_category,
    }


def analyze_skills(
    direct_job_postings: list[dict[str, Any]],
    adjacent_job_postings: list[dict[str, Any]],
    taxonomy: SkillTaxonomy = SKILL_TAXONOMY,
) -> dict[str, Any]:
    """Extract and count known skills in direct and adjacent postings."""

    compiled_taxonomy = _compile_taxonomy(taxonomy)
    overall_postings = direct_job_postings + adjacent_job_postings

    direct_summary = _summarize_postings(
        direct_job_postings,
        compiled_taxonomy,
    )
    adjacent_summary = _summarize_postings(
        adjacent_job_postings,
        compiled_taxonomy,
    )
    overall_summary = _summarize_postings(
        overall_postings,
        compiled_taxonomy,
    )

    missing_text_count = sum(
        not _posting_text(posting)
        for posting in overall_postings
    )
    limitations = [
        "Extraction is limited to aliases in the configured taxonomy; "
        "unmatched skills may still be present in postings.",
        "Frequencies describe postings in the supplied sample and do not "
        "establish market-wide demand.",
    ]
    if missing_text_count:
        limitations.append(
            f"{missing_text_count} posting(s) had no usable title or description."
        )
    if not overall_postings:
        limitations.append(
            "No direct or adjacent postings were supplied for analysis."
        )

    return {
        "total_postings_analyzed": len(overall_postings),
        "direct_posting_count": len(direct_job_postings),
        "adjacent_posting_count": len(adjacent_job_postings),
        "denominators": {
            "direct": len(direct_job_postings),
            "adjacent": len(adjacent_job_postings),
            "overall": (
                "direct and adjacent postings combined "
                f"({len(overall_postings)} postings)"
            ),
        },
        "direct": direct_summary,
        "adjacent": adjacent_summary,
        "overall": overall_summary,
        "limitations": limitations,
        "methodology": (
            "Search posting titles and descriptions using case-insensitive "
            "aliases bounded by non-word characters. Each canonical skill is "
            "counted at most once per posting, even when multiple aliases or "
            "mentions match. Percentages use the posting count of the matching "
            "direct, adjacent, or combined sample as the denominator."
        ),
    }
