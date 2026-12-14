import re
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ReportModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class Confidence(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class HiringOutlookStatus(str, Enum):
    FAVOURABLE = "Favourable"
    COMPETITIVE = "Competitive"
    HARD_TO_FILL = "Hard to fill"


class MarketOverview(ReportModel):
    retrieved_postings: int | None = Field(default=None, ge=0)
    unique_postings: int | None = Field(default=None, ge=0)
    duplicate_postings: int | None = Field(default=None, ge=0)
    duplicate_job_id_count: int | None = Field(default=None, ge=0)
    duplicate_fingerprint_count: int | None = Field(default=None, ge=0)
    relevant_postings: int | None = Field(default=None, ge=0)
    direct_postings: int | None = Field(default=None, ge=0)
    adjacent_postings: int | None = Field(default=None, ge=0)
    excluded_postings: int | None = Field(default=None, ge=0)
    unclassified_postings: int = Field(default=0, ge=0)
    deduplication_methodology: str | None = None
    direct_percentage: float | None = Field(default=None, ge=0, le=100)
    adjacent_percentage: float | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def validate_market_counts_and_percentages(self) -> "MarketOverview":
        if (
            self.retrieved_postings is not None
            and self.unique_postings is not None
            and self.retrieved_postings < self.unique_postings
        ):
            raise ValueError(
                "Retrieved postings cannot be fewer than unique postings."
            )

        classification_counts = (
            self.direct_postings,
            self.adjacent_postings,
            self.excluded_postings,
            self.unclassified_postings,
        )
        if (
            self.unique_postings is not None
            and all(value is not None for value in classification_counts)
            and sum(classification_counts) != self.unique_postings
        ):
            raise ValueError(
                "Unique postings must equal direct, adjacent, excluded, and "
                "unclassified postings."
            )

        if (
            self.relevant_postings is not None
            and self.direct_postings is not None
            and self.adjacent_postings is not None
            and self.relevant_postings
            != self.direct_postings + self.adjacent_postings
        ):
            raise ValueError(
                "Relevant postings must equal direct plus adjacent postings."
            )

        duplicate_counts = (
            self.duplicate_job_id_count,
            self.duplicate_fingerprint_count,
        )
        if (
            self.duplicate_postings is not None
            and all(value is not None for value in duplicate_counts)
            and self.duplicate_postings != sum(duplicate_counts)
        ):
            raise ValueError(
                "Duplicate postings must equal ID and fingerprint duplicates."
            )

        if self.relevant_postings is not None:
            if self.relevant_postings == 0:
                if (
                    self.direct_percentage is not None
                    or self.adjacent_percentage is not None
                ):
                    raise ValueError(
                        "Relevance percentages are unavailable with no "
                        "relevant postings."
                    )
            elif self.direct_postings is not None and self.direct_percentage is not None:
                expected = round(
                    self.direct_postings / self.relevant_postings * 100,
                    2,
                )
                if self.direct_percentage != expected:
                    raise ValueError(
                        "Direct percentage must use relevant postings as "
                        "its denominator."
                    )
            if (
                self.relevant_postings > 0
                and self.adjacent_postings is not None
                and self.adjacent_percentage is not None
            ):
                expected = round(
                    self.adjacent_postings / self.relevant_postings * 100,
                    2,
                )
                if self.adjacent_percentage != expected:
                    raise ValueError(
                        "Adjacent percentage must use relevant postings as "
                        "its denominator."
                    )
        return self


class SalaryAnalysis(ReportModel):
    currency: str | None = None
    pay_period: str | None = None
    total_postings: int | None = Field(default=None, ge=0)
    disclosed_salary_count: int | None = Field(default=None, ge=0)
    undisclosed_salary_count: int | None = Field(default=None, ge=0)
    valid_salary_amount_count: int | None = Field(default=None, ge=0)
    median: float | None = Field(default=None, gt=0)
    p25: float | None = Field(default=None, gt=0)
    p75: float | None = Field(default=None, gt=0)
    salary_disclosure_percentage: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )
    usable_salary_count: int | None = Field(default=None, ge=0)
    excluded_salary_count: int | None = Field(default=None, ge=0)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_salary_statistics(self) -> "SalaryAnalysis":
        if self.total_postings is not None and any(
            value is None
            for value in (
                self.disclosed_salary_count,
                self.undisclosed_salary_count,
                self.valid_salary_amount_count,
                self.usable_salary_count,
                self.excluded_salary_count,
            )
        ):
            raise ValueError(
                "Salary counts must be present when the analyzed sample size "
                "is known."
            )
        if (
            self.total_postings is not None
            and self.disclosed_salary_count is not None
            and self.undisclosed_salary_count is not None
            and self.total_postings
            != self.disclosed_salary_count + self.undisclosed_salary_count
        ):
            raise ValueError(
                "Disclosed and undisclosed postings must equal the salary "
                "analysis sample size."
            )
        if (
            self.disclosed_salary_count is not None
            and self.usable_salary_count is not None
            and self.excluded_salary_count is not None
            and self.disclosed_salary_count
            != self.usable_salary_count + self.excluded_salary_count
        ):
            raise ValueError(
                "Usable and excluded salary counts must equal disclosed "
                "postings."
            )
        if (
            self.valid_salary_amount_count is not None
            and self.disclosed_salary_count is not None
            and self.valid_salary_amount_count > self.disclosed_salary_count
        ):
            raise ValueError(
                "Valid salary amounts cannot exceed salary disclosures."
            )
        if (
            self.valid_salary_amount_count is not None
            and self.usable_salary_count is not None
            and self.usable_salary_count > self.valid_salary_amount_count
        ):
            raise ValueError(
                "Comparable salary postings cannot exceed valid amounts."
            )
        if self.total_postings is not None:
            if self.total_postings == 0:
                if self.salary_disclosure_percentage is not None:
                    raise ValueError(
                        "Salary disclosure percentage is undefined for an "
                        "empty sample."
                    )
            elif self.salary_disclosure_percentage is None:
                raise ValueError(
                    "Salary disclosure percentage is required for a "
                    "non-empty analyzed sample."
                )
            elif self.disclosed_salary_count is not None:
                expected_percentage = round(
                    self.disclosed_salary_count / self.total_postings * 100,
                    2,
                )
                if self.salary_disclosure_percentage != expected_percentage:
                    raise ValueError(
                        "Salary disclosure percentage must use all analyzed "
                        "postings as its denominator."
                    )

        statistics = (self.median, self.p25, self.p75)
        if any(value is not None for value in statistics):
            if not all(value is not None for value in statistics):
                raise ValueError(
                    "Median, P25, and P75 must be provided together."
                )
            if not self.currency or not self.pay_period:
                raise ValueError(
                    "Salary statistics require currency and pay period."
                )
            if self.usable_salary_count is None or self.usable_salary_count < 2:
                raise ValueError(
                    "Salary statistics require at least two usable postings."
                )
            if not self.p25 <= self.median <= self.p75:
                raise ValueError(
                    "Salary statistics must satisfy P25 <= median <= P75."
                )
        return self


