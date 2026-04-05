"""
scraper.py
Fetches articles from Google News RSS filtered by site and keywords.

Returns raw article dicts — scoring happens in scorer.py.

Each returned article dict:
    {
        "title":       str,
        "link":        str,
        "published":   str  (ISO 8601 or empty),
        "source":      str  (domain),
        "language":    "ar" | "en",
        "image_url":   str | None,
    }
"""

import re
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import feedparser

# ── Sites ─────────────────────────────────────────────────────────────────────
SITES = [
    "alriyadh.com",
    "al-jazirah.com",
    "okaz.com.sa",
    "aawsat.com",
    "alyaum.com",
    "makkahnewspaper.com",
    "sabq.org",
    "alweeam.com.sa",
    "argaam.com",
    "maaal.com",
    "saudiexchange.sa",
    "asharqbusiness.com",
    "aleqt.com",
    "cnbcarabia.com",
    "alekhbariya.net",
    "alarabiya.net",
    "arabnews.com",
]

# ── Keywords ──────────────────────────────────────────────────────────────────
ARABIC_KEYWORDS = [
    "سمة",
    "الشركة السعودية للمعلومات الائتمانية",
    "نظام سمة",
    "التقرير الائتماني",
    "السلوك الائتماني",
    "التعثر المالي",
    "الملاءة المالية",
    "نظام المعلومات الائتمانية",
    "القطاع المصرفي",
    "القروض الاستهلاكية",
    "التمويل العقاري",
    "البنك المركزي السعودي",
    "القروض المتعثرة",
    "التمويل المسؤول",
    "شركات التمويل",
    "النمو الائتماني",
    "التحول الرقمي في القطاع المالي",
    "التوعية المالية",
    "التعثر الائتماني",
    "الاستدامة المالية",
    "ساي نت",
    "شركة بنفت",
    "شركة ملاءة",
]

ENGLISH_KEYWORDS = [
    "SIMAH",
    "Credit Scoring Saudi Arabia",
    "Consumer Credit Data",
    "Commercial Credit Information",
    "SAMA",
    "Saudi Central Bank",
    "SAMA Credit Regulation",
    "Retail Lending Growth",
    "Mortgage Credit Trends",
    "Responsible Lending",
    "Financial Inclusion Saudi Arabia",
    "Open Banking Saudi Arabia",
    "Credit Data Analytics",
    "Alternative Credit Scoring",
    "Fintech ecosystem KSA",
]

# ── Config ────────────────────────────────────────────────────────────────────
DAYS_BACK      = 7
DELAY_SECS     = 2   # polite delay between requests
MAX_PER_QUERY  = 20    # max entries to process per RSS query


# ── Helpers ───────────────────────────────────────────────────────────────────

def _build_rss_url(keyword: str, site: str, days_back: int = DAYS_BACK) -> str:
    """Build a Google News RSS URL for a single keyword + site."""
    query = f'"{keyword}" site:{site} when:{days_back}d'
    encoded = urllib.parse.quote(query)
    return f"https://news.google.com/rss/search?q={encoded}&hl=ar&gl=SA&ceid=SA:ar"


def _parse_date(entry) -> str:
    """Extract and normalise the publication date from an RSS entry."""
    raw = entry.get("published", "") or entry.get("updated", "")
    if not raw:
        return ""
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except Exception:
        return raw


