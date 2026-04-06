"""
html_generator.py
Generates the weekly news HTML email from 4 approved article dicts.

Images are NOT fetched here — they must already be resolved as base64
data URIs in article["image_b64"] by image_resolver.py before this runs.

Expected input — a list of exactly 4 article dicts in this order:
    [0] Top Arabic article     (with image)
    [1] Middle Arabic article  (no image)
    [2] Middle English article (no image)
    [3] Bottom English article (with image)

Each article dict must have:
    {
        "title":     str,
        "summary":   str,
        "link":      str,
        "language":  "ar" | "en",
        "image_b64": str,   # base64 data URI — required for [0] and [3]
    }

Usage:
    from html_generator import generate_report
    path = generate_report(articles, issue_num="81", output_filename="weekly_news.html")
"""

import html as html_lib
import os
from datetime import datetime

try:
    from hijri_converter import Gregorian
    HAS_HIJRI = True
except ImportError:
    HAS_HIJRI = False

ARABIC_MONTHS = [
    "محرم", "صفر", "ربيع الأول", "ربيع الآخر",
    "جمادى الأولى", "جمادى الآخرة", "رجب", "شعبان",
    "رمضان", "شوال", "ذو القعدة", "ذو الحجة",
]
ARABIC_DAYS = [
    "الاثنين", "الثلاثاء", "الأربعاء",
    "الخميس", "الجمعة", "السبت", "الأحد",
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _e(text: str) -> str:
    return html_lib.escape(str(text or ""))


def _link(article: dict) -> str:
    """Return the best available link, HTML-escaped."""
    link     = article.get("link", "")
    raw_link = article.get("raw_link", "")
    bad      = ("googleusercontent.com", "analytics.js", "google-analytics.com")
    use = link if (link and not any(b in link for b in bad)) else raw_link
    return html_lib.escape(use or "#")


def _hijri_date(now: datetime) -> str:
    if HAS_HIJRI:
        try:
            h     = Gregorian.fromdate(now.date()).to_hijri()
            day   = ARABIC_DAYS[now.weekday()]
            month = ARABIC_MONTHS[h.month - 1]
            return f"{day} {h.day} {month} {h.year} هـ"
        except Exception:
            pass
    return now.strftime("%A, %b %d %Y")


def _img_tag(article: dict) -> str:
    """Return an <img> tag using the pre-resolved base64 image."""
    src = article.get("image_b64", "")
    if not src:
        return '<div style="width:100%;height:100%;min-height:210px;background:#01304e;"></div>'
    return f'<img src="{src}" alt="" style="width:100%;height:100%;object-fit:cover;display:block;">'


# ── CSS ───────────────────────────────────────────────────────────────────────
CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Tajawal:wght@400;500;700;800&family=Roboto:wght@400;500;700;900&display=swap');

  * { margin: 0; padding: 0; box-sizing: border-box; }

  :root {
    --navy:       #014169;
    --navy-card:  #01304e;
    --navy-deep:  #012238;
    --title:      #5fc6d2;
    --gold:       #c8a84b;
    --text-body:  #ffffff;
    --text-muted: #7aaabb;
    --link:       #5fc6d2;
  }

  body {
    background: var(--navy-deep);
    font-family: 'Roboto', 'Tajawal', sans-serif;
    margin: 0; padding: 24px 0;
  }

  .email-wrapper {
    max-width: 620px; margin: 0 auto;
    background: var(--navy); border-radius: 4px; overflow: hidden;
  }

  /* ── Header ── */
  .header {
    display: flex; justify-content: space-between; align-items: flex-start;
    padding: 18px 24px 14px; background: var(--navy-deep);
  }
  .header-en { direction: ltr; text-align: left; }
  .header-ar { direction: rtl; text-align: right; }
  .header-title {
    font-size: 24px; font-weight: 900; color: var(--title);
    line-height: 1.1; letter-spacing: -0.3px;
  }
  .header-title-ar {
    font-family: 'Tajawal', sans-serif;
    font-size: 24px; font-weight: 800; color: var(--title); line-height: 1.1;
  }
  .header-meta { font-size: 11px; color: var(--text-muted); margin-top: 4px; }

  /* ── Content ── */
  .content { padding: 16px; display: flex; flex-direction: column; gap: 12px; }

  /* ── Card base ── */
  .card { background: var(--navy-card); border-radius: 10px; overflow: hidden; }

  /* ── Top Arabic: text LEFT, image RIGHT (RTL) ── */
  .card-top {
    display: grid; grid-template-columns: 1fr 200px; min-height: 210px;
  }
  .card-top .card-image { overflow: hidden; }
  .card-top .card-text {
    padding: 20px 18px; direction: rtl; text-align: right;
    display: flex; flex-direction: column; justify-content: space-between;
  }

  /* ── Middle row ── */
  .card-row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }

  .card-mid-ar {
    direction: rtl; text-align: right; padding: 18px 16px;
    display: flex; flex-direction: column; justify-content: space-between;
  }
  .card-mid-en {
    direction: ltr; text-align: left; padding: 18px 16px;
    display: flex; flex-direction: column; justify-content: space-between;
  }

  /* ── Bottom English: image LEFT, text RIGHT (LTR) ── */
  .card-bottom {
    display: grid; grid-template-columns: 200px 1fr; min-height: 210px;
  }
  .card-bottom .card-image { overflow: hidden; }
  .card-bottom .card-text {
    padding: 20px 18px; direction: ltr; text-align: left;
    display: flex; flex-direction: column; justify-content: space-between;
  }

  /* ── Typography ── */
  .card-title-ar {
    font-family: 'Tajawal', sans-serif; font-size: 14px; font-weight: 700;
    color: var(--title); line-height: 1.6; margin-bottom: 10px;
  }
  .card-title-en {
    font-family: 'Roboto', sans-serif; font-size: 13px; font-weight: 700;
    color: var(--title); line-height: 1.5; margin-bottom: 10px;
  }
  .card-body-ar {
    font-family: 'Tajawal', sans-serif; font-size: 13px;
    color: var(--text-body); line-height: 1.8; flex: 1; margin-bottom: 12px;
  }
  .card-body-en {
    font-family: 'Roboto', sans-serif; font-size: 12.5px;
    color: var(--text-body); line-height: 1.75; flex: 1; margin-bottom: 12px;
  }
  .read-more {
    font-size: 12px; font-weight: 700; color: var(--link);
    text-decoration: underline; text-underline-offset: 3px; display: inline-block;
  }
  .read-more-ar { font-family: 'Tajawal', sans-serif; }
  .read-more-en { font-family: 'Roboto', sans-serif; }

  /* ── Footer ── */
  .footer {
    padding: 12px 24px; border-top: 1px solid rgba(200,168,75,0.25);
    display: flex; justify-content: space-between; align-items: center;
    background: var(--navy-deep);
  }
  .footer-icons { display: flex; gap: 8px; align-items: center; }
  .footer-icon {
    width: 26px; height: 26px; border: 1px solid var(--text-muted);
    border-radius: 5px; display: flex; align-items: center;
    justify-content: center; opacity: 0.55;
  }
  .footer-icon svg { width: 13px; height: 13px; fill: var(--text-muted); }
  .footer-tagline {
    font-family: 'Tajawal', sans-serif; font-size: 12px; font-weight: 500;
    color: var(--text-muted); direction: rtl;
  }
