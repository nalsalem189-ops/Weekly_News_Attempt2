"""
summariser.py
Fetches full article content then generates summaries via local Ollama.

Google News RSS gives us CBMi... redirect URLs. This module resolves them
to real article URLs, fetches the page content, then summarises via Ollama.

No title-only summaries are ever generated. Articles that can't be
resolved or fetched are dropped entirely.
"""

import re
import requests
import trafilatura
from playwright.sync_api import sync_playwright

# ── Config ────────────────────────────────────────────────────────────────────
OLLAMA_URL      = "http://localhost:11434/api/generate"
MODEL           = "qwen2.5:14b"
TIMEOUT_OLLAMA  = 120
TIMEOUT_FETCH   = 15
MIN_CONTENT_LEN = 150

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ar-SA,ar;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# ── Prompts ───────────────────────────────────────────────────────────────────
PROMPT_AR = """أنت محرر أخبار محترف. بناءً على محتوى المقال التالي، اكتب ملخصاً إخبارياً موجزاً من 2 إلى 3 جمل باللغة العربية الفصحى.
يجب أن يكون الأسلوب محايداً ومهنياً، مناسباً للنشر في نشرة إخبارية أسبوعية داخلية للشركة.
لا تبدأ بعبارة "ملخص:" أو أي مقدمة — اكتب النص مباشرة.

محتوى المقال:
{content}

الملخص:"""

PROMPT_EN = """You are a professional news editor. Based on the following article content, write a concise news summary of 2 to 3 sentences in English.
The tone should be neutral and professional, suitable for a company's internal weekly newsletter.
Do not start with "Summary:" or any introduction — write the text directly.

Article content:
{content}

Summary:"""


# ── URL resolver ──────────────────────────────────────────────────────────────

def _is_valid_article_url(url: str) -> bool:
    """Return True if URL looks like a real article, not Google infrastructure."""
    bad = ("google.com", "googleusercontent.com", "gstatic.com", "googleapis.com", "ggpht.com")
    return bool(url) and url.startswith("http") and not any(b in url for b in bad)


# Shared Playwright browser instance — created once, reused across all articles
_playwright_instance = None
_browser_instance = None


def _get_browser():
    """Get or create a shared Playwright browser instance."""
    global _playwright_instance, _browser_instance
    if _browser_instance is None:
        _playwright_instance = sync_playwright().start()
        _browser_instance = _playwright_instance.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox",
            ],
        )
    return _browser_instance


def close_browser():
    """Call this after all articles are processed."""
    global _playwright_instance, _browser_instance
    if _browser_instance:
        try:
            _browser_instance.close()
        except Exception:
            pass
        _browser_instance = None
    if _playwright_instance:
        try:
            _playwright_instance.stop()
        except Exception:
            pass
        _playwright_instance = None


def resolve_google_url(url: str) -> str | None:
    """
    Resolve a Google News CBMi... URL using Playwright.
    Navigates in a real browser so JS redirects work.
    Returns the real publisher URL, or None on failure.
    """
    if not url:
        return None
    if "news.google.com" not in url:
        return url if _is_valid_article_url(url) else None

    try:
        browser = _get_browser()
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        )
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=15000)
            # Wait up to 8s for URL to leave news.google.com
            for _ in range(16):
                current = page.url
                if _is_valid_article_url(current):
                    return current
                page.wait_for_timeout(500)
            # Last check
            current = page.url
            return current if _is_valid_article_url(current) else None
        finally:
            page.close()
            context.close()
    except Exception as exc:
        print(f"    [resolve] Playwright error: {exc}")
        return None


