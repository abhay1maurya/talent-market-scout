from decimal import Decimal, InvalidOperation
import math
import re
from typing import Any


MINIMUM_STATISTICAL_SAMPLE = 2

SUPPORTED_CURRENCY_CODES = frozenset({
    "AED", "AFN", "ALL", "AMD", "ANG", "AOA", "ARS", "AUD", "AWG", "AZN",
    "BAM", "BBD", "BDT", "BGN", "BHD", "BIF", "BMD", "BND", "BOB", "BRL",
    "BSD", "BTN", "BWP", "BYN", "BZD", "CAD", "CDF", "CHF", "CLP", "CNY",
    "COP", "CRC", "CVE", "CZK", "DJF", "DKK", "DOP", "DZD", "EGP", "ERN",
    "ETB", "EUR", "FJD", "GBP", "GEL", "GHS", "GIP", "GMD", "GNF", "GTQ",
    "GYD", "HKD", "HNL", "HUF", "IDR", "ILS", "INR", "IQD", "IRR", "ISK",
    "JMD", "JOD", "JPY", "KES", "KGS", "KHR", "KMF", "KPW", "KRW", "KWD",
    "KYD", "KZT", "LAK", "LBP", "LKR", "LRD", "LSL", "LYD", "MAD", "MDL",
    "MGA", "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR", "MWK", "MXN",
    "MYR", "MZN", "NAD", "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB",
    "PEN", "PGK", "PHP", "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB",
    "RWF", "SAR", "SBD", "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SOS",
    "SRD", "SSP", "STN", "SYP", "SZL", "THB", "TJS", "TMT", "TND", "TOP",
    "TRY", "TTD", "TWD", "TZS", "UAH", "UGX", "USD", "UYU", "UZS", "VES",
    "VND", "VUV", "WST", "XAF", "XCD", "XOF", "XPF", "YER", "ZAR", "ZMW",
})

PAY_PERIOD_ALIASES = {
    "hour": "hourly",
    "hourly": "hourly",
    "per hour": "hourly",
    "day": "daily",
    "daily": "daily",
    "per day": "daily",
    "week": "weekly",
    "weekly": "weekly",
    "per week": "weekly",
    "month": "monthly",
    "monthly": "monthly",
    "per month": "monthly",
    "year": "annual",
    "annual": "annual",
    "annually": "annual",
    "yearly": "annual",
    "per year": "annual",
    "per annum": "annual",
    "annum": "annual",
}

METHODOLOGY = (
    "Salary amounts are read only from explicit salary, salary_min, and "
    "salary_max fields. A range requires two finite positive numeric bounds "
    "and contributes its midpoint to the per-posting distribution; equal "
    "bounds or an explicit salary value are treated as point salaries. "
    "Original input fields are retained in salary_records. Valid salary "
    "amounts are counted before currency and pay-period checks. Statistics use "
    "only postings with a recognized ISO 4217 currency code and an explicit "
    "supported pay_period, and are not calculated across mixed currency or "
    "pay-period groups. Percentiles use linear interpolation at "
    "(n - 1) * percentile. Observed minimum and maximum are the original "
    "salary bounds, not the midpoint distribution. At least two usable "
    "postings are required for statistics; no missing salary, currency, or "
    "pay period is inferred."
)


def _has_value(value: Any) -> bool:
    return value is not None and not (
        isinstance(value, str) and not value.strip()
    )


def _parse_amount(value: Any) -> Decimal | None:
    if isinstance(value, bool) or not _has_value(value):
        return None

    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None

    if not amount.is_finite() or amount <= 0:
        return None

    converted_amount = float(amount)
    if not math.isfinite(converted_amount) or converted_amount <= 0:
        return None

    return amount


def _normalize_currency(posting: dict[str, Any]) -> tuple[str | None, str | None]:
    supplied_codes = {
        str(posting[key]).strip().upper()
        for key in ("currency", "salary_currency")
        if _has_value(posting.get(key))
    }

    if not supplied_codes:
        return None, "Currency is missing."

    if len(supplied_codes) > 1:
        return None, "Conflicting currency fields were provided."

    currency = supplied_codes.pop()
    if currency not in SUPPORTED_CURRENCY_CODES:
        return None, "Currency is not a recognized supported ISO 4217 code."

    return currency, None