</style>
"""

FOOTER_ICONS = """
<div class="footer-icons">
  <div class="footer-icon">
    <svg viewBox="0 0 24 24"><path d="M20 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2zm0 4l-8 5-8-5V6l8 5 8-5v2z"/></svg>
  </div>
  <div class="footer-icon">
    <svg viewBox="0 0 24 24"><path d="M17 12h-5v5h5v-5zM16 1v2H8V1H6v2H5c-1.11 0-1.99.9-1.99 2L3 19c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2h-1V1h-2zm3 18H5V8h14v11z"/></svg>
  </div>
  <div class="footer-icon">
    <svg viewBox="0 0 24 24"><path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-7 3c1.93 0 3.5 1.57 3.5 3.5S13.93 13 12 13s-3.5-1.57-3.5-3.5S10.07 6 12 6zm7 13H5v-.23c0-.62.28-1.2.76-1.58C7.47 15.82 9.64 15 12 15s4.53.82 6.24 2.19c.48.38.76.97.76 1.58V19z"/></svg>
  </div>
</div>
"""


# ── Card builders ─────────────────────────────────────────────────────────────

def _card_top_arabic(article: dict) -> str:
    return f"""
    <div class="card card-top">
      <div class="card-text">
        <div>
          <div class="card-title-ar">{_e(article.get("title",""))}</div>
          <div class="card-body-ar">{_e(article.get("summary",""))}</div>
        </div>
        <a class="read-more read-more-ar" href="{_link(article)}">للمزيد</a>
      </div>
      <div class="card-image">{_img_tag(article)}</div>
    </div>"""


def _card_mid_arabic(article: dict) -> str:
    return f"""
    <div class="card card-mid-ar">
      <div>
        <div class="card-title-ar">{_e(article.get("title",""))}</div>
        <div class="card-body-ar">{_e(article.get("summary",""))}</div>
      </div>
      <a class="read-more read-more-ar" href="{_link(article)}">للمزيد</a>
    </div>"""


def _card_mid_english(article: dict) -> str:
    return f"""
    <div class="card card-mid-en">
      <div>
        <div class="card-title-en">{_e(article.get("title",""))}</div>
        <div class="card-body-en">{_e(article.get("summary",""))}</div>
      </div>
      <a class="read-more read-more-en" href="{_link(article)}">Read More...</a>
    </div>"""


def _card_bottom_english(article: dict) -> str:
    return f"""
    <div class="card card-bottom">
      <div class="card-image">{_img_tag(article)}</div>
      <div class="card-text">
        <div>
          <div class="card-title-en">{_e(article.get("title",""))}</div>
          <div class="card-body-en">{_e(article.get("summary",""))}</div>
        </div>
        <a class="read-more read-more-en" href="{_link(article)}">Read More...</a>
      </div>
    </div>"""


# ── Public entry point ────────────────────────────────────────────────────────

def generate_report(
    articles: list,
    issue_num: str = "1",
    output_filename: str = "weekly_news.html",
    custom_en_date: str = None,
    custom_ar_date: str = None,
) -> str:
    """
    Generate the weekly news HTML file from 4 approved articles.

    Parameters
    ----------
    articles : list of 4 dicts — [top AR, mid AR, mid EN, bottom EN]
    issue_num       : issue number for the header
    output_filename : path to write the HTML file
    custom_en_date  : override English date string
    custom_ar_date  : override Arabic/Hijri date string

    Returns
    -------
    Absolute path to the generated HTML file.
    """
    if len(articles) < 4:
        raise ValueError(f"Expected 4 articles, got {len(articles)}")

    now     = datetime.now()
    en_date = custom_en_date or now.strftime("%A, %b %d %Y")
    ar_date = custom_ar_date or _hijri_date(now)

    html_content = f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Weekly News | أخبار الأسبوع</title>
{CSS}
</head>
<body>
<div class="email-wrapper">

  <div class="header">
    <div class="header-en">
      <div class="header-title">Weekly News</div>
      <div class="header-meta">Issue {_e(issue_num)} | {_e(en_date)}</div>
    </div>
    <div class="header-ar">
      <div class="header-title-ar">أخبار الأسبوع</div>
      <div class="header-meta">العدد {_e(issue_num)} | {_e(ar_date)}</div>
    </div>
  </div>

  <div class="content">
    {_card_top_arabic(articles[0])}
    <div class="card-row">
      {_card_mid_english(articles[2])}
      {_card_mid_arabic(articles[1])}
    </div>
    {_card_bottom_english(articles[3])}
  </div>

  <div class="footer">
    {FOOTER_ICONS}
    <div class="footer-tagline">دليلك لقرار واثق</div>
  </div>

</div>
</body>
</html>"""

    with open(output_filename, "w", encoding="utf-8") as f:
        f.write(html_content)

    path = os.path.abspath(output_filename)
    print(f"[html_generator] Saved → {path}")
    return path