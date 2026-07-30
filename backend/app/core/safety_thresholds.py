# backend/app/core/safety_thresholds.py
"""Simplified safety thresholds. Real airline operations use much more
detailed, aircraft- and airport-specific minima tables — these are
representative, documented values for a portfolio project, not a
certified operational standard. Say this explicitly in your README."""

MIN_VISIBILITY_SM = 3.0       # statute miles
MAX_WIND_GUST_KT = 35         # knots
MIN_CEILING_FT = 1000         # feet, cloud base