def _is_recent(date_str: str, days_back: int = DAYS_BACK) -> bool:
    """Return True if article is within the lookback window."""
    if not date_str:
        return True  # no date → keep optimistically
    try:
        dt = datetime.fromisoformat(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
        return dt >= cutoff
    except Exception:
        return True


def _detect_language(text: str) -> str:
    """Detect language from Unicode range of first meaningful characters."""
    for ch in text:
        if "\u0600" <= ch <= "\u06FF":
            return "ar"
        if ch.isalpha():
            return "en"
    return "ar"


def _extract_real_url(entry) -> str:
    """
    Extract the real publisher URL from the RSS entry.
    Google News embeds it as an <a href="..."> inside the description.
    Falls back to entry.link if not found.
    """
    for field in ("summary", "description"):
        raw = entry.get(field, "")
        if isinstance(raw, dict):
            raw = raw.get("value", "")
        if raw:
            matches = re.findall(r'href=["\']([^"\']+)["\']', raw, re.IGNORECASE)
            for href in matches:
                if href.startswith("http") and "news.google.com" not in href:
                    return href
    return entry.get("link", "")


def _extract_image(entry) -> str | None:
    """Try to pull an image URL from the RSS entry media fields."""
    # feedparser exposes media_content and media_thumbnail
    for field in ("media_content", "media_thumbnail"):
        items = entry.get(field, [])
        if items and isinstance(items, list):
            url = items[0].get("url", "")
            if url:
                return url
    return None


def _clean_title(title: str) -> str:
    """Remove ' - Source Name' suffix appended by Google News."""
    # Google appends ' - Source Name' at the end
    parts = title.rsplit(" - ", 1)
    return parts[0].strip() if len(parts) == 2 else title.strip()


def _fetch_rss(url: str) -> list:
    """Fetch and parse an RSS feed, return list of feedparser entries."""
    try:
        feed = feedparser.parse(url)
        return feed.entries or []
    except Exception as exc:
        print(f"  [scraper] RSS fetch error: {exc}")
        return []


# ── Core scrape function ──────────────────────────────────────────────────────

def scrape_site(site: str, keywords: list, days_back: int = DAYS_BACK) -> list:
    """
    Scrape one site using all provided keywords via Google News RSS.

    Returns a deduplicated list of raw article dicts.
    """
    seen_titles: set = set()
    articles: list = []

    for keyword in keywords:
        url = _build_rss_url(keyword, site, days_back)
        entries = _fetch_rss(url)

        for entry in entries[:MAX_PER_QUERY]:
            title = _clean_title(entry.get("title", ""))
            if not title:
                continue

            # deduplicate by normalised title
            norm = " ".join(title.lower().split())
            if norm in seen_titles:
                continue
            seen_titles.add(norm)

            pub_date = _parse_date(entry)
            if not _is_recent(pub_date, days_back):
                continue

            link      = _extract_real_url(entry)
            image_url = _extract_image(entry)
            language  = _detect_language(title)

            articles.append({
                "title":     title,
                "link":      link,
                "published": pub_date,
                "source":    site,
                "language":  language,
                "image_url": image_url,
            })

        time.sleep(DELAY_SECS)

    return articles


def scrape_all(
    sites: list = None,
    ar_keywords: list = None,
    en_keywords: list = None,
    days_back: int = DAYS_BACK,
) -> list:
    """
    Scrape all sites with both Arabic and English keywords.

    Returns a flat list of raw article dicts across all sites.
    """
    sites       = sites       or SITES
    ar_keywords = ar_keywords or ARABIC_KEYWORDS
    en_keywords = en_keywords or ENGLISH_KEYWORDS

    all_articles: list = []
    seen_links:   set  = set()

    for site in sites:
        print(f"  [scraper] {site} ...", end=" ", flush=True)
        site_articles = (
            scrape_site(site, ar_keywords, days_back) +
            scrape_site(site, en_keywords, days_back)
        )

        unique = []
        for art in site_articles:
            key = art["link"] or art["title"]
            if key and key not in seen_links:
                seen_links.add(key)
                unique.append(art)

        print(f"{len(unique)} articles")
        all_articles.extend(unique)

    print(f"  [scraper] Total: {len(all_articles)} articles across {len(sites)} sites")
    return all_articles


# ── Standalone run ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    results = scrape_all()
    print(f"\nSample (first 3):")
    for art in results[:3]:
        print(f"  [{art['language']}] {art['title'][:80]}")
        print(f"         {art['link'][:80]}")
        print(f"         {art['published']}")
