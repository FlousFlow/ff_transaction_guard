"""Dependency-free robust historical comparison; no external AI service."""
from math import isfinite
from statistics import median

def anomaly(value, samples, minimum=5, factor=3.0):
    clean = [x for x in samples if isfinite(x) and x > 0]
    if len(clean) < minimum or not isfinite(value) or value <= 0:
        return None
    center = median(clean)
    if value >= center * factor or value <= center / factor:
        return center, len(clean)
    return None
