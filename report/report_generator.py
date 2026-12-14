import re
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from schemas.market_report import (
    Confidence,
    HiringOutlook,
    HiringOutlookStatus,
    Insight,
    MarketOverview,
    MarketReport,
    RecommendationItem,
    Recommendations,
    RunNotes,
    SalaryAnalysis,
    SalaryPositioning,
    SearchRun,
    SkillGroup,
    SkillsAnalysis,
    SupportingEvidence,
)


CONFIDENCE_HIGH_MINIMUM = 10
CONFIDENCE_MEDIUM_MINIMUM = 3
MAX_RECOMMENDED_SKILLS = 5
MAX_INSIGHT_SKILLS = 3


def _as_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise TypeError(f"{label} must be a mapping.")
    return value


def _confidence_for_evidence(evidence_count: int) -> Confidence:
    if evidence_count >= CONFIDENCE_HIGH_MINIMUM:
        return Confidence.HIGH
    if evidence_count >= CONFIDENCE_MEDIUM_MINIMUM:
        return Confidence.MEDIUM
    return Confidence.LOW


def _optional_text(value: Any, label: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a string when provided.")
    return value


def _string_list(value: Any, label: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise TypeError(f"{label} must be a sequence of strings.")
    if not all(isinstance(item, str) for item in value):
        raise TypeError(f"{label} must contain only strings.")
    return list(value)


def _evidence(
    source: str,
    metric: str,
    value: str | int | float,
    evidence_count: int,
) -> SupportingEvidence:
    return SupportingEvidence(
        source=source,
        metric=metric,
        value=value,
        evidence_count=evidence_count,
    )


def _market_overview(
    market_analysis: Mapping[str, Any],
    limitations: list[str],
) -> MarketOverview:
    counts = _as_mapping(market_analysis.get("counts"), "market counts")
    distribution = _as_mapping(
        market_analysis.get("relevance_distribution"),
        "market relevance distribution",
    )
    direct_distribution = _as_mapping(
        distribution.get("direct"),
        "direct relevance distribution",
    )
    adjacent_distribution = _as_mapping(
        distribution.get("adjacent"),
        "adjacent relevance distribution",
    )

    if not counts:
        limitations.append("Market posting counts were not supplied.")
    if not distribution:
        limitations.append("Market relevance percentages were not supplied.")
    if counts.get("unclassified", 0):
        limitations.append(
            f"{counts['unclassified']} unique posting(s) had no classification."
        )

    return MarketOverview(
        retrieved_postings=counts.get("retrieved"),
        unique_postings=counts.get("unique"),
        duplicate_postings=counts.get("duplicate_count"),
        duplicate_job_id_count=counts.get("duplicate_job_id_count"),
        duplicate_fingerprint_count=counts.get(
            "duplicate_fingerprint_count"
        ),
        relevant_postings=counts.get("relevant"),
        direct_postings=counts.get("direct"),
        adjacent_postings=counts.get("adjacent"),
        excluded_postings=counts.get("excluded"),
        unclassified_postings=counts.get("unclassified", 0),
        deduplication_methodology=market_analysis.get(
            "deduplication_methodology"
        ),
        direct_percentage=direct_distribution.get("percentage"),
        adjacent_percentage=adjacent_distribution.get("percentage"),
    )


def _salary_analysis(
    salary_data: Mapping[str, Any],
    limitations: list[str],
) -> SalaryAnalysis:
    if not salary_data:
        limitations.append(
            "Salary analysis output was not supplied; salary statistics "
            "are unavailable."
        )

    salary_limitations = _string_list(
        salary_data.get("limitations"),
        "salary limitations",
    )
    if not salary_data and not salary_limitations:
        salary_limitations = [
            "Salary analysis output was not supplied; statistics are unavailable."
        ]
    limitations.extend(salary_limitations)

    total_postings = salary_data.get("total_postings")
    disclosed_salary_count = salary_data.get("disclosed_salary_count")
    undisclosed_salary_count = salary_data.get("undisclosed_salary_count")
    valid_salary_amount_count = salary_data.get(
        "valid_salary_amount_count"
    )
    usable_salary_count = salary_data.get("usable_salary_count")
    excluded_salary_count = salary_data.get("excluded_salary_count")
    disclosure_percentage = salary_data.get("salary_disclosure_percentage")

    if total_postings == 0:
        disclosure_percentage = None
        if disclosed_salary_count is None:
            disclosed_salary_count = 0
        if undisclosed_salary_count is None:
            undisclosed_salary_count = 0
        if valid_salary_amount_count is None:
            valid_salary_amount_count = 0
        if usable_salary_count is None:
            usable_salary_count = 0
        if excluded_salary_count is None:
            excluded_salary_count = 0

    if total_postings is not None and disclosed_salary_count is not None:
        if undisclosed_salary_count is None:
            undisclosed_salary_count = total_postings - disclosed_salary_count
        if disclosed_salary_count == 0:
            if valid_salary_amount_count is None:
                valid_salary_amount_count = 0
            if usable_salary_count is None:
                usable_salary_count = 0
            if excluded_salary_count is None:
                excluded_salary_count = 0

    if (
        total_postings
        and disclosed_salary_count is not None
        and disclosure_percentage is None
    ):
        disclosure_percentage = round(
            disclosed_salary_count / total_postings * 100,
            2,
        )

    return SalaryAnalysis(
        currency=salary_data.get("currency"),
        pay_period=salary_data.get("pay_period"),
        total_postings=total_postings,
        disclosed_salary_count=disclosed_salary_count,
        undisclosed_salary_count=undisclosed_salary_count,
        valid_salary_amount_count=valid_salary_amount_count,
        median=salary_data.get("median"),
        p25=salary_data.get("p25"),
        p75=salary_data.get("p75"),
        salary_disclosure_percentage=disclosure_percentage,
        usable_salary_count=usable_salary_count,
        excluded_salary_count=excluded_salary_count,
        limitations=salary_limitations,
    )


def _skills_analysis(
    skills_data: Mapping[str, Any],
    limitations: list[str],
) -> SkillsAnalysis | None:
    if not skills_data:
        limitations.append(
            "Skills analysis output was not supplied; skills are unavailable."
        )
        return None

    group_fields = (
        "total_postings_analyzed",
        "denominator",
        "skills",
        "top_skills_by_category",
    )
    groups: dict[str, SkillGroup] = {}

    for group_name in ("direct", "adjacent", "overall"):
        raw_group = skills_data.get(group_name)
        if not isinstance(raw_group, Mapping):
            limitations.append(
                f"Skills analysis omitted the {group_name} results."
            )
            return None
        if any(field not in raw_group for field in group_fields):
            limitations.append(
                f"Skills analysis {group_name} results were incomplete."
            )
            return None

        groups[group_name] = SkillGroup.model_validate({
            field: raw_group[field]
            for field in group_fields
        })

    skill_limitations = _string_list(
        skills_data.get("limitations"),
        "skills limitations",
    )
    limitations.extend(skill_limitations)

    return SkillsAnalysis(
        total_postings_analyzed=skills_data.get(
            "total_postings_analyzed",
            groups["overall"].total_postings_analyzed,
        ),
        direct_posting_count=skills_data.get(
            "direct_posting_count",
            groups["direct"].total_postings_analyzed,
        ),
        adjacent_posting_count=skills_data.get(
            "adjacent_posting_count",
            groups["adjacent"].total_postings_analyzed,
        ),
        direct=groups["direct"],
        adjacent=groups["adjacent"],
        overall=groups["overall"],
        limitations=skill_limitations,
        methodology=skills_data.get("methodology", ""),
    )


def _make_insights(
    market: MarketOverview,
    salary: SalaryAnalysis,
    skills: SkillsAnalysis | None,
) -> list[Insight]:
    insights: list[Insight] = []
    direct_count = market.direct_postings
    adjacent_count = market.adjacent_postings

    if direct_count is not None and adjacent_count is not None:
        relevant_count = direct_count + adjacent_count
        if relevant_count:
            insights.append(Insight(
                description=(
                    f"The retrieved relevant sample contains {direct_count} "
                    f"direct and {adjacent_count} adjacent postings."
                ),
                evidence_count=relevant_count,
                confidence=_confidence_for_evidence(relevant_count),
                supporting_evidence=[
                    _evidence(
                        "market_analysis.counts",
                        "Direct and adjacent posting counts",
                        f"{direct_count} direct; {adjacent_count} adjacent",
                        relevant_count,
                    )
                ],
            ))

    if (
        salary.median is not None
        and salary.p25 is not None
        and salary.p75 is not None
        and salary.usable_salary_count is not None
        and salary.currency
        and salary.pay_period
    ):
        insights.append(Insight(
            description=(
                f"The median posting midpoint is {salary.currency} "
                f"{salary.median:,.2f} per {salary.pay_period} across "
                f"{salary.usable_salary_count} usable postings."
            ),
            evidence_count=salary.usable_salary_count,
            confidence=_confidence_for_evidence(salary.usable_salary_count),
            supporting_evidence=[
                _evidence(
                    "salary_analysis",
                    "Median posting midpoint",
                    f"{salary.currency} {salary.median:,.2f} per {salary.pay_period}",
                    salary.usable_salary_count,
                ),
                _evidence(
                    "salary_analysis",
                    "P25-P75 posting midpoint range",
                    f"{salary.p25:,.2f} to {salary.p75:,.2f}",
                    salary.usable_salary_count,
                ),
            ],
        ))

    if skills is not None:
        direct_denominator = skills.direct.denominator
        for skill in skills.direct.skills[:MAX_INSIGHT_SKILLS]:
            insights.append(Insight(
                description=(
                    f"{skill.skill_name} appeared in {skill.posting_count} "
                    f"of {direct_denominator} direct postings."
                ),
                evidence_count=skill.evidence_count,
                confidence=_confidence_for_evidence(skill.evidence_count),
                supporting_evidence=[
                    _evidence(
                        "skills_analysis.direct",
                        f"{skill.skill_name} posting frequency",
                        (
                            f"{skill.posting_count} of {direct_denominator} "
                            f"({skill.frequency_percentage:.2f}%)"
                        ),
                        skill.evidence_count,
                    )
                ],
            ))

    return insights


def _recommendations(
    salary: SalaryAnalysis,
    skills: SkillsAnalysis | None,
    run_context: Mapping[str, Any],
    limitations: list[str],
) -> Recommendations:
    titles: Counter[str] = Counter()
    display_titles: dict[str, str] = {}
    direct_postings = run_context.get("direct_job_postings", [])
    if isinstance(direct_postings, (str, bytes)) or not isinstance(
        direct_postings,
        Sequence,
    ):
        raise TypeError("run_context.direct_job_postings must be a sequence.")

    for posting in direct_postings:
        posting_data = _as_mapping(posting, "direct job posting")
        title = posting_data.get("title")
        if isinstance(title, str) and title.strip():
            display_title = title.strip()
            normalized_title = re.sub(
                r"[\W_]+",
                " ",
                display_title.casefold(),
            ).strip()
            if normalized_title:
                titles[normalized_title] += 1
                display_titles.setdefault(normalized_title, display_title)

    title_recommendations = [
        RecommendationItem(
            recommendation=display_titles[normalized_title],
            reason=(
                f"This title appeared in {count} observed direct posting(s); "
                "use it as a market-observed title variant."
            ),
            evidence_count=count,
            supporting_evidence=[
                _evidence(
                    "run_context.direct_job_postings",
                    "Observed direct posting title count",
                    display_titles[normalized_title],
                    count,
                )
            ],
        )
        for normalized_title, count in sorted(
            titles.items(),
            key=lambda item: (-item[1], item[0]),
        )[:3]
    ]

    if not title_recommendations:
        requested_role = run_context.get("role")
        if isinstance(requested_role, str) and requested_role.strip():
            title_recommendations.append(RecommendationItem(
                recommendation=requested_role.strip(),
                reason=(
                    "This is the role supplied in the hiring request, not a "
                    "market-tested title recommendation."
                ),
                evidence_count=1,
                supporting_evidence=[
                    _evidence(
                        "run_context.role",
                        "Requested hiring role",
                        requested_role.strip(),
                        1,
                    )
                ],
            ))
        else:
            limitations.append(
                "No observed direct titles or requested role were supplied; "
                "job-title recommendations are unavailable."
            )

    salary_positioning = None
    if (
        salary.currency
        and salary.pay_period
        and salary.p25 is not None
        and salary.p75 is not None
        and salary.usable_salary_count is not None
        and salary.usable_salary_count >= 2
    ):
        salary_positioning = SalaryPositioning(
            currency=salary.currency,
            pay_period=salary.pay_period,
            lower_bound=salary.p25,
            upper_bound=salary.p75,
            usable_salary_count=salary.usable_salary_count,
            rationale=(
                "Use the observed P25-P75 posting-midpoint range as a "
                "market reference; it is not a compensation guarantee."
            ),
            evidence_count=salary.usable_salary_count,
        )

    skill_recommendations = []
    if skills is not None:
        for skill in skills.direct.skills[:MAX_RECOMMENDED_SKILLS]:
            skill_recommendations.append(RecommendationItem(
                recommendation=skill.skill_name,
                reason=(
                    f"Observed in {skill.posting_count} of "
                    f"{skills.direct.denominator} direct postings "
                    f"({skill.frequency_percentage:.2f}%). This is sample "
                    "frequency, not a verified qualification requirement."
                ),
                evidence_count=skill.evidence_count,
                supporting_evidence=[
                    _evidence(
                        "skills_analysis.direct",
                        f"{skill.skill_name} posting frequency",
                        (
                            f"{skill.posting_count} of "
                            f"{skills.direct.denominator} "
                            f"({skill.frequency_percentage:.2f}%)"
                        ),
                        skill.evidence_count,
                    )
                ],
            ))

    return Recommendations(
        recommended_job_titles=title_recommendations,
        salary_positioning=salary_positioning,
        skills_to_prioritize=skill_recommendations,
    )


def _summary_sentence(
    market: MarketOverview,
    salary: SalaryAnalysis,
    skills: SkillsAnalysis | None,
) -> str:
    if (
        market.retrieved_postings is not None
        and market.unique_postings is not None
        and market.direct_postings is not None
        and market.adjacent_postings is not None
    ):
        if market.duplicate_postings is not None:
            market_sentence = (
                f"The search retrieved {market.retrieved_postings} postings "
                f"and removed {market.duplicate_postings} duplicates, leaving "
                f"{market.unique_postings} unique listings, including "
                f"{market.direct_postings} direct and "
                f"{market.adjacent_postings} adjacent matches."
            )
        else:
            market_sentence = (
                f"The search retrieved {market.retrieved_postings} postings, "
                f"including {market.direct_postings} direct and "
                f"{market.adjacent_postings} adjacent matches across "
                f"{market.unique_postings} unique listings."
            )
    else:
        market_sentence = "Market posting counts were not supplied."

    if (
        salary.median is not None
        and salary.p25 is not None
        and salary.p75 is not None
        and salary.currency
        and salary.pay_period
        and salary.usable_salary_count is not None
    ):
        salary_sentence = (
            f"Across {salary.usable_salary_count} usable salary postings, "
            f"the median midpoint was {salary.currency} "
            f"{salary.median:,.2f} per {salary.pay_period}, with P25-P75 "
            f"from {salary.p25:,.2f} to {salary.p75:,.2f}."
        )
    else:
        if salary.total_postings == 0:
            salary_sentence = (
                "No postings were available for salary analysis, so salary "
                "statistics are unavailable."
            )
        elif (
            salary.total_postings is not None
            and salary.disclosed_salary_count is not None
            and salary.valid_salary_amount_count is not None
            and salary.usable_salary_count is not None
        ):
            salary_sentence = (
                f"Salary was disclosed in {salary.disclosed_salary_count} of "
                f"{salary.total_postings} analyzed postings; "
                f"{salary.valid_salary_amount_count} had valid amounts and "
                f"{salary.usable_salary_count} had comparable currency and "
                "pay-period data, so salary statistics are unavailable."
            )
        else:
            reason = (
                salary.limitations[0].rstrip(".")
                if salary.limitations
                else "comparable salary data was unavailable"
            )
            salary_sentence = (
                f"Salary statistics are unavailable because {reason}."
            )

    if skills is None:
        skills_sentence = "Skills analysis was not supplied."
    elif skills.direct.skills:
        top_posting_count = skills.direct.skills[0].posting_count
        top_skills = [
            skill.skill_name
            for skill in skills.direct.skills
            if skill.posting_count == top_posting_count
        ]
        if len(top_skills) == 1:
            skills_sentence = (
                f"The most frequent recognized direct-sample skill was "
                f"{top_skills[0]}, found in {top_posting_count} of "
                f"{skills.direct.denominator} postings "
                f"({skills.direct.skills[0].frequency_percentage:.2f}%)."
            )
        else:
            skills_sentence = (
                "The most frequent recognized direct-sample skills were "
                f"{', '.join(top_skills)}, each found in "
                f"{top_posting_count} of {skills.direct.denominator} postings."
            )
    else:
        skills_sentence = (
            f"No configured taxonomy skill was identified in "
            f"{skills.direct.denominator} direct postings."
        )

    return " ".join((market_sentence, salary_sentence, skills_sentence))


def generate_report(
    market_analysis: Mapping[str, Any] | None,
    salary_analysis: Mapping[str, Any] | None,
    skills_analysis: Mapping[str, Any] | None,
    run_context: Mapping[str, Any] | None = None,
) -> MarketReport:
    """Build a validated, evidence-grounded report from analyzer outputs."""

    market_data = _as_mapping(market_analysis, "market_analysis")
    salary_data = _as_mapping(salary_analysis, "salary_analysis")
    skills_data = _as_mapping(skills_analysis, "skills_analysis")
    context = _as_mapping(run_context, "run_context")
    limitations: list[str] = []

    market = _market_overview(market_data, limitations)
    salary = _salary_analysis(salary_data, limitations)
    skills = _skills_analysis(skills_data, limitations)
    insights = _make_insights(market, salary, skills)
    recommendations = _recommendations(
        salary,
        skills,
        context,
        limitations,
    )

    if not context.get("original_request"):
        limitations.append(
            "Original free-text request was not supplied to the report generator."
        )

    raw_postings = context.get("raw_job_postings")
    retrieved_count = market.retrieved_postings
    if retrieved_count is None and isinstance(raw_postings, Sequence):
        retrieved_count = len(raw_postings)

    analyzed_count = (
        skills.total_postings_analyzed
        if skills is not None
        else None
    )
    if (
        analyzed_count is None
        and market.direct_postings is not None
        and market.adjacent_postings is not None
    ):
        analyzed_count = market.direct_postings + market.adjacent_postings

    raw_search_runs = context.get("search_runs", [])
    if isinstance(raw_search_runs, (str, bytes)) or not isinstance(
        raw_search_runs,
        Sequence,
    ):
        raise TypeError("run_context.search_runs must be a sequence.")
    search_runs = [
        SearchRun.model_validate(search_run)
        for search_run in raw_search_runs
    ]

    search_attempts = context.get("search_attempts")
    if search_attempts is None and "search_runs" in context:
        search_attempts = len(search_runs)

    assumptions = _string_list(
        context.get("assumptions"),
        "run_context.assumptions",
    )
    assumptions.extend([
        "Supplied direct and adjacent classifications are treated as authoritative.",
        (
            "Confidence labels reflect evidence counts only: High for 10 or "
            "more postings, Medium for 3 to 9, and Low for 1 to 2."
        ),
        (
            "Posting counts do not measure candidate supply or hiring outcomes; "
            "the required outlook enum therefore uses a provisional, low-confidence "
            "Competitive fallback rather than inferring a market-wide condition."
        ),
    ])
    limitations.append(
        "The required hiring-outlook enum has no insufficient-evidence option; "
        "Competitive is a provisional placeholder, not a market-wide conclusion."
    )

    run_notes = RunNotes(
        original_request=_optional_text(
            context.get("original_request"),
            "run_context.original_request",
        ),
        clarification_questions=_string_list(
            context.get("clarification_questions"),
            "run_context.clarification_questions",
        ),
        clarification_answers=context.get("clarification_answers", {}),
        search_attempts=search_attempts,
        search_runs=search_runs,
        postings_retrieved=retrieved_count,
        postings_analyzed=analyzed_count,
        assumptions=assumptions,
        limitations=list(dict.fromkeys(limitations)),
        errors=_string_list(context.get("errors"), "run_context.errors"),
    )

    relevant_count = (
        (market.direct_postings or 0) + (market.adjacent_postings or 0)
    )
    outlook_evidence = []
    if relevant_count:
        outlook_evidence.append(_evidence(
            "market_analysis.counts",
            "Retrieved relevant posting sample size",
            relevant_count,
            relevant_count,
        ))
    outlook = HiringOutlook(
        status=HiringOutlookStatus.COMPETITIVE,
        reason=(
            "The supplied data describes job postings but not candidate supply "
            "or hiring outcomes, so it cannot establish a market-wide hiring "
            "condition. Under the documented residual rule, Competitive is "
            "provisional with Low confidence when neither Favourable nor Hard "
            "to fill is supported."
        ),
        confidence=Confidence.LOW,
        provisional=True,
        supporting_evidence=outlook_evidence,
    )

    return MarketReport(
        executive_summary=_summary_sentence(market, salary, skills),
        market_overview=market,
        salary_analysis=salary,
        skills_analysis=skills,
        insights=insights,
        recommendations=recommendations,
        hiring_outlook=outlook,
        run_notes=run_notes,
    )


def report_to_json(report: MarketReport) -> str:
    """Serialize a validated market report as JSON."""

    return report.model_dump_json(indent=2)


def _markdown_cell(value: Any) -> str:
    if value is None:
        return "Not available"
    return str(value).replace("|", r"\|").replace("\n", " ")


def _markdown_fraction(count: int | None, total: int | None) -> str:
    if count is None or total is None or total == 0:
        return "Not available"
    return f"{count} of {total}"


def _render_skill_group(label: str, group: SkillGroup) -> list[str]:
    lines = [
        f"### {label}",
        f"Postings analyzed: {group.total_postings_analyzed}",
    ]
    if not group.skills:
        lines.append("No configured taxonomy skills were identified.")
        return lines

    lines.extend([
        "",
        "| Skill | Category | Posting count | Frequency |",
        "| --- | --- | ---: | ---: |",
    ])
    for skill in group.skills:
        lines.append(
            f"| {_markdown_cell(skill.skill_name)} "
            f"| {_markdown_cell(skill.skill_category)} "
            f"| {skill.posting_count} "
            f"| {skill.frequency_percentage:.2f}% |"
        )
    return lines


def report_to_markdown(report: MarketReport) -> str:
    """Render a validated market report as readable Markdown."""

    market = report.market_overview
    salary = report.salary_analysis
    disclosure_rate = (
        "N/A"
        if (
            salary.total_postings == 0
            or salary.salary_disclosure_percentage is None
        )
        else f"{salary.salary_disclosure_percentage:.2f}%"
    )
    disclosure_summary = (
        "Salary disclosed postings: "
        f"{_markdown_cell(salary.disclosed_salary_count)} of "
        f"{_markdown_cell(salary.total_postings)}; "
        f"disclosure rate: {disclosure_rate}."
    )
    lines = [
        "# Talent Market Scout Report",
        "",
        "## Executive Summary",
        "",
        report.executive_summary,
        "",
        "## Market Overview",
        "",
        "| Measure | Value |",
        "| --- | ---: |",
        f"| Retrieved postings | {_markdown_cell(market.retrieved_postings)} |",
        f"| Unique postings | {_markdown_cell(market.unique_postings)} |",
        f"| Duplicates removed | {_markdown_cell(market.duplicate_postings)} |",
        f"| Relevant postings | {_markdown_cell(market.relevant_postings)} |",
        f"| Direct postings | {_markdown_cell(market.direct_postings)} |",
        f"| Adjacent postings | {_markdown_cell(market.adjacent_postings)} |",
        f"| Excluded postings | {_markdown_cell(market.excluded_postings)} |",
        f"| Unclassified postings | {_markdown_cell(market.unclassified_postings)} |",
        f"| Direct share | {_markdown_cell(market.direct_percentage)}% |",
        f"| Adjacent share | {_markdown_cell(market.adjacent_percentage)}% |",
        "",
        "## Salary Analysis",
        "",
    ]

    if (
        salary.median is not None
        and salary.p25 is not None
        and salary.p75 is not None
    ):
        lines.extend([
            disclosure_summary,
            (
                "Valid salary amounts: "
                f"{_markdown_fraction(salary.valid_salary_amount_count, salary.total_postings)}"
            ),
            (
                "Comparable currency/pay-period postings: "
                f"{_markdown_fraction(salary.usable_salary_count, salary.total_postings)}"
            ),
            (
                "Disclosed salaries excluded from statistics: "
                f"{_markdown_fraction(salary.excluded_salary_count, salary.disclosed_salary_count)}"
            ),
            (
                f"Currency and period: {salary.currency} per "
                f"{salary.pay_period}"
            ),
            f"Median: {salary.median:,.2f}",
            f"P25-P75: {salary.p25:,.2f} - {salary.p75:,.2f}",
        ])
    else:
        lines.append("Comparable salary statistics are unavailable.")
        lines.append(disclosure_summary)
        if salary.total_postings == 0:
            lines.append(
                "No relevant postings were available for salary analysis. "
                "The zero denominator makes the disclosure rate N/A; this "
                "is distinct from a non-empty sample with zero salary "
                "disclosures."
            )
        lines.append(
            "Valid salary amounts: "
            f"{_markdown_fraction(salary.valid_salary_amount_count, salary.total_postings)}"
        )
        lines.append(
            "Comparable currency/pay-period postings: "
            f"{_markdown_fraction(salary.usable_salary_count, salary.total_postings)}"
        )
        lines.append(
            "Disclosed salaries excluded from statistics: "
            f"{_markdown_fraction(salary.excluded_salary_count, salary.disclosed_salary_count)}"
        )
    for limitation in salary.limitations:
        lines.append(f"- Limitation: {limitation}")

    lines.extend(["", "## Skills Analysis", ""])
    if report.skills_analysis is None:
        lines.append("Skills analysis was not supplied.")
    else:
        lines.extend(_render_skill_group(
            "Direct postings",
            report.skills_analysis.direct,
        ))
        lines.append("")
        lines.extend(_render_skill_group(
            "Adjacent postings",
            report.skills_analysis.adjacent,
        ))
        lines.append("")
        lines.extend(_render_skill_group(
            "Combined direct and adjacent postings",
            report.skills_analysis.overall,
        ))

    lines.extend(["", "## Insights", ""])
    if not report.insights:
        lines.append("No evidence-backed insights were available.")
    for insight in report.insights:
        lines.append(
            f"- **{insight.confidence.value}** (evidence: "
            f"{insight.evidence_count}): {insight.description}"
        )

    lines.extend(["", "## Recommendations", ""])
    if report.recommendations.recommended_job_titles:
        lines.append("### Job titles")
        for item in report.recommendations.recommended_job_titles:
            lines.append(
                f"- {item.recommendation}: {item.reason} "
                f"(evidence: {item.evidence_count})"
            )
    else:
        lines.append("No evidence-backed job-title recommendation was available.")

    positioning = report.recommendations.salary_positioning
    if positioning is None:
        lines.append("Salary positioning: unavailable from the supplied data.")
    else:
        lines.append(
            f"Salary positioning: {positioning.currency} "
            f"{positioning.lower_bound:,.2f} - {positioning.upper_bound:,.2f} "
            f"per {positioning.pay_period}. {positioning.rationale} "
            f"(evidence: {positioning.evidence_count})"
        )

    if report.recommendations.skills_to_prioritize:
        lines.append("### Skills to prioritize")
        for item in report.recommendations.skills_to_prioritize:
            lines.append(
                f"- {item.recommendation}: {item.reason} "
                f"(evidence: {item.evidence_count})"
            )
    else:
        lines.append("No skills could be prioritized from direct postings.")

    outlook = report.hiring_outlook
    lines.extend([
        "",
        "## Hiring Outlook",
        "",
        (
            f"**{outlook.status.value}** "
            f"({'provisional, ' if outlook.provisional else ''}"
            f"{outlook.confidence.value} confidence) — {outlook.reason}"
        ),
    ])
    for evidence in outlook.supporting_evidence:
        lines.append(
            f"- Evidence: {evidence.metric} = {_markdown_cell(evidence.value)} "
            f"(count: {evidence.evidence_count})"
        )

    notes = report.run_notes
    lines.extend([
        "",
        "## Run Notes",
        "",
        f"Original request: {_markdown_cell(notes.original_request)}",
        f"Search attempts: {_markdown_cell(notes.search_attempts)}",
        f"Postings retrieved: {_markdown_cell(notes.postings_retrieved)}",
        f"Postings analyzed: {_markdown_cell(notes.postings_analyzed)}",
    ])
    if notes.clarification_questions:
        lines.append("Clarification questions:")
        lines.extend(f"- {question}" for question in notes.clarification_questions)
    if notes.clarification_answers:
        lines.append("Clarification answers:")
        lines.extend(
            f"- {key}: {_markdown_cell(value)}"
            for key, value in notes.clarification_answers.items()
        )
    if notes.search_runs:
        lines.extend([
            "",
            "Search run provenance:",
            "",
            "| Attempt | Query | Retrieved | New unique | Duplicates | "
            "Duplicate IDs | Fingerprint duplicates | Retrieved IDs |",
            "| ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |",
        ])
        for search_run in notes.search_runs:
            lines.append(
                f"| {search_run.attempt} "
                f"| {_markdown_cell(search_run.role_searched)} "
                f"| {search_run.retrieved_count} "
                f"| {search_run.new_unique_count} "
                f"| {search_run.duplicate_count} "
                f"| {search_run.duplicate_job_id_count} "
                f"| {search_run.duplicate_fingerprint_count} "
                f"| {_markdown_cell(', '.join(search_run.retrieved_job_ids))} |"
            )
    for heading, values in (
        ("Assumptions", notes.assumptions),
        ("Limitations", notes.limitations),
        ("Errors", notes.errors),
    ):
        if values:
            lines.extend(["", f"### {heading}"])
            lines.extend(f"- {value}" for value in values)

    return "\n".join(lines).rstrip() + "\n"
