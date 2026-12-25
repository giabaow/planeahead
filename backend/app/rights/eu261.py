"""EU261 rights calculator, version 1 (rules: backend/rules/eu261/v1_current.yaml).

Code decides; the AI (later) only explains. Every result lists the rule ids it used,
so a message can always point back to its source.

Applies to flights with a scheduled departure before 2027-10-23. From that date the
amended text (Regulation (EU) 2026/2202) applies and this module refuses to answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

RULES_VERSION = "eu261-v1"
V2_FROM = date(2027, 10, 23)

COVERED = {"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE",
           "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "IS",
           "NO", "CH"}
# Airlines licensed in a covered country (IATA codes). Only matters for flights INTO the EU.
EU_CARRIERS = {"LH", "LX", "OS", "SN", "EW", "4U", "DE", "KL", "AF", "HV", "TO", "IB", "VY",
               "I2", "UX", "AZ", "TP", "SK", "DY", "D8", "AY", "LO", "OK", "A3", "OA", "EI", "FR",
               "RK", "W6", "W4", "EN", "BT", "RO", "FB", "OU", "JU", "DS", "EC", "V7", "X3", "LG"}
EXEMPT_CAUSES = {"weather", "atc", "security", "bird_strike", "airport_fuel", "political"}


@dataclass(frozen=True)
class Situation:
    distance_km: float
    departure_country: str
    arrival_country: str | None = None
    intra_eu: bool | None = None            # None: work it out from the two countries
    operating_carrier_eu: bool | None = None
    scheduled_departure: date | None = None
    arrival_delay_min: int | None = None    # at the final destination
    connecting: bool = False                # one booking with connections: delay counted at the end
    departure_delay_min: int | None = None
    cancelled: bool = False
    notice_days: int | None = None
    reroute_departs_earlier_min: int | None = None
    reroute_arrives_later_min: int | None = None
    cause: str = "unknown"


@dataclass
class Result:
    covered: bool
    compensation_eur: int = 0               # amount if the airline can't prove extraordinary circumstances
    compensation_max_eur: int | None = None  # set when the airline may reduce it (3-4 h on long haul)
    eligibility: str = "not_due"            # likely | unlikely | not_due
    care: list[str] = field(default_factory=list)  # meals, hotel_if_overnight, refund_option
    rules: list[str] = field(default_factory=list)
    error: str | None = None


def band(distance_km: float, intra_eu: bool) -> tuple[int, str]:
    if distance_km <= 1500:
        return 250, "COMP-250"
    if intra_eu or distance_km <= 3500:
        return 400, "COMP-400"
    return 600, "COMP-600"


def care_threshold_min(distance_km: float, intra_eu: bool) -> tuple[int, str]:
    if distance_km <= 1500:
        return 120, "CARE-1"
    if intra_eu or distance_km <= 3500:
        return 180, "CARE-2"
    return 240, "CARE-3"


def evaluate(s: Situation) -> Result:
    if s.scheduled_departure and s.scheduled_departure >= V2_FROM:
        return Result(covered=False, error="use_rule_version_eu261-v2")

    dep_in, arr_in = s.departure_country.upper() in COVERED, (s.arrival_country or "").upper() in COVERED
    rules: list[str] = []
    if dep_in:
        rules.append("SCOPE-1")
    elif arr_in and s.operating_carrier_eu:
        rules.append("SCOPE-2")
    else:
        return Result(covered=False, rules=["SCOPE-2"] if arr_in else ["SCOPE-1"])

    intra = s.intra_eu if s.intra_eu is not None else (dep_in and arr_in)
    amount, band_rule = band(s.distance_km, intra)
    r = Result(covered=True, rules=rules)

    # Assistance (care) is based on the departure delay and is owed whatever the cause.
    if s.departure_delay_min is not None:
        threshold, care_rule = care_threshold_min(s.distance_km, intra)
        if s.departure_delay_min >= threshold:
            r.care.append("meals")
            r.rules.append(care_rule)
        if s.departure_delay_min >= 300:
            r.care.append("refund_option")
            r.rules.append("CARE-5")
        if r.care and s.cause in EXEMPT_CAUSES:
            r.rules.append("CARE-6")

    if s.cancelled:
        due = _cancellation_due(s, r)
    else:
        r.rules.append("DELAY-1")
        if s.connecting:
            r.rules.append("DELAY-3")
        due = (s.arrival_delay_min or 0) >= 180

    if not due:
        return r
    r.compensation_eur = amount
    r.rules.append(band_rule)
    if band_rule == "COMP-600" and not s.cancelled and (s.arrival_delay_min or 0) < 240:
        r.compensation_max_eur, r.compensation_eur = 600, 300
        r.rules.append("DELAY-4")
    r.eligibility = "unlikely" if s.cause in EXEMPT_CAUSES else "likely"
    return r


def _cancellation_due(s: Situation, r: Result) -> bool:
    notice = s.notice_days if s.notice_days is not None else 0
    if notice >= 14:
        r.rules.append("CANC-1")
        return False
    earlier = s.reroute_departs_earlier_min
    later = s.reroute_arrives_later_min
    if notice >= 7:
        r.rules.append("CANC-2")
        return not (earlier is not None and later is not None and earlier <= 120 and later < 240)
    r.rules.append("CANC-3")
    return not (earlier is not None and later is not None and earlier <= 60 and later < 120)
