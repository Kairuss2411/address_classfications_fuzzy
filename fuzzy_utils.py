"""Reusable fuzzy helpers extracted from main.py
Provides:
- safe_fuzzy_ratio(a,b)
- approx_substring_score(candidate, text, window_slack=2)
- cached versions where helpful

This module is self-contained and performs its own normalization. It uses rapidfuzz if available.
"""
from functools import lru_cache
import unicodedata
import re
import difflib

try:
    from rapidfuzz import fuzz
    HAVE_RAPIDFUZZ = True
except Exception:
    HAVE_RAPIDFUZZ = False


@lru_cache(maxsize=8192)
def remove_accents(input_str: str) -> str:
    if not input_str:
        return ''
    nfkd_form = unicodedata.normalize('NFKD', input_str)
    return ''.join([c for c in nfkd_form if not unicodedata.combining(c)])


@lru_cache(maxsize=8192)
def normalize_for_matching(s: str) -> str:
    s = s or ''
    s = s.lower()
    s = remove_accents(s)
    s = re.sub(r"[^0-9a-zA-Z\s]+", ' ', s)
    s = re.sub(r"\s+", ' ', s).strip()
    return s


@lru_cache(maxsize=32768)
def _fuzzy_ratio_cached(a: str, b: str) -> float:
    a = a or ''
    b = b or ''
    if HAVE_RAPIDFUZZ:
        try:
            return fuzz.token_sort_ratio(a, b) / 100.0
        except Exception:
            pass
    try:
        return difflib.SequenceMatcher(None, a, b).ratio()
    except Exception:
        return 0.0


def safe_fuzzy_ratio(a: str, b: str) -> float:
    """Cached fuzzy ratio wrapper. Accepts raw strings and normalizes internally where needed."""
    return _fuzzy_ratio_cached(a or '', b or '')


def approx_substring_score(candidate: str, text: str, window_slack=2) -> float:
    """Return best fuzzy ratio of candidate against any substring of text.
    Normalizes inputs and strips spaces to handle spacing/noise.
    """
    if not candidate or not text:
        return 0.0
    cand = normalize_for_matching(candidate)
    txt = normalize_for_matching(text)
    # compare on raw chars as well
    cand_chars = re.sub(r'\s+', '', cand)
    txt_chars = re.sub(r'\s+', '', txt)
    best = 0.0
    clen = len(cand_chars)
    if clen == 0:
        return 0.0
    min_l = max(1, clen - window_slack)
    max_l = clen + window_slack
    for Lsub in range(min_l, max_l + 1):
        if Lsub > len(txt_chars):
            continue
        for i in range(0, len(txt_chars) - Lsub + 1):
            sub = txt_chars[i:i+Lsub]
            score = safe_fuzzy_ratio(cand_chars, sub)
            if score > best:
                best = score
                if best > 0.95:
                    return best
    return best


@lru_cache(maxsize=32768)
def approx_substring_score_cached(candidate: str, text: str, window_slack=2) -> float:
    return approx_substring_score(candidate, text, window_slack)