def _normalize_pay_period(value: Any) -> tuple[str | None, str | None]:
    if not _has_value(value):
        return None, "Pay period is missing."

    period = re.sub(r"\s+", " ", str(value).strip().lower())
    normalized_period = PAY_PERIOD_ALIASES.get(period)

    if normalized_period is None:
        return None, "Pay period is unknown or unsupported."

    return normalized_period, None


def _linear_percentile(values: list[Decimal], percentile: Decimal) -> Decimal:
    ordered_values = sorted(values)
    position = Decimal(len(ordered_values) - 1) * percentile
    lower_index = int(position)
    upper_index = min(lower_index + 1, len(ordered_values) - 1)
    weight = position - lower_index

    return (
        ordered_values[lower_index] * (Decimal(1) - weight)
        + ordered_values[upper_index] * weight
    )


def _record_result(
    posting: dict[str, Any],
    included: bool,
    reason: str | None,
    midpoint: Decimal | None = None,
) -> dict[str, Any]:
    return {
        "job_id": posting.get("job_id"),
        "salary": posting.get("salary"),
        "salary_min": posting.get("salary_min"),
        "salary_max": posting.get("salary_max"),
        "currency": posting.get("currency"),
        "salary_currency": posting.get("salary_currency"),
        "pay_period": posting.get("pay_period"),
        "included_in_statistics": included,
        "midpoint": float(midpoint) if midpoint is not None else None,
        "exclusion_reason": reason,
    }


