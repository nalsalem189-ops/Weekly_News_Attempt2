"""
image_resolver.py
Resolves images for the top Arabic and bottom English articles
(the only two that show a photo in the final newsletter).

Priority:
    1. image_url scraped from the article page
    2. Bing image search using the article title
    3. Hardcoded Unsplash fallback

Images are downloaded and stored as base64 data URIs in the
article dict under the key "image_b64" so the review dashboard
and html_generator can use them without any further network calls.

Only processes:
    ranked["ar"][0]  — top Arabic article
    ranked["en"][-1] — will become bottom English after reviewer picks
    (actually resolves images for ALL ar and en candidates so the
     reviewer can see photos for whichever articles they pick)
"""

import base64
import re
import urllib.parse

import requests

# ── Config ────────────────────────────────────────────────────────────────────
FALLBACK_IMAGE = (
    "https://images.unsplash.com/photo-1542744173-8e7e53415bb0"
    "?q=80&w=1200&auto=format&fit=crop"
)
_IMAGE_CACHE: dict = {}
IMAGE_TIMEOUT = 10

IMAGE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _build_bing_url(keyword: str) -> str:
    query   = re.sub(r"\s+", " ", (keyword or "Saudi financial news").replace("-", " ")).strip()
    encoded = urllib.parse.quote(query)
    return f"https://tse1.mm.bing.net/th?q={encoded}&w=800&h=600&c=7&rs=1&p=0"


def _fetch_as_base64(url: str) -> str | None:
    """Download an image URL and return a base64 data URI. Cached."""
    if not url:
        return None
    key = url.strip()
    if key in _IMAGE_CACHE:
        return _IMAGE_CACHE[key]
    try:
        resp = requests.get(url, timeout=IMAGE_TIMEOUT, headers=IMAGE_HEADERS)
        resp.raise_for_status()
        ct      = resp.headers.get("Content-Type", "image/jpeg").split(";")[0]
        encoded = base64.b64encode(resp.content).decode("utf-8")
        result  = f"data:{ct};base64,{encoded}"
        _IMAGE_CACHE[key] = result
        return result
    except Exception as exc:
        print(f"  [image_resolver] Failed to fetch {url[:70]}: {exc}")
        return None


def resolve_image_for_article(article: dict) -> str:
    """
    Resolve the best image for a single article.
    Returns a base64 data URI string.

    Priority:
        1. Scraped image_url
        2. Bing search on article title
        3. Unsplash fallback
    """
    title = article.get("title", "") or "Saudi financial news"

    # 1. Scraped image
    scraped = (article.get("image_url") or "").strip()
    if scraped.startswith("http"):
        result = _fetch_as_base64(scraped)
        if result:
            print(f"  [image_resolver] ✓ Scraped image used")
            return result

    # 2. Bing
    print(f"  [image_resolver] Trying Bing: {title[:55]}...")
    bing_url = _build_bing_url(title)
    result   = _fetch_as_base64(bing_url)
    if result:
        print(f"  [image_resolver] ✓ Bing image used")
        return result

    # 3. Fallback
    print(f"  [image_resolver] Using fallback image")
    result = _fetch_as_base64(FALLBACK_IMAGE)
    return result or FALLBACK_IMAGE


# ── Public entry point ────────────────────────────────────────────────────────

def resolve_images(ranked: dict) -> dict:
    """
    Resolve images for ALL Arabic and English candidate articles so the
    reviewer can see a photo for whichever articles they choose.

    Adds "image_b64" to each article dict.
    The html_generator uses "image_b64" directly — no further fetching needed.

    Parameters
    ----------
    ranked : {"ar": [...], "en": [...]} from scorer.score_and_rank()

    Returns
    -------
    Same structure with "image_b64" added to every article.
    """
    result = {"ar": [], "en": []}

    for lang in ("ar", "en"):
        articles = ranked.get(lang, [])
        print(f"\n[image_resolver] Resolving images for {len(articles)} {lang.upper()} articles...")

        for i, article in enumerate(articles, 1):
            title = article.get("title", "")
            print(f"  {i}/{len(articles)} {title[:60]}...")
            image_b64 = resolve_image_for_article(article)
            result[lang].append({**article, "image_b64": image_b64})

    total = len(result["ar"]) + len(result["en"])
    print(f"\n[image_resolver] Done — {total} images resolved")
    return result