class SkillMetric(ReportModel):
    skill_name: str = Field(min_length=1)
    skill_category: str = Field(min_length=1)
    posting_count: int = Field(ge=1)
    frequency_percentage: float = Field(ge=0, le=100)
    evidence_count: int = Field(ge=1)


class SkillGroup(ReportModel):
    total_postings_analyzed: int = Field(ge=0)
    denominator: int = Field(ge=0)
    skills: list[SkillMetric] = Field(default_factory=list)
    top_skills_by_category: dict[str, list[SkillMetric]] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def validate_skill_denominators(self) -> "SkillGroup":
        if self.denominator != self.total_postings_analyzed:
            raise ValueError(
                "Skill frequency denominator must equal postings analyzed."
            )
        all_metrics = [
            *self.skills,
            *(
                metric
                for category_metrics in self.top_skills_by_category.values()
                for metric in category_metrics
            ),
        ]
        for skill in all_metrics:
            if skill.posting_count > self.denominator:
                raise ValueError(
                    "Skill posting count cannot exceed its sample denominator."
                )
            if skill.evidence_count != skill.posting_count:
                raise ValueError(
                    "Skill evidence count must equal its posting count."
                )
            expected_percentage = (
                round(skill.posting_count / self.denominator * 100, 2)
                if self.denominator
                else None
            )
            if (
                expected_percentage is None
                or skill.frequency_percentage != expected_percentage
            ):
                raise ValueError(
                    "Skill frequency must use its group's posting denominator."
                )
        return self


class SkillsAnalysis(ReportModel):
    total_postings_analyzed: int = Field(ge=0)
    direct_posting_count: int = Field(ge=0)
    adjacent_posting_count: int = Field(ge=0)
    direct: SkillGroup
    adjacent: SkillGroup
    overall: SkillGroup
    limitations: list[str] = Field(default_factory=list)
    methodology: str = ""

    @model_validator(mode="after")
    def validate_group_counts(self) -> "SkillsAnalysis":
        if self.direct_posting_count != self.direct.denominator:
            raise ValueError(
                "Direct skill denominator must equal direct posting count."
            )
        if self.adjacent_posting_count != self.adjacent.denominator:
            raise ValueError(
                "Adjacent skill denominator must equal adjacent posting count."
            )
        if (
            self.total_postings_analyzed
            != self.direct_posting_count + self.adjacent_posting_count
            or self.overall.denominator != self.total_postings_analyzed
        ):
            raise ValueError(
                "Overall skill denominator must equal direct plus adjacent "
                "postings."
            )
        return self


