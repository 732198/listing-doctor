"""Booking impact card: what a few extra booked nights are worth, and the rate that keeps the
host's payout the same after Airbnb's host-only fee.

Arithmetic only, no AI call. Every number is an estimate, not a prediction, and every input is
listed in `assumptions` so the host can see and change it.

Defaults (docs/research/customer-research.md):
- $497 nightly rate and 57% occupancy: AirDNA, Newport RI (Oct 2026). Other providers differ
  a lot (Rabbu: $271, 25%).
- 15.5% host-only fee: mandatory for remaining hosts from Sept 15, 2026 (Hostfully, Hostaway).
- 3% previous host fee under split pricing, which is why the same payout needs about +14.8%.
- 3 extra booked nights a year: our own conservative assumption, not a measured lift.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

DAYS_PER_YEAR = 365


@dataclass
class Impact:
    nightly_rate: float
    occupancy: float
    extra_nights: int
    extra_revenue: float          # gross bookings from the extra nights (before the fee)
    fee_rate: float
    rate_to_keep_payout: float    # nightly rate that keeps the per-night payout the same as before
    assumptions: list[str]
    old_fee_rate: float = 0.03
    extra_payout: float = 0.0     # what the host keeps from the extra nights after the fee
    booked_nights: int = 0        # booked nights a year at this occupancy
    occupancy_after: float = 0.0
    rate_increase_pct: float = 0.0

    @property
    def headline(self) -> str:
        return (f"About ${self.extra_revenue:,.0f} more a year from {self.extra_nights} extra booked "
                f"night{'s' if self.extra_nights != 1 else ''} (estimate)")


def _number(name: str, value) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    if not math.isfinite(v):
        raise ValueError(f"{name} must be a finite number")
    return v


def booking_impact(nightly_rate: float = 497.0, occupancy: float = 0.57, extra_nights: int = 3,
                   fee_rate: float = 0.155, old_fee_rate: float = 0.03) -> Impact:
    """Estimated value of extra booked nights, and the fee-change rate check.

    rate_to_keep_payout = nightly_rate x (1 - old_fee_rate) / (1 - fee_rate). With the defaults:
    497 x 0.97 / 0.845 = $570.52, about +14.8%. Raises ValueError on bad inputs.
    """
    rate = _number("nightly_rate", nightly_rate)
    occ = _number("occupancy", occupancy)
    fee = _number("fee_rate", fee_rate)
    old_fee = _number("old_fee_rate", old_fee_rate)
    nights_f = _number("extra_nights", extra_nights)
    if rate <= 0:
        raise ValueError("nightly_rate must be more than 0")
    if not 0 <= occ <= 1:
        raise ValueError("occupancy must be a share between 0 and 1 (57% is 0.57)")
    if not 0 <= fee < 1:
        raise ValueError("fee_rate must be between 0 and 1 (15.5% is 0.155)")
    if not 0 <= old_fee < 1:
        raise ValueError("old_fee_rate must be between 0 and 1 (3% is 0.03)")
    if nights_f < 0 or nights_f != int(nights_f):
        raise ValueError("extra_nights must be a whole number, 0 or more")
    nights = int(nights_f)
    booked = round(occ * DAYS_PER_YEAR)
    if booked + nights > DAYS_PER_YEAR:
        raise ValueError(f"{booked} booked nights plus {nights} extra is more than {DAYS_PER_YEAR} a year")

    extra_revenue = round(nights * rate, 2)
    extra_payout = round(extra_revenue * (1 - fee), 2)
    keep = round(rate * (1 - old_fee) / (1 - fee), 2)
    pct = round((keep / rate - 1) * 100, 1)
    occ_after = (booked + nights) / DAYS_PER_YEAR

    assumptions = [
        f"Nightly rate ${rate:,.0f} (estimate; default is AirDNA's Newport average, Oct 2026).",
        f"Occupancy {occ:.0%}, about {booked} booked nights a year (estimate; default is AirDNA Newport).",
        f"{nights} extra booked night{'s' if nights != 1 else ''} a year from the top fixes (our estimate, "
        f"not a prediction): {nights} x ${rate:,.0f} = ${extra_revenue:,.0f} in bookings, occupancy "
        f"{occ:.0%} -> {occ_after:.1%}.",
        f"Airbnb's host-only fee of {fee:.1%} (estimate of the standard rate) leaves you "
        f"${extra_payout:,.0f} of that: ${extra_revenue:,.0f} x (1 - {fee:.3f}).",
        f"Before the change you paid about {old_fee:.0%} (estimate), so you kept ${rate * (1 - old_fee):,.2f} "
        f"a night: ${rate:,.0f} x (1 - {old_fee:.2f}).",
        f"To keep that payout after the {fee:.1%} fee: ${rate * (1 - old_fee):,.2f} / (1 - {fee:.3f}) = "
        f"${keep:,.2f} a night, about {pct:+.1f}% (estimate).",
        "Seasonality, taxes, cleaning fees and discounts are left out.",
    ]
    return Impact(nightly_rate=rate, occupancy=occ, extra_nights=nights, extra_revenue=extra_revenue,
                  fee_rate=fee, rate_to_keep_payout=keep, assumptions=assumptions, old_fee_rate=old_fee,
                  extra_payout=extra_payout, booked_nights=booked, occupancy_after=occ_after,
                  rate_increase_pct=pct)
