"""
summariser.py
Fetches full article content then generates summaries via local Ollama.

Google News RSS gives us CBMi... redirect URLs. This module resolves them
to real article URLs, fetches the page content, then summarises via Ollama.

No title-only summaries are ever generated. Articles that can't be
resolved or fetched are dropped entirely.
"""

import re
import time
import requests
from bs4 import BeautifulSoup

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
    bad = ("google.com", "googleusercontent.com", "gstatic.com", "googleapis.com", "ggpht.com")
    return bool(url) and url.startswith("http") and not any(b in url for b in bad)


def resolve_google_url(url: str) -> str | None:
    """Resolve a Google News CBMi... URL to the real publisher article URL."""
    if not url:
        return None
    if "news.google.com" not in url:
        return url if _is_valid_article_url(url) else None

    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT_FETCH, allow_redirects=True)

        # Best case: HTTP redirect landed on a non-Google page
        if _is_valid_article_url(resp.url):
            return resp.url

        html = resp.text

        # 1. JS window.location redirect
        m = re.search(r'window\.location(?:\.href)?\s*=\s*["\x27](https?://[^"\x27 ]{20,})["\x27]', html)
        if m and _is_valid_article_url(m.group(1)):
            return m.group(1)

        # 2. <link rel="canonical">
        m = re.search(r'<link[^>]+rel=["\x27]canonical["\x27][^>]+href=["\x27]([^"\x27<>]{20,})["\x27]', html, re.IGNORECASE)
        if m and _is_valid_article_url(m.group(1)):
            return m.group(1)

        # 3. og:url meta tag
        m = re.search(r'<meta[^>]+property=["\x27]og:url["\x27][^>]+content=["\x27]([^"\x27<>]{20,})["\x27]', html, re.IGNORECASE)
        if m and _is_valid_article_url(m.group(1)):
            return m.group(1)

        # 4. Any href pointing to a real article URL
        matches = re.findall(r'href=["\x27](https?://[^"\x27<> ]{30,})["\x27]', html)
        for href in matches:
            if _is_valid_article_url(href):
                return href

    except Exception as exc:
        print(f"    [resolve] Error: {exc}")

    return None

def fetch_article_content(url: str) -> str | None:
    """
    Resolve the URL if needed, then fetch and extract article body text.
    Returns cleaned text or None if content is unavailable/too short.
    """
    # Step 1: Resolve Google redirect if needed
    resolved_url = url
    if "news.google.com" in (url or ""):
        print(f"    [resolve] {url[:70]}...")
        resolved = resolve_google_url(url)
        if not resolved:
            print(f"    [resolve] ✗ Could not resolve URL")
            return None, None
        print(f"    [resolve] ✓ {resolved[:70]}")
        url = resolved
        resolved_url = resolved

    if not url or url == "#":
        return None

    # Step 2: Fetch article page
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT_FETCH,
                            allow_redirects=True)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
    except Exception as exc:
        print(f"    [fetch] Failed: {exc}")
        return None, None

    # Step 3: Extract body text
    try:
        soup = BeautifulSoup(resp.text, "lxml")

        for tag in soup(["script", "style", "nav", "header", "footer",
                         "aside", "figure", "figcaption", "form", "button",
                         "noscript", "iframe"]):
            tag.decompose()

        content = ""
        for selector in [
            "article",
            '[class*="article-body"]',
            '[class*="article-content"]',
            '[class*="post-content"]',
            '[class*="story-body"]',
            '[class*="news-body"]',
            '[class*="entry-content"]',
            '[class*="content-body"]',
            "main",
        ]:
            el = soup.select_one(selector)
            if el:
                content = el.get_text(separator=" ", strip=True)
                if len(content) >= MIN_CONTENT_LEN:
                    break

        if len(content) < MIN_CONTENT_LEN:
            paragraphs = soup.find_all("p")
            content = " ".join(p.get_text(strip=True) for p in paragraphs)

        content = re.sub(r"\s+", " ", content).strip()

        if len(content) < MIN_CONTENT_LEN:
            print(f"    [fetch] Content too short ({len(content)} chars)")
            return None

        return content[:3000], resolved_url

    except Exception as exc:
        print(f"    [fetch] Parse error: {exc}")
        return None, None


# ── Ollama summariser ─────────────────────────────────────────────────────────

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
            if real_url and real_url != url:
                updated["link"] = real_url
            result[lang].append(updated)
            kept += 1

        print(f"\n  [{lang.upper()}] {kept} summarised, {dropped} dropped")

    total = len(result["ar"]) + len(result["en"])
    print(f"\n[summariser] Complete — {total} articles with summaries")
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