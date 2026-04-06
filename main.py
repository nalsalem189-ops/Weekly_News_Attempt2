"""
main.py
Orchestrates the full weekly news pipeline.

Steps:
    1. Scrape   — fetch articles from Google News RSS
    2. Score    — rank by keyword category, split by language
    3. Summarise— fetch article content, generate summaries via Ollama
    4. Images   — resolve images for all candidates (scraped → Bing → fallback)
    5. Review   — launch Streamlit dashboard, wait for human approval
    6. Generate — build HTML newsletter from approved articles
    7. Open     — open the newsletter in the default browser

Usage:
    python main.py              # full pipeline
    python main.py --issue 81   # set issue number
"""

import argparse
import json
import os
import subprocess
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

# ── File paths ────────────────────────────────────────────────────────────────
REVIEW_DATA_FILE = "review_data.json"
APPROVED_FILE    = "approved_articles.json"
STATUS_FILE      = "pipeline_status.json"
OUTPUT_HTML      = "weekly_news.html"

BANNER = """
╔══════════════════════════════════════════════════════════╗
║           SIMAH Weekly News — Automated Pipeline         ║
╚══════════════════════════════════════════════════════════╝"""


def step(n: int, total: int, label: str) -> None:
    print(f"\n[{n}/{total}] {label}")
    print("─" * 55)


def abort(msg: str) -> None:
    print(f"\n✗ ABORTED: {msg}")
    sys.exit(1)


# ── Pipeline steps ────────────────────────────────────────────────────────────

def run_scrape() -> list:
    from scraper import scrape_all
    articles = scrape_all()
    if not articles:
        abort("No articles were scraped. Check your internet connection and try again.")
    return articles


def run_score(raw_articles: list) -> dict:
    from scorer import score_and_rank
    ranked = score_and_rank(raw_articles)
    ar_count = len(ranked.get("ar", []))
    en_count = len(ranked.get("en", []))
    if ar_count == 0 and en_count == 0:
        abort("No articles passed scoring. Keywords may not match current news.")
    print(f"  Arabic candidates : {ar_count}")
    print(f"  English candidates: {en_count}")
    return ranked


def run_summarise(ranked: dict) -> dict:
    from summariser import summarise_all
    summarised = summarise_all(ranked)
    ar_count = len(summarised.get("ar", []))
    en_count = len(summarised.get("en", []))
    if ar_count < 2:
        abort(f"Only {ar_count} Arabic articles summarised — need at least 2.")
    if en_count < 2:
        abort(f"Only {en_count} English articles summarised — need at least 2.")
    return summarised


def run_images(summarised: dict) -> dict:
    from image_resolver import resolve_images
    with_images = resolve_images(summarised)
    return with_images


