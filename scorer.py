"""
scorer.py
Scores, deduplicates, and ranks raw articles produced by scraper.py.

Input  : flat list of article dicts from scraper.scrape_all()
Output : dict with keys "ar" and "en", each a sorted list of up to 10 articles

Each output article gets two extra fields:
    "final_score"       : int   — stacked points across all matched categories
    "matched_categories": list  — e.g. ["SIMAH", "SAMA"]
"""

import re
from difflib import SequenceMatcher

# ── Scoring weights ───────────────────────────────────────────────────────────
SCORE_SIMAH     = 100
SCORE_SAMA      = 80
SCORE_FINANCIAL = 50
SCORE_ECONOMY   = 30

TOP_N = 10   # keep top N per language

# ── Arabic keyword lists ──────────────────────────────────────────────────────
SIMAH_AR = [
    "سمة",
    "الشركة السعودية للمعلومات الائتمانية",
    "نظام سمة",
    "شركة سمة",
    "التقرير الائتماني لسمة",
    "ساي نت",
    "شركة بنفت",
    "مركز قطر للمعلومات الائتمانية",
    "شركة الاتحاد للمعلومات الائتمانية",
    "شركة ملاءة",
    "نظام المعلومات الائتمانية",
    "تبادل المعلومات الائتمانية",
]

SAMA_AR = [
    "البنك المركزي السعودي",
    "ساما",
    "البنك المركزي",
]

FINANCIAL_AR = [
    "القطاع المصرفي",
    "القطاع المالي",
    "القروض الاستهلاكية",
    "التمويل العقاري",
    "القروض المتعثرة",
    "التمويل المسؤول",
    "شركات التمويل",
    "النمو الائتماني",
    "التحول الرقمي في القطاع المالي",
    "التعثر الائتماني",
    "الملاءة المالية",
    "السلوك الائتماني",
    "التعثر المالي",
    "مالي",
    "بنوك",
    "بنك",
    "أسهم",
    "تداول",
    "استثمار",
    "تمويل",
    "أرباح",
    "خسائر",
    "سوق الأوراق المالية",
]

ECONOMY_AR = [
    "اقتصاد سعودي",
    "رؤية 2030",
    "الاقتصاد السعودي",
    "المملكة",
    "الناتج المحلي",
    "التوعية المالية",
    "الاستدامة المالية",
    "الشمول المالي",
    "اقتصاد",
]

# ── English keyword lists ─────────────────────────────────────────────────────
SIMAH_EN = [
    "simah",
    "credit bureau",
    "credit report",
    "credit score",
    "credit scoring saudi arabia",
    "consumer credit data",
    "commercial credit information",
    "credit data analytics",
    "alternative credit scoring",
]

SAMA_EN = [
    "sama",
    "saudi central bank",
    "saudi arabian monetary authority",
    "sama credit regulation",
    "monetary policy",
]

FINANCIAL_EN = [
    "retail lending",
    "mortgage credit",
    "responsible lending",
    "open banking",
    "fintech",
    "credit data",
    "stock",
    "shares",
    "investment",
    "bank",
    "banking",
    "ipo",
    "dividend",
    "profit",
    "revenue",
    "earnings",
    "tasi",
    "tadawul",
    "non-performing loan",
    "npl",
    "financial sector",
]

ECONOMY_EN = [
    "financial inclusion",
    "saudi economy",
    "vision 2030",
    "economy",
    "gdp",
    "trade",
    "inflation",
    "budget",
    "fiscal",
    "non-oil",
]


# ── Scoring ───────────────────────────────────────────────────────────────────

def _kw_match(title: str, keyword: str) -> bool:
    """
    Check if keyword appears in title.
    For short keywords (<=4 chars) use word-boundary matching to avoid
    false positives where the keyword is a substring of another word.
    e.g. "سمة" should NOT match "حاسمة"
    """
    if len(keyword) <= 4:
        # Word boundary: keyword must be surrounded by spaces or start/end of string
        pattern = r'(?:^|\s)' + re.escape(keyword) + r'(?:\s|$)'
        return bool(re.search(pattern, title))
    return keyword in title


