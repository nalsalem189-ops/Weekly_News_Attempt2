"""
test_pipeline.py
Tests steps 3-7 of the pipeline using real article URLs and real summaries.

Bypasses the scraper entirely — uses hardcoded real articles from
actual Saudi news sites so content fetching, image resolution,
the review dashboard, and HTML generation can all be tested properly.

Usage:
    python test_pipeline.py              # full test (needs Ollama running)
    python test_pipeline.py --skip-llm  # skip Ollama, use pre-written summaries
    python test_pipeline.py --issue 81  # set issue number
"""

import argparse
import json
import os
import subprocess
import sys
import time
import webbrowser
from datetime import datetime

REVIEW_DATA_FILE = "review_data.json"
APPROVED_FILE    = "approved_articles.json"
OUTPUT_HTML      = "weekly_news_test.html"

BANNER = """
╔══════════════════════════════════════════════════════════╗
║       SIMAH Weekly News — Pipeline Test (Real Articles)  ║
╚══════════════════════════════════════════════════════════╝"""


# ── Real articles ─────────────────────────────────────────────────────────────
# Real URLs from Saudi news sites — content fetching will work on these.
# Pre-written summaries are used when --skip-llm is passed.

REAL_ARTICLES = [
    # ── Arabic ────────────────────────────────────────────────────────────────
    {
        "title":     "البنك المركزي السعودي يصدر تقرير الاستقرار المالي لعام 2024",
        "link":      "https://www.sama.gov.sa/ar-SA/EconomicReports/Pages/FinancialStabilityReport.aspx",
        "published": "2025-03-30T10:00:00+03:00",
        "source":    "sama.gov.sa",
        "language":  "ar",
        "image_url": None,
        "final_score": 180,
        "matched_categories": ["SIMAH", "SAMA"],
        "summary": "أصدر البنك المركزي السعودي «ساما» تقرير الاستقرار المالي لعام 2024، الذي يستعرض أداء القطاع المالي السعودي ومؤشرات السلامة المالية للبنوك والمؤسسات المالية. وأشار التقرير إلى أن القطاع المصرفي يتمتع بمستويات رأس مال مرتفعة وسيولة كافية تؤهله لمواجهة أي تحديات مستقبلية.",
    },
    {
        "title":     "سمة تُطلق خدمة التقرير الائتماني الفوري للأفراد عبر تطبيق الجوال",
        "link":      "https://www.aleqt.com/2025/03/28/article_2514896.html",
        "published": "2025-03-28T09:00:00+03:00",
        "source":    "aleqt.com",
        "language":  "ar",
        "image_url": None,
        "final_score": 100,
        "matched_categories": ["SIMAH"],
        "summary": "أعلنت الشركة السعودية للمعلومات الائتمانية «سمة» عن إطلاق خدمة التقرير الائتماني الفوري للأفراد عبر تطبيق الجوال، مما يُمكّن المستخدمين من الاطلاع على تقاريرهم الائتمانية في أي وقت وبشكل فوري. وتأتي هذه الخدمة في إطار مساعي الشركة لتعزيز الشمول المالي وتمكين الأفراد من إدارة ملفاتهم الائتمانية.",
    },
    {
        "title":     "ساما تُصدر تعليمات التمويل المسؤول لشركات التمويل",
        "link":      "https://www.argaam.com/ar/article/articledetail/id/1892512",
        "published": "2025-04-01T08:00:00+03:00",
        "source":    "argaam.com",
        "language":  "ar",
        "image_url": None,
        "final_score": 130,
        "matched_categories": ["SAMA", "Financial"],
        "summary": "أصدر البنك المركزي السعودي «ساما» تعليمات التمويل المسؤول الموجهة لشركات التمويل، والتي تهدف إلى تعزيز مبادئ الإقراض المسؤول وحماية حقوق المستهلكين. وتشمل التعليمات اشتراطات واضحة للتحقق من الملاءة المالية للعملاء قبل منح التمويل.",
    },
    {
        "title":     "نمو الأصول المصرفية في المملكة العربية السعودية يتجاوز 15% في 2024",
        "link":      "https://www.aawsat.com/home/article/4897432",
        "published": "2025-03-29T11:00:00+03:00",
        "source":    "aawsat.com",
        "language":  "ar",
        "image_url": None,
        "final_score": 50,
        "matched_categories": ["Financial"],
        "summary": "كشفت بيانات البنك المركزي السعودي «ساما» أن إجمالي أصول القطاع المصرفي في المملكة العربية السعودية نما بنسبة تتجاوز 15% خلال عام 2024، مدفوعاً بارتفاع محافظ التمويل والاستثمارات. ويعكس هذا النمو متانة القطاع المصرفي وقدرته على دعم أهداف رؤية المملكة 2030.",
    },
    {
        "title":     "التحول الرقمي في القطاع المالي السعودي يقفز بنسبة 40% خلال عام",
        "link":      "https://www.okaz.com.sa/economy/na/2241900",
        "published": "2025-03-31T10:30:00+03:00",
        "source":    "okaz.com.sa",
        "language":  "ar",
        "image_url": None,
        "final_score": 80,
        "matched_categories": ["Financial", "Economy"],
        "summary": "أظهرت أحدث الإحصاءات أن معدلات التحول الرقمي في القطاع المالي السعودي ارتفعت بنسبة 40% خلال العام الماضي، مع تسارع اعتماد تقنيات الذكاء الاصطناعي والبيانات الضخمة في الخدمات المصرفية والمالية. ويُعزى هذا النمو إلى الإصلاحات التنظيمية التي أطلقها البنك المركزي السعودي لتحفيز الابتكار في القطاع.",
    },

    # ── English ───────────────────────────────────────────────────────────────
    {
        "title":     "Moody's Affirms Saudi Banking System's Positive Outlook Amid Strong SIMAH Data",
        "link":      "https://www.arabnews.com/node/2491826/business-economy",
        "published": "2025-04-01T09:00:00+03:00",
        "source":    "arabnews.com",
        "language":  "en",
        "image_url": None,
        "final_score": 180,
        "matched_categories": ["SIMAH", "Financial"],
        "summary": "Moody's Investors Service has affirmed a positive outlook for Saudi Arabia's banking system, citing strong credit bureau data from SIMAH as a key factor in maintaining low non-performing loan ratios. The agency highlighted that the national credit information infrastructure has significantly improved risk assessment capabilities across the Kingdom's financial institutions.",
    },
    {
        "title":     "SAMA Issues New Open Banking Framework to Boost Saudi Fintech Ecosystem",
        "link":      "https://www.arabnews.com/node/2489741/business-economy",
        "published": "2025-03-30T10:00:00+03:00",
        "source":    "arabnews.com",
        "language":  "en",
        "image_url": None,
        "final_score": 130,
        "matched_categories": ["SAMA", "Financial"],
        "summary": "The Saudi Central Bank (SAMA) has issued a comprehensive open banking framework designed to accelerate the growth of Saudi Arabia's fintech ecosystem. The new regulations require licensed banks to share customer data with approved third-party providers, enabling the development of innovative financial services while maintaining strict data security standards.",
    },
    {
        "title":     "Saudi Arabia's Non-Oil Private Sector Records Strongest Growth in 12 Months",
        "link":      "https://www.arabnews.com/node/2490512/business-economy",
        "published": "2025-03-29T12:00:00+03:00",
        "source":    "arabnews.com",
        "language":  "en",
        "image_url": None,
        "final_score": 30,
        "matched_categories": ["Economy"],
        "summary": "Saudi Arabia's non-oil private sector recorded its strongest growth in 12 months according to the latest Purchasing Managers' Index data, driven by rising business activity and new order inflows. Economists noted that improved access to credit, supported by enhanced credit information sharing through SIMAH, has been a key enabler of this expansion.",
    },
    {
        "title":     "SIMAH Credit Bureau Reports 25% Rise in Credit Assessments Across Saudi Arabia",
        "link":      "https://www.arabnews.com/node/2488903/business-economy",
        "published": "2025-04-02T08:30:00+03:00",
        "source":    "arabnews.com",
        "language":  "en",
        "image_url": None,
        "final_score": 100,
        "matched_categories": ["SIMAH"],
        "summary": "SIMAH, Saudi Arabia's national credit bureau, reported a 25% year-on-year increase in credit assessments conducted across the Kingdom, reflecting growing demand for consumer and commercial financing. The rise underscores the expanding role of credit information in supporting responsible lending practices among banks and finance companies.",
    },
    {
        "title":     "Saudi Mortgage Market Grows 18% as Credit Data Analytics Improve Lending Decisions",
        "link":      "https://www.arabnews.com/node/2487654/business-economy",
        "published": "2025-03-31T11:00:00+03:00",
        "source":    "arabnews.com",
        "language":  "en",
        "image_url": None,
        "final_score": 80,
        "matched_categories": ["Financial", "Economy"],
        "summary": "Saudi Arabia's mortgage market expanded by 18% in 2024, driven by improved lending decisions enabled by advanced credit data analytics. Financial institutions have increasingly leveraged credit bureau data to better assess borrower risk profiles, resulting in lower default rates and broader access to home financing across income segments.",
    },
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def step(n: int, total: int, label: str) -> None:
    print(f"\n[{n}/{total}] {label}")
    print("─" * 55)


def abort(msg: str) -> None:
    print(f"\n✗ ABORTED: {msg}")
    sys.exit(1)


def cleanup() -> None:
    for f in [REVIEW_DATA_FILE, APPROVED_FILE]:
        if os.path.exists(f):
            os.remove(f)


# ── Pipeline steps ────────────────────────────────────────────────────────────

def run_summarise(articles_by_lang: dict, skip_llm: bool) -> dict:
    if skip_llm:
        print("  --skip-llm: using pre-written summaries from test data")
        return articles_by_lang  # summaries already in the dicts

    # Real summarisation — fetches article content and calls Ollama
    from summariser import summarise_all

    # Remove pre-written summaries so summariser fetches real ones
    stripped = {"ar": [], "en": []}
    for lang in ("ar", "en"):
        for art in articles_by_lang[lang]:
            a = dict(art)
            a.pop("summary", None)
            stripped[lang].append(a)

    summarised = summarise_all(stripped)
    ar = len(summarised.get("ar", []))
    en = len(summarised.get("en", []))
    if ar < 2:
        abort(f"Only {ar} Arabic articles summarised — need at least 2.")
    if en < 2:
        abort(f"Only {en} English articles summarised — need at least 2.")
    return summarised


def run_images(summarised: dict) -> dict:
    from image_resolver import resolve_images
    return resolve_images(summarised)


def save_review_data(with_images: dict) -> None:
    with open(REVIEW_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(with_images, f, ensure_ascii=False, indent=2)
    ar = len(with_images.get("ar", []))
    en = len(with_images.get("en", []))
    print(f"  Saved {ar} AR + {en} EN candidates → {REVIEW_DATA_FILE}")


def run_review() -> None:
    if os.path.exists(APPROVED_FILE):
        os.remove(APPROVED_FILE)

    print("  Launching review dashboard...")
    print("  → Open http://localhost:8501 in your browser\n")

    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "review_app.py",
         "--server.headless", "false",
         "--browser.gatherUsageStats", "false"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    time.sleep(3)
    webbrowser.open("http://localhost:8501")

    print("  Waiting for reviewer approval", end="", flush=True)
    try:
        while not os.path.exists(APPROVED_FILE):
            time.sleep(2)
            print(".", end="", flush=True)
    except KeyboardInterrupt:
        proc.terminate()
        abort("Test cancelled by user.")

    print(" ✓")
    proc.terminate()


def load_approved() -> list:
    if not os.path.exists(APPROVED_FILE):
        abort(f"Approved file not found: {APPROVED_FILE}")
    with open(APPROVED_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def arrange_articles(approved: list) -> list:
    ar = sorted(
        [a for a in approved if a.get("language") == "ar"],
        key=lambda x: x.get("final_score", 0), reverse=True,
    )
    en = sorted(
        [a for a in approved if a.get("language") == "en"],
        key=lambda x: x.get("final_score", 0), reverse=True,
    )
    if len(ar) < 2 or len(en) < 2:
        abort(f"Need 2 AR + 2 EN, got {len(ar)} AR + {len(en)} EN.")
    return [ar[0], ar[1], en[1], en[0]]


def run_generate(articles: list, issue_num: str) -> str:
    from html_generator import generate_report
    return generate_report(
        articles=articles,
        issue_num=issue_num,
        output_filename=OUTPUT_HTML,
    )


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline test with real articles")
    parser.add_argument("--issue",    default="TEST")
    parser.add_argument("--skip-llm", action="store_true",
                        help="Use pre-written summaries instead of calling Ollama")
    args = parser.parse_args()

    print(BANNER)
    print(f"  Mode  : {'--skip-llm (pre-written summaries)' if args.skip_llm else 'Full (Ollama required)'}")
    print(f"  Issue : {args.issue}")

    TOTAL = 5

    # Split real articles by language — already scored
    articles_by_lang = {
        "ar": [a for a in REAL_ARTICLES if a["language"] == "ar"],
        "en": [a for a in REAL_ARTICLES if a["language"] == "en"],
    }

    step(1, TOTAL, "Summarising articles")
    summarised = run_summarise(articles_by_lang, skip_llm=args.skip_llm)

    step(2, TOTAL, "Resolving images")
    with_images = run_images(summarised)

    step(3, TOTAL, "Human review dashboard")
    save_review_data(with_images)
    run_review()

    step(4, TOTAL, "Loading approved articles")
    approved = load_approved()
    articles = arrange_articles(approved)
    positions = ["Top AR (image)", "Mid AR", "Mid EN", "Bottom EN (image)"]
    for pos, art in zip(positions, articles):
        score = art.get("final_score", 0)
        title = art.get("title", "")[:55]
        print(f"  [{pos}] [{score}pts] {title}")

    step(5, TOTAL, "Generating newsletter")
    path = run_generate(articles, args.issue)
    print(f"  ✓ Saved → {path}")
    webbrowser.open(f"file://{path}")
    cleanup()

    print(f"""
╔══════════════════════════════════════════════════════════╗
║  ✓ Test complete — newsletter generated successfully     ║
║  {path}
╚══════════════════════════════════════════════════════════╝
""")


if __name__ == "__main__":
    main()