def fetch_article_content(url: str) -> tuple[str | None, str | None]:
    """
    Resolve the URL if needed, then fetch and extract article body text
    using trafilatura (much better than BeautifulSoup for news articles).

    Returns (content, resolved_url) or (None, None) on failure.
    """
    # Step 1: Resolve Google redirect if needed
    resolved_url = url
    if "news.google.com" in (url or ""):
        print(f"    [resolve] {url[:70]}...")
        resolved = resolve_google_url(url)
        if not resolved:
            print(f"    [resolve] Could not resolve URL")
            return None, None
        print(f"    [resolve] {resolved[:70]}")
        resolved_url = resolved

    if not resolved_url or resolved_url == "#":
        return None, None

    # Step 2: Fetch and extract with trafilatura
    try:
        downloaded = trafilatura.fetch_url(resolved_url)
        if downloaded:
            content = trafilatura.extract(
                downloaded,
                include_comments=False,
                include_tables=False,
                no_fallback=False,
            )
            if content and len(content) >= 150:
                print(f"    [fetch] {len(content)} chars via trafilatura")
                return content[:3000], resolved_url

        # Fallback: plain requests if trafilatura fails
        resp = requests.get(
            resolved_url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
            timeout=15, allow_redirects=True,
        )
        resp.raise_for_status()
        content = trafilatura.extract(resp.text, include_comments=False, include_tables=False)
        if content and len(content) >= 150:
            print(f"    [fetch] {len(content)} chars via requests+trafilatura")
            return content[:3000], resolved_url

        print(f"    [fetch] Content too short or empty")
        return None, None

    except Exception as exc:
        print(f"    [fetch] Error: {exc}")
        return None, None

def summarise_content(content: str, lang: str) -> str | None:
    prompt  = (PROMPT_AR if lang == "ar" else PROMPT_EN).format(content=content)
    payload = {
        "model":  MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.4, "num_predict": 250},
    }
    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=TIMEOUT_OLLAMA)
        resp.raise_for_status()
        summary = resp.json().get("response", "").strip()
        return summary if summary else None
    except requests.exceptions.ConnectionError:
        print(f"\n  [summariser] Cannot connect to Ollama. Run: ollama serve")
        return None
    except Exception as exc:
        print(f"\n  [summariser] Error: {exc}")
        return None


# ── Public entry point ────────────────────────────────────────────────────────

def summarise_all(ranked: dict) -> dict:
    """
    Resolve URLs, fetch content, generate summaries for all scored articles.
    Articles that can't be resolved/fetched are dropped — no title-only summaries.
    """
    result = {"ar": [], "en": []}

    for lang in ("ar", "en"):
        articles = ranked.get(lang, [])
        print(f"\n[summariser] Processing {len(articles)} {lang.upper()} articles...")
        kept = dropped = 0

        for i, article in enumerate(articles, 1):
            title = article.get("title", "")
            url   = article.get("link", "")
            print(f"\n  {i}/{len(articles)} {title[:65]}...")

            content, real_url = fetch_article_content(url)
            if content is None:
                print(f"    ✗ Dropped — could not extract content")
                dropped += 1
                continue

            print(f"    ✓ {len(content)} chars | Summarising...", end=" ", flush=True)
            summary = summarise_content(content, lang)
            if summary is None:
                print("✗ Failed")
                dropped += 1
                continue

            print("✓")
            # Store the resolved real URL so newsletter links work
            updated = {**article, "summary": summary}
            # Always preserve raw_link as fallback
            if not updated.get("raw_link"):
                updated["raw_link"] = article.get("link", "")
            if real_url and real_url != url:
                bad = ("googleusercontent.com", "analytics", "google-analytics")
                if not any(b in real_url for b in bad):
                    updated["link"] = real_url
            result[lang].append(updated)
            kept += 1

        print(f"\n  [{lang.upper()}] {kept} summarised, {dropped} dropped")

    total = len(result["ar"]) + len(result["en"])
    print(f"\n[summariser] Complete — {total} articles with summaries")
    close_browser()
    return result


# ── Standalone test ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    from scraper import scrape_all
    from scorer  import score_and_rank

    print("[summariser] Scraping...")
    raw = scrape_all()
    print("[summariser] Scoring...")
    ranked = score_and_rank(raw)
    print("[summariser] Summarising...")
    result = summarise_all(ranked)

    for lang, label in [("ar", "Arabic"), ("en", "English")]:
        print(f"\n── {label} ──")
        for i, art in enumerate(result[lang], 1):
            print(f"  {i}. [{art['final_score']}pts] {art['title'][:70]}")
            print(f"     {art.get('summary','')[:200]}")