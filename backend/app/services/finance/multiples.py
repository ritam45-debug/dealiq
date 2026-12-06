"""Deterministic valuation-multiple and growth helpers.

Pure functions: no I/O, no LLM. Every function raises ValueError on inputs that
would produce a meaningless number instead of returning one.
"""

import math


def ev_to_revenue(enterprise_value: float, revenue: float) -> float:
    """EV / Revenue multiple. Both inputs must be in the same currency and unit."""
    if revenue <= 0:
        raise ValueError("Revenue must be positive for an EV/Revenue multiple")
    if enterprise_value < 0:
        raise ValueError("Enterprise value cannot be negative")
    return enterprise_value / revenue


def yoy_growth(current: float, prior: float) -> float:
    """Year-on-year growth as a decimal (0.10 = 10%)."""
    if prior <= 0:
        raise ValueError("Prior-period value must be positive to compute growth")
    return current / prior - 1.0


def cagr(ending: float, beginning: float, years: float) -> float:
    """Compound annual growth rate as a decimal."""
    if beginning <= 0 or ending <= 0:
        raise ValueError("CAGR needs positive beginning and ending values")
    if years <= 0:
        raise ValueError("Years must be positive")
    return math.pow(ending / beginning, 1.0 / years) - 1.0