class SupportingEvidence(ReportModel):
    source: str = Field(min_length=1)
    metric: str = Field(min_length=1)
    value: str | int | float | None = None
    evidence_count: int = Field(ge=1)


class Insight(ReportModel):
    description: str = Field(min_length=1)
    evidence_count: int = Field(ge=1)
    confidence: Confidence
    supporting_evidence: list[SupportingEvidence] = Field(min_length=1)


class RecommendationItem(ReportModel):
    recommendation: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    evidence_count: int = Field(ge=1)
    supporting_evidence: list[SupportingEvidence] = Field(min_length=1)


class SalaryPositioning(ReportModel):
    currency: str = Field(min_length=3, max_length=3)
    pay_period: str = Field(min_length=1)
    lower_bound: float = Field(gt=0)
    upper_bound: float = Field(gt=0)
    usable_salary_count: int = Field(ge=2)
    rationale: str = Field(min_length=1)
    evidence_count: int = Field(ge=2)

    @model_validator(mode="after")
    def validate_bounds(self) -> "SalaryPositioning":
        if self.lower_bound > self.upper_bound:
            raise ValueError("Salary lower_bound cannot exceed upper_bound.")
        return self


class Recommendations(ReportModel):
    recommended_job_titles: list[RecommendationItem] = Field(
        default_factory=list
    )
    salary_positioning: SalaryPositioning | None = None
    skills_to_prioritize: list[RecommendationItem] = Field(
        default_factory=list
    )


class HiringOutlook(ReportModel):
    status: HiringOutlookStatus
    reason: str = Field(min_length=1)
    confidence: Confidence = Confidence.LOW
    provisional: bool = True
    supporting_evidence: list[SupportingEvidence] = Field(
        default_factory=list
    )


class SearchRun(ReportModel):
    attempt: int = Field(ge=1)
    role_searched: str | None = None
    location_searched: str | None = None
    api_total_matches: int | None = Field(default=None, ge=0)
    retrieved_count: int = Field(default=0, ge=0)
    new_unique_count: int = Field(default=0, ge=0)
    duplicate_count: int = Field(default=0, ge=0)
    duplicate_job_id_count: int = Field(default=0, ge=0)
    duplicate_fingerprint_count: int = Field(default=0, ge=0)
    retrieved_job_ids: list[str] = Field(default_factory=list)
    new_unique_job_ids: list[str] = Field(default_factory=list)
    error: str | None = None

    @model_validator(mode="after")
    def validate_retrieval_counts(self) -> "SearchRun":
        if self.duplicate_count != (
            self.duplicate_job_id_count
            + self.duplicate_fingerprint_count
        ):
            raise ValueError(
                "Duplicate count must equal ID and fingerprint duplicates."
            )
        if self.retrieved_count != self.new_unique_count + self.duplicate_count:
            raise ValueError(
                "Retrieved count must equal new unique and duplicate counts."
            )
        if len(self.retrieved_job_ids) > self.retrieved_count:
            raise ValueError("Retrieved ID count cannot exceed retrieved count.")
        if self.retrieved_job_ids and not set(
            self.new_unique_job_ids
        ).issubset(self.retrieved_job_ids):
            raise ValueError(
                "New unique job IDs must be present in retrieved job IDs."
            )
        return self


class RunNotes(ReportModel):
    original_request: str | None = None
    clarification_questions: list[str] = Field(default_factory=list)
    clarification_answers: dict[str, Any] = Field(default_factory=dict)
    search_attempts: int | None = Field(default=None, ge=0)
    search_runs: list[SearchRun] = Field(default_factory=list)
    postings_retrieved: int | None = Field(default=None, ge=0)
    postings_analyzed: int | None = Field(default=None, ge=0)
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class MarketReport(ReportModel):
    executive_summary: str = Field(min_length=1)
    market_overview: MarketOverview
    salary_analysis: SalaryAnalysis
    skills_analysis: SkillsAnalysis | None = None
    insights: list[Insight] = Field(default_factory=list)
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes

    @model_validator(mode="after")
    def validate_executive_summary_sentences(self) -> "MarketReport":
        sentences = [
            sentence
            for sentence in re.split(
                r"(?<=[.!?])\s+",
                self.executive_summary.strip(),
            )
            if sentence
        ]
        if not 2 <= len(sentences) <= 3:
            raise ValueError(
                "Executive summary must contain two or three sentences."
            )
        return self
