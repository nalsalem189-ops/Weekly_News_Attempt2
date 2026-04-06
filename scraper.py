"""
scraper.py
Fetches articles from Google News RSS using Strategy B:
  - One request per site per locale (AR + EN) — no keywords in the query
  - Filters by keywords locally after fetching
  - 17 sites × 2 locales = 34 requests total
  - No quoting of Arabic keywords (which returns 0 results)

Returns raw article dicts — scoring happens in scorer.py.

Each returned article dict:
    {
        "title":     str,
        "link":      str,
        "published": str,   # ISO 8601
        "source":    str,   # domain
        "language":  "ar" | "en",
        "image_url": str | None,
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
    "alarabiya.net",
    "arabnews.com",
]

# ── Keywords for LOCAL filtering (no quoting, no sending to Google) ───────────
ARABIC_KEYWORDS = [
    "سمة",
    "الشركة السعودية للمعلومات الائتمانية",
    "البنك المركزي السعودي",
    "ساما",
    "القطاع المصرفي",
    "القطاع المالي",
    "القروض الاستهلاكية",
    "التمويل العقاري",
    "القروض المتعثرة",
    "التمويل المسؤول",
    "شركات التمويل",
    "النمو الائتماني",
    "التعثر الائتماني",
    "الملاءة المالية",
    "السلوك الائتماني",
    "التوعية المالية",
    "الشمول المالي",
    "التحول الرقمي في القطاع المالي",
    "نظام المعلومات الائتمانية",
    "تبادل المعلومات الائتمانية",
    "رؤية 2030",
    "الاقتصاد السعودي",
    "ساي نت",
    "شركة بنفت",
    "شركة ملاءة",
    "مالي",
    "بنوك",
    "بنك",
    "ائتمان",
    "استثمار",
    "تمويل",
    "أسهم",
    "تداول",
]

ENGLISH_KEYWORDS = [
    # SIMAH & SAMA
    "simah",
    "credit bureau",
    "credit report",
    "credit score",
    "sama",
    "saudi central bank",
    # Financial terms
    "credit",
    "banking",
    "bank",
    "finance",
    "financial",
    "investment",
    "economy",
    "stock",
    "loan",
    "mortgage",
    "vision 2030",
    "fintech",
    "open banking",
    "responsible lending",
    "non-performing",
    # Saudi market specific (common in argaam.com EN articles)
    "tasi",
    "tadawul",
    "sar ",       # Saudi Riyal amounts e.g. "SAR 176M"
    "sukuk",
    "cma",        # Capital Market Authority
    "saudi",
    "riyadh",
    "insurance",
    "dividend",
    "earnings",
    "revenue",
    "profit",
    "capital",
    "shares",
    "listing",
    "ipo",
]

# ── Sites with meaningful English content ─────────────────────────────────────
# Only these return English financial articles worth fetching.
# All other sites are Arabic-only — skip the EN locale request.
EN_CAPABLE_SITES = {
    "argaam.com",    # strong EN financial content confirmed
    "maaal.com",     # moderate EN financial content confirmed
    "arabnews.com",  # English-only site
}

# ── Config ────────────────────────────────────────────────────────────────────
DAYS_BACK  = 7
DELAY_SECS = 1.5   # polite delay between requests


# ── Helpers ───────────────────────────────────────────────────────────────────

def _build_url(site: str, locale: str) -> str:
    """
    Build a Google News RSS URL for all articles from a site.
    No keywords in the query — filtering happens locally.
    locale: "ar" or "en"
    """
    query   = f"site:{site} when:{DAYS_BACK}d"
    encoded = urllib.parse.quote(query)
    return (
        f"https://news.google.com/rss/search"
        f"?q={encoded}&hl={locale}&gl=SA&ceid=SA:{locale}"
    )


def _parse_date(entry) -> str:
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


def _is_recent(date_str: str) -> bool:
    if not date_str:
        return True
    try:
        dt = datetime.fromisoformat(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt >= datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)
    except Exception:
        return True


def _detect_language(title: str) -> str:
    for ch in title:
        if "\u0600" <= ch <= "\u06FF":
            return "ar"
        if ch.isalpha():
            return "en"
    return "ar"


def _extract_real_url(entry) -> str:
    """
    Extract real publisher URL from a Google News RSS entry.
    Priority: description HTML -> feedparser links[] -> entry.link (CBMi redirect)
    """
    for field in ("summary", "description"):
        raw = entry.get(field, "")
        if isinstance(raw, dict):
            raw = raw.get("value", "")
        if raw:
            matches = re.findall(r'href=["\'"]([^"\'"]+)["\'"]', raw, re.IGNORECASE)
            for href in matches:
                if href.startswith("http") and "news.google.com" not in href:
                    return href
    for link_obj in entry.get("links", []):
        href = link_obj.get("href", "")
        if href.startswith("http") and "news.google.com" not in href:
            return href
    return entry.get("link", "")


def _resolve_url(url: str) -> str:
    """
    Resolve a Google News CBMi... redirect to the real article URL.
    Follows HTTP redirects. Returns original if resolution fails.
    """
    if not url or "news.google.com" not in url:
        return url
    from datetime import datetime
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"    [{ts}] resolving {url[:80]}...", end=" ", flush=True)
    try:
        import requests as _req
        resp = _req.get(
            url, timeout=8, allow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        )
        final = resp.url
        if final and "news.google.com" not in final:
            print(f"→ {final[:60]}", flush=True)
            return final
        print(f"→ still google ({resp.status_code})", flush=True)
    except Exception as exc:
        print(f"→ ERROR: {exc}", flush=True)
    return url


def _extract_image(entry) -> str | None:
    for field in ("media_content", "media_thumbnail"):
        items = entry.get(field, [])
        if items and isinstance(items, list):
            url = items[0].get("url", "")
            if url:
                return url
    return None


def _clean_title(title: str) -> str:
    parts = title.rsplit(" - ", 1)
    return parts[0].strip() if len(parts) == 2 else title.strip()


def _keyword_matches(title: str, lang: str) -> bool:
    """Check if article title contains any of our keywords."""
    t   = title.lower()
    kws = ARABIC_KEYWORDS if lang == "ar" else ENGLISH_KEYWORDS
    return any(kw in t for kw in kws)


def _fetch(url: str, timeout: int = 10) -> list:
    import socket
    from datetime import datetime
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"    [{ts}] GET {url[:90]}", flush=True)
    try:
        old_timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(timeout)
        t0 = time.time()
        try:
            feed = feedparser.parse(url)
        finally:
            socket.setdefaulttimeout(old_timeout)
        elapsed = time.time() - t0
        entries = feed.entries or []
        status  = getattr(feed, "status", "?")
        print(f"    [{datetime.now().strftime('%H:%M:%S')}] → {len(entries)} entries | HTTP {status} | {elapsed:.1f}s", flush=True)
        return entries
    except Exception as exc:
        print(f"    [{datetime.now().strftime('%H:%M:%S')}] → ERROR: {exc}", flush=True)
        return []


# ── Core scrape function ──────────────────────────────────────────────────────

def scrape_site(site: str) -> list:
    """
    Scrape one site. Uses AR locale for all sites.
    Also uses EN locale only for EN_CAPABLE_SITES.
    Filters by keywords locally. Returns deduplicated article dicts.
    """
    seen_links: set = set()
    articles:   list = []
    if site == "arabnews.com":
        locales = ("en",)   # English-only site, AR locale returns 0
    elif site in EN_CAPABLE_SITES:
        locales = ("ar", "en")
    else:
        locales = ("ar",)   # Arabic-only — skip EN request entirely

    for locale in locales:
        url     = _build_url(site, locale)
        entries = _fetch(url)

        for entry in entries:
            title = _clean_title(entry.get("title", ""))
            if not title:
                continue

            # Always keep the raw Google article link — it opens the correct
            # Google News page with a "Visit site" button even if not resolved.
            raw_link = entry.get("link", "")

            # Also try to extract the real publisher URL from the RSS entry
            real_link = _extract_real_url(entry)

            # Use real link if it's genuinely a publisher URL, else fall back to raw
            bad = ("news.google.com", "google.com", "googleusercontent.com")
            link = real_link if real_link and not any(b in real_link for b in bad) else raw_link

            if not link or link in seen_links:
                continue

            pub  = _parse_date(entry)
            if not _is_recent(pub):
                continue

            lang = _detect_language(title)

            # Local keyword filter
            if not _keyword_matches(title, lang):
                continue

            seen_links.add(link)
            articles.append({
                "title":     title,
                "link":      link,
                "raw_link":  raw_link,   # always the Google article page
                "published": pub,
                "source":    site,
                "language":  lang,
                "image_url": _extract_image(entry),
            })

        time.sleep(DELAY_SECS)

    return articles


def scrape_all(
    sites: list = None,
    days_back: int = DAYS_BACK,
) -> list:
    """
    Scrape all sites. Returns flat deduplicated list of raw article dicts.
    """
    global DAYS_BACK
    DAYS_BACK = days_back

    sites        = sites or SITES
    all_articles: list = []
    seen_links:   set  = set()

    print(f"[scraper] Scraping {len(sites)} sites ({days_back} day window)...")
    for site in sites:
        print(f"  {site} ...", end=" ", flush=True)
        site_articles = scrape_site(site)

        unique = []
        for art in site_articles:
            key = art["link"] or art["title"]
            if key and key not in seen_links:
                seen_links.add(key)
                unique.append(art)

        ar = len([a for a in unique if a["language"] == "ar"])
        en = len([a for a in unique if a["language"] == "en"])
        print(f"{len(unique)} articles (AR:{ar} EN:{en})")
        all_articles.extend(unique)

    ar_total = len([a for a in all_articles if a["language"] == "ar"])
    en_total = len([a for a in all_articles if a["language"] == "en"])
    print(f"\n[scraper] Total: {len(all_articles)} articles "
          f"(AR:{ar_total} EN:{en_total}) across {len(sites)} sites")
    return all_articles


# ── Standalone run ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    results = scrape_all()
    print(f"\nSample (first 5):")
    for art in results[:5]:
        print(f"  [{art['language']}] {art['title'][:75]}")
        print(f"         {art['link'][:75]}")