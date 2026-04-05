"""
summariser.py
Fetches the full article content from the article URL, then generates
a short news summary using a local Ollama model.

Input  : scored dict from scorer.score_and_rank() — {"ar": [...], "en": [...]}
Output : same structure with "summary" field added to each article

Articles where content cannot be fetched are dropped entirely.
No title-only summaries are ever generated.
"""

import re
import requests
from bs4 import BeautifulSoup

# ── Config ────────────────────────────────────────────────────────────────────
OLLAMA_URL      = "http://localhost:11434/api/generate"
MODEL           = "qwen2.5:14b"
TIMEOUT_OLLAMA  = 120
TIMEOUT_FETCH   = 15
MIN_CONTENT_LEN = 150   # minimum chars to consider content usable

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
The tone should be neutral and professional, suitable for publication in a company's internal weekly newsletter.
Do not start with "Summary:" or any introduction — write the text directly.

Article content:
{content}

Summary:"""


# ── Content fetcher ───────────────────────────────────────────────────────────

def fetch_article_content(url: str) -> str | None:
    """
    Fetch and extract the main body text from an article URL.
    Returns cleaned text, or None if content is unavailable or too short.
    """
    if not url or url == "#":
        return None

    try:
        resp = requests.get(
            url, headers=HEADERS,
            timeout=TIMEOUT_FETCH,
            allow_redirects=True
        )
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
    except Exception as exc:
        print(f"    [fetch] Failed to retrieve: {exc}")
        return None

    try:
        soup = BeautifulSoup(resp.text, "lxml")

        # Remove clutter
        for tag in soup(["script", "style", "nav", "header", "footer",
                         "aside", "figure", "figcaption", "form", "button",
                         "noscript", "iframe"]):
            tag.decompose()

        # Try common article body selectors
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

        # Fallback: all paragraphs
        if len(content) < MIN_CONTENT_LEN:
            paragraphs = soup.find_all("p")
            content = " ".join(p.get_text(strip=True) for p in paragraphs)

        content = re.sub(r"\s+", " ", content).strip()

        if len(content) < MIN_CONTENT_LEN:
            print(f"    [fetch] Content too short ({len(content)} chars) — skipping")
            return None

        # Trim to keep prompt manageable
        return content[:3000]

    except Exception as exc:
        print(f"    [fetch] Parse error: {exc}")
        return None


# ── Ollama summariser ─────────────────────────────────────────────────────────

def summarise_content(content: str, lang: str) -> str | None:
    """
    Send article content to Ollama and return the generated summary.
    Returns None on any failure.
    """
    prompt = (PROMPT_AR if lang == "ar" else PROMPT_EN).format(content=content)

    payload = {
        "model":  MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.4,
            "num_predict": 250,
        },
    }

    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=TIMEOUT_OLLAMA)
        resp.raise_for_status()
        summary = resp.json().get("response", "").strip()
        return summary if summary else None

    except requests.exceptions.ConnectionError:
        print(f"\n  [summariser] Cannot connect to Ollama at {OLLAMA_URL}")
        print(f"  [summariser] Run: ollama serve")
        return None

    except requests.exceptions.Timeout:
        print(f"\n  [summariser] Ollama timed out")
        return None

    except Exception as exc:
        print(f"\n  [summariser] Error: {exc}")
        return None


# ── Public entry point ────────────────────────────────────────────────────────

def summarise_all(ranked: dict) -> dict:
    """
    Fetch article content and generate summaries for all scored articles.

    Articles where content cannot be fetched are dropped entirely —
    no title-only summaries are ever produced.

    Parameters
    ----------
    ranked : output from scorer.score_and_rank() — {"ar": [...], "en": [...]}

    Returns
    -------
    Same structure with "summary" added, articles with no usable content removed.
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
            print(f"    URL: {url[:70]}")

            # Step 1 — fetch article content
            content = fetch_article_content(url)
            if content is None:
                print(f"    ✗ Dropped — could not extract content")
                dropped += 1
                continue

            print(f"    ✓ {len(content)} chars extracted")

            # Step 2 — summarise from content
            print(f"    Summarising...", end=" ", flush=True)
            summary = summarise_content(content, lang)
            if summary is None:
                print("✗ Failed — dropping article")
                dropped += 1
                continue

            print("✓")
            result[lang].append({**article, "summary": summary})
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

    print("[summariser] Fetching content and summarising...")
    result = summarise_all(ranked)

    for lang, label in [("ar", "Arabic"), ("en", "English")]:
        print(f"\n── {label} Summaries ──────────────────────────────────")
        for i, art in enumerate(result[lang], 1):
            print(f"\n  {i}. [{art['final_score']}pts] {art['title'][:70]}")
            print(f"     {art.get('summary', '')[:200]}")