def analyze_salaries(
    job_postings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Analyze comparable, explicitly denominated salaries in job postings."""

    total_postings = len(job_postings)
    disclosed_count = sum(
        any(
            _has_value(posting.get(field))
            for field in ("salary", "salary_min", "salary_max")
        )
        for posting in job_postings
    )
    disclosure_percentage = (
        round(disclosed_count / total_postings * 100, 2)
        if total_postings
        else None
    )

    limitations: list[str] = []
    records: list[dict[str, Any] | None] = []
    candidates: list[dict[str, Any]] = []
    reason_counts: dict[str, int] = {}
    valid_salary_amount_count = 0

    for posting in job_postings:
        record_index = len(records)
        records.append(None)
        has_disclosure = any(
            _has_value(posting.get(field))
            for field in ("salary", "salary_min", "salary_max")
        )
        if not has_disclosure:
            records[record_index] = _record_result(
                posting,
                False,
                "Salary not disclosed.",
            )
            continue

        salary_value = posting.get("salary")
        raw_minimum = posting.get("salary_min")
        raw_maximum = posting.get("salary_max")
        has_bounds = _has_value(raw_minimum) or _has_value(raw_maximum)
        reason = None

        if has_bounds:
            if not _has_value(raw_minimum) or not _has_value(raw_maximum):
                reason = "Both salary_min and salary_max are required for a range."
                minimum = None
                maximum = None
            else:
                minimum = _parse_amount(raw_minimum)
                maximum = _parse_amount(raw_maximum)
                if minimum is None or maximum is None:
                    reason = (
                        "Salary range contains a malformed, non-finite, zero, "
                        "or negative value."
                    )
                elif minimum > maximum:
                    reason = "salary_min exceeds salary_max."
        elif _has_value(salary_value):
            minimum = _parse_amount(salary_value)
            maximum = minimum
            if minimum is None:
                reason = (
                    "Salary contains a malformed, non-finite, zero, "
                    "or negative value."
                )
        else:
            reason = "No usable salary amount was provided."
            minimum = None
            maximum = None

        if reason is None:
            valid_salary_amount_count += 1
            currency, currency_error = _normalize_currency(posting)
            pay_period, period_error = _normalize_pay_period(
                posting.get("pay_period")
            )
            if currency_error:
                reason = currency_error
            elif period_error:
                reason = period_error
            else:
                midpoint = minimum + (maximum - minimum) / Decimal(2)
                candidates.append({
                    "posting": posting,
                    "minimum": minimum,
                    "maximum": maximum,
                    "midpoint": midpoint,
                    "currency": currency,
                    "pay_period": pay_period,
                    "record_index": record_index,
                })

        if reason is not None:
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
            records[record_index] = _record_result(posting, False, reason)

    groups = {
        (candidate["currency"], candidate["pay_period"])
        for candidate in candidates
    }
    usable_candidates: list[dict[str, Any]]

    if len(groups) > 1:
        limitations.append(
            "Disclosed salaries span multiple currencies or pay periods; "
            "they were not combined."
        )
        for candidate in candidates:
            reason = "Mixed currency or pay-period group."
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
            records[candidate["record_index"]] = _record_result(
                candidate["posting"],
                False,
                reason,
                candidate["midpoint"],
            )
        usable_candidates = []
    else:
        usable_candidates = candidates
        for candidate in usable_candidates:
            records[candidate["record_index"]] = _record_result(
                candidate["posting"],
                True,
                None,
                candidate["midpoint"],
            )

    if reason_counts:
        exclusions = "; ".join(
            f"{count} excluded: {reason}"
            for reason, count in sorted(reason_counts.items())
        )
        limitations.append(exclusions)

    if total_postings > disclosed_count:
        limitations.append(
            f"{total_postings - disclosed_count} posting(s) did not disclose salary."
        )

    usable_count = len(usable_candidates)
    if total_postings == 0:
        limitations.append(
            "No relevant postings were available for salary analysis."
        )
    elif not disclosed_count:
        limitations.append("No postings disclosed salary values.")
    elif not usable_count:
        limitations.append(
            "No disclosed salaries had valid amounts, a supported currency, "
            "and an explicit supported pay period."
        )
    elif usable_count < MINIMUM_STATISTICAL_SAMPLE:
        limitations.append(
            f"Only {usable_count} usable salary posting(s); at least "
            f"{MINIMUM_STATISTICAL_SAMPLE} are required to report statistics."
        )

    currencies = {candidate["currency"] for candidate in candidates}
    pay_periods = {candidate["pay_period"] for candidate in candidates}
    currency = next(iter(currencies)) if len(currencies) == 1 else None
    pay_period = next(iter(pay_periods)) if len(pay_periods) == 1 else None

    statistics_available = usable_count >= MINIMUM_STATISTICAL_SAMPLE
    if statistics_available:
        midpoints = [candidate["midpoint"] for candidate in usable_candidates]
        observed_minimum = min(
            candidate["minimum"] for candidate in usable_candidates
        )
        observed_maximum = max(
            candidate["maximum"] for candidate in usable_candidates
        )
        median = _linear_percentile(midpoints, Decimal("0.5"))
        p25 = _linear_percentile(midpoints, Decimal("0.25"))
        p75 = _linear_percentile(midpoints, Decimal("0.75"))
    else:
        median = p25 = p75 = observed_minimum = observed_maximum = None

    return {
        "currency": currency,
        "pay_period": pay_period,
        "total_postings": total_postings,
        "disclosed_salary_count": disclosed_count,
        "undisclosed_salary_count": total_postings - disclosed_count,
        "valid_salary_amount_count": valid_salary_amount_count,
        "usable_salary_count": usable_count,
        "salary_disclosure_percentage": disclosure_percentage,
        "median": float(median) if median is not None else None,
        "p25": float(p25) if p25 is not None else None,
        "p75": float(p75) if p75 is not None else None,
        "observed_minimum": (
            float(observed_minimum) if observed_minimum is not None else None
        ),
        "observed_maximum": (
            float(observed_maximum) if observed_maximum is not None else None
        ),
        "excluded_salary_count": disclosed_count - usable_count,
        "limitations": limitations,
        "methodology": METHODOLOGY,
        "salary_records": [record for record in records if record is not None],
    }