def score_article(article: dict) -> tuple[int, list[str]]:
    """
    Score a single article title against all keyword categories.
    Returns (total_score, matched_categories).
    Scores stack — an article can match multiple categories.
    """
    title = article.get("title", "").lower()
    lang  = article.get("language", "ar")

    if lang == "en":
        simah_kw     = SIMAH_EN
        sama_kw      = SAMA_EN
        financial_kw = FINANCIAL_EN
        economy_kw   = ECONOMY_EN
    else:
        simah_kw     = SIMAH_AR
        sama_kw      = SAMA_AR
        financial_kw = FINANCIAL_AR
        economy_kw   = ECONOMY_AR

    total = 0
    cats  = []

    if any(_kw_match(title, kw) for kw in simah_kw):
        total += SCORE_SIMAH
        cats.append("SIMAH")

    if any(_kw_match(title, kw) for kw in sama_kw):
        total += SCORE_SAMA
        cats.append("SAMA")

    if any(_kw_match(title, kw) for kw in financial_kw):
        total += SCORE_FINANCIAL
        cats.append("Financial")

    if any(_kw_match(title, kw) for kw in economy_kw):
        total += SCORE_ECONOMY
        cats.append("Economy")

    return total, cats


# ── Deduplication ─────────────────────────────────────────────────────────────

def _normalise_title(title: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    t = title.lower()
    t = re.sub(r"[^\w\u0600-\u06FF ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _is_duplicate(title: str, seen: list[str]) -> bool:
    """
    Return True if title is too similar to any already-seen title.
    Uses exact match + SequenceMatcher ratio + token overlap (same logic
    as the peer's news_fetcher.py).
    """
    norm   = _normalise_title(title)
    tokens = set(norm.split())

    for existing in seen:
        if norm == existing:
            return True
        if SequenceMatcher(None, norm, existing).ratio() >= 0.85:
            return True
        ex_tokens = set(existing.split())
        if tokens and ex_tokens:
            overlap = len(tokens & ex_tokens) / max(len(tokens), len(ex_tokens))
            if overlap >= 0.80:
                return True
    return False


# ── Public entry point ────────────────────────────────────────────────────────

def score_and_rank(articles: list) -> dict:
    """
    Score and rank a flat list of raw articles from scraper.py.

    Steps:
      1. Score every article.
      2. Discard articles with score == 0.
      3. Deduplicate within each language bucket.
      4. Sort by score descending.
      5. Return top N per language.

    Returns
    -------
    {
        "ar": [ ...up to 10 scored article dicts... ],
        "en": [ ...up to 10 scored article dicts... ],
    }
    """
    ar_articles: list = []
    en_articles: list = []

    seen_ar: list[str] = []
    seen_en: list[str] = []

    for article in articles:
        score, cats = score_article(article)

        if score == 0:
            continue  # not relevant — discard

        enriched = {**article, "final_score": score, "matched_categories": cats}
        lang      = article.get("language", "ar")
        title     = article.get("title", "")

        if lang == "en":
            if not _is_duplicate(title, seen_en):
                seen_en.append(_normalise_title(title))
                en_articles.append(enriched)
        else:
            if not _is_duplicate(title, seen_ar):
                seen_ar.append(_normalise_title(title))
                ar_articles.append(enriched)

    # Sort by score descending
    ar_articles.sort(key=lambda x: x["final_score"], reverse=True)
    en_articles.sort(key=lambda x: x["final_score"], reverse=True)

    result = {
        "ar": ar_articles[:TOP_N],
        "en": en_articles[:TOP_N],
    }

    print(
        f"[scorer] {len(articles)} raw → "
        f"{len(result['ar'])} AR + {len(result['en'])} EN scored articles"
    )
    return result


# ── Standalone test ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    from scraper import scrape_all

    print("[scorer] Scraping...")
    raw = scrape_all()

    print("[scorer] Scoring...")
    ranked = score_and_rank(raw)

    for lang, label in [("ar", "Arabic"), ("en", "English")]:
        print(f"\n── Top {label} Articles ──────────────────────────────")
        for i, art in enumerate(ranked[lang], 1):
            cats  = "+".join(art["matched_categories"])
            score = art["final_score"]
            print(f"  {i}. [{score}pts | {cats}] {art['title'][:80]}")