def save_review_data(with_images: dict) -> None:
    with open(REVIEW_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(with_images, f, ensure_ascii=False, indent=2)
    ar = len(with_images.get("ar", []))
    en = len(with_images.get("en", []))
    print(f"  Saved {ar} AR + {en} EN candidates → {REVIEW_DATA_FILE}")


def run_review(streamlit_proc) -> None:
    """Wait for human to approve articles via the already-running Streamlit app."""
    print("  Waiting for reviewer approval", end="", flush=True)
    try:
        while not os.path.exists(APPROVED_FILE):
            time.sleep(2)
            print(".", end="", flush=True)
    except KeyboardInterrupt:
        streamlit_proc.terminate()
        abort("Pipeline cancelled by user.")
    print(" ✓")
    streamlit_proc.terminate()


def load_approved() -> list:
    if not os.path.exists(APPROVED_FILE):
        abort(f"Approved articles file not found: {APPROVED_FILE}")
    with open(APPROVED_FILE, "r", encoding="utf-8") as f:
        articles = json.load(f)
    if len(articles) < 4:
        abort(f"Expected 4 approved articles, got {len(articles)}")
    return articles


def arrange_articles(approved: list) -> list:
    """
    Arrange 4 approved articles into the correct order for html_generator:
        [0] top Arabic     (with image)
        [1] middle Arabic  (no image)
        [2] middle English (no image)
        [3] bottom English (with image)

    The reviewer selects 2 AR and 2 EN. We put the higher-scored
    article of each pair in the image position.
    """
    ar = [a for a in approved if a.get("language") == "ar"]
    en = [a for a in approved if a.get("language") == "en"]

    if len(ar) < 2 or len(en) < 2:
        abort(f"Need 2 AR and 2 EN articles, got {len(ar)} AR and {len(en)} EN.")

    # Sort each pair by score descending — higher score gets the image slot
    ar.sort(key=lambda x: x.get("final_score", 0), reverse=True)
    en.sort(key=lambda x: x.get("final_score", 0), reverse=True)

    return [ar[0], ar[1], en[1], en[0]]
    # [0] top AR with image = highest score AR
    # [1] mid AR no image   = second AR
    # [2] mid EN no image   = second EN
    # [3] bot EN with image = highest score EN


def run_generate(articles: list, issue_num: str) -> str:
    from html_generator import generate_report
    path = generate_report(
        articles=articles,
        issue_num=issue_num,
        output_filename=OUTPUT_HTML,
    )
    return path


def write_status(step: str) -> None:
    """Write current pipeline step so the review dashboard loading screen can show it."""
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump({"step": step}, f)


def cleanup() -> None:
    """Remove intermediate files after successful run."""
    for f in [REVIEW_DATA_FILE, APPROVED_FILE, STATUS_FILE]:
        if os.path.exists(f):
            os.remove(f)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="SIMAH Weekly News Pipeline")
    parser.add_argument("--issue", default=None, help="Issue number (auto-increments if omitted)")
    args = parser.parse_args()

    # Auto issue number based on current week if not provided
    issue_num = args.issue or str(datetime.now().isocalendar()[1])

    print(BANNER)
    print(f"  Issue #{issue_num}  |  {datetime.now().strftime('%A, %B %d %Y')}")

    # Clean leftover files from previous runs
    for f in [REVIEW_DATA_FILE, APPROVED_FILE, STATUS_FILE]:
        if os.path.exists(f): os.remove(f)

    # Launch Streamlit early so the loading screen shows during pipeline
    print("  Launching review dashboard (loading screen)...")
    streamlit_proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "review_app.py",
         "--server.headless", "false",
         "--browser.gatherUsageStats", "false"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(3)
    webbrowser.open("http://localhost:8501")

    TOTAL = 7

    # ── Step 1: Scrape ────────────────────────────────────────────────────────
    step(1, TOTAL, "Scraping news sites via Google News RSS")
    write_status("Scraping news sites...")
    raw_articles = run_scrape()
    print(f"  ✓ {len(raw_articles)} raw articles collected")

    # ── Step 2: Score ─────────────────────────────────────────────────────────
    step(2, TOTAL, "Scoring and ranking articles")
    write_status("Scoring and ranking articles...")
    ranked = run_score(raw_articles)

    # ── Step 3: Summarise ─────────────────────────────────────────────────────
    step(3, TOTAL, "Fetching article content and generating summaries")
    write_status("Fetching content and generating summaries...")
    summarised = run_summarise(ranked)

    # ── Step 4: Images ───────────────────────────────────────────────────────
    step(4, TOTAL, "Resolving images for candidate articles")
    write_status("Resolving images...")
    with_images = run_images(summarised)

    # ── Step 5: Review ────────────────────────────────────────────────────────
    step(5, TOTAL, "Human review — select 2 Arabic + 2 English articles")
    write_status("ready")
    save_review_data(with_images)
    run_review(streamlit_proc)

    # ── Step 6: Load approved + arrange ──────────────────────────────────────
    step(6, TOTAL, "Loading approved articles")
    approved = load_approved()
    articles = arrange_articles(approved)
    print(f"  ✓ Articles arranged:")
    for i, art in enumerate(articles):
        positions = ["Top AR (image)", "Mid AR", "Mid EN", "Bottom EN (image)"]
        score = art.get("final_score", 0)
        title = art.get("title", "")[:60]
        print(f"    [{positions[i]}] [{score}pts] {title}")

    # ── Step 7: Generate + open ───────────────────────────────────────────────
    step(7, TOTAL, "Generating HTML newsletter")
    path = run_generate(articles, issue_num)
    print(f"  ✓ Newsletter saved → {path}")

    webbrowser.open(f"file://{path}")
    cleanup()

    print(f"""
╔══════════════════════════════════════════════════════════╗
║  ✓ Pipeline complete — Issue #{issue_num} ready          
║  {path}
╚══════════════════════════════════════════════════════════╝
""")


if __name__ == "__main__":
    main()