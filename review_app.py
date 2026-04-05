"""
review_app.py
Human review dashboard for the weekly news pipeline.

Flow:
    Page 1 — Show top Arabic articles, human selects exactly 2
    Page 2 — Show top English articles, human selects exactly 2
    Done   — Saves approved_articles.json and closes

Each article with a photo (top AR, bottom EN) shows:
    - Auto-fetched image (from scraper / Bing)
    - Option to upload a replacement image
    - Reviewer picks which one to use

Run with:
    streamlit run review_app.py

Reads  : review_data.json      (written by main.py)
Writes : approved_articles.json (read by main.py after this closes)
"""

import base64
import json
import os

import streamlit as st

# ── Config ────────────────────────────────────────────────────────────────────
REVIEW_DATA_FILE = "review_data.json"
APPROVED_FILE    = "approved_articles.json"
SELECT_COUNT     = 2

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Weekly News Review",
    page_icon="📰",
    layout="wide",
)

# ── Theme ─────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Tajawal:wght@400;700;800&family=Roboto:wght@400;700;900&display=swap');

  .stApp { background-color: #012238 !important; }
  #MainMenu, footer, header { visibility: hidden; }

  .review-header {
    display: flex; justify-content: space-between; align-items: center;
    padding: 18px 0 16px;
    border-bottom: 1px solid rgba(200,168,75,0.3);
    margin-bottom: 28px;
  }
  .review-title-en {
    font-family: 'Roboto', sans-serif;
    font-size: 26px; font-weight: 900; color: #5fc6d2;
  }
  .review-title-ar {
    font-family: 'Tajawal', sans-serif;
    font-size: 26px; font-weight: 800; color: #5fc6d2; direction: rtl;
  }
  .review-subtitle { font-size: 13px; color: #7aaabb; margin-top: 3px; }

  .progress-bar { display: flex; gap: 8px; margin-bottom: 24px; }
  .progress-step { flex: 1; height: 4px; border-radius: 2px; background: rgba(95,198,210,0.15); }
  .progress-step.active { background: #5fc6d2; }
  .progress-step.done   { background: rgba(95,198,210,0.45); }

  .article-card {
    background: #01304e; border-radius: 12px; overflow: hidden;
    border: 2px solid transparent; margin-bottom: 4px;
  }
  .article-card.selected { border-color: #5fc6d2; }
  .article-card img { width: 100%; height: 150px; object-fit: cover; display: block; }

  .article-card-body { padding: 14px 16px; }
  .article-score {
    font-family: 'Roboto', monospace; font-size: 11px; font-weight: 700;
    color: #c8a84b; margin-bottom: 6px; letter-spacing: 1px;
  }
  .article-title-ar {
    font-family: 'Tajawal', sans-serif; font-size: 14px; font-weight: 700;
    color: #5fc6d2; line-height: 1.55; margin-bottom: 8px;
    direction: rtl; text-align: right;
  }
  .article-title-en {
    font-family: 'Roboto', sans-serif; font-size: 13px; font-weight: 700;
    color: #5fc6d2; line-height: 1.45; margin-bottom: 8px;
  }
  .article-summary-ar {
    font-family: 'Tajawal', sans-serif; font-size: 12px; color: #ffffff;
    line-height: 1.7; direction: rtl; text-align: right;
  }
  .article-summary-en {
    font-family: 'Roboto', sans-serif; font-size: 12px;
    color: #ffffff; line-height: 1.65;
  }

  .section-label {
    font-family: 'Tajawal', sans-serif; font-size: 18px; font-weight: 700;
    color: #5fc6d2; margin-bottom: 20px; padding-bottom: 8px;
    border-bottom: 1px solid rgba(95,198,210,0.2);
  }
  .instruction {
    background: rgba(95,198,210,0.08); border: 1px solid rgba(95,198,210,0.2);
    border-radius: 8px; padding: 12px 16px; font-size: 13px; color: #7aaabb;
    margin-bottom: 24px;
  }
  .img-label {
    font-size: 11px; font-weight: 700; color: #7aaabb;
    letter-spacing: 1px; text-transform: uppercase; margin-bottom: 6px;
  }
  .img-selected-badge {
    display: inline-block; background: #5fc6d2; color: #012238;
    font-size: 10px; font-weight: 700; padding: 2px 8px;
    border-radius: 4px; margin-bottom: 6px;
  }

  .stButton > button {
    background: #014169 !important; color: #5fc6d2 !important;
    border: 1.5px solid #5fc6d2 !important; border-radius: 8px !important;
    font-weight: 700 !important; font-size: 14px !important;
    padding: 10px 28px !important;
  }
  .stButton > button:hover { background: #5fc6d2 !important; color: #012238 !important; }
  .stButton > button:disabled { opacity: 0.35 !important; }

  .stCheckbox label { color: #b8d8e0 !important; font-size: 13px !important; }

  .done-box { text-align: center; padding: 48px 24px; }
  .done-icon { font-size: 56px; margin-bottom: 16px; }
  .done-title {
    font-family: 'Roboto', sans-serif; font-size: 24px; font-weight: 900;
    color: #5fc6d2; margin-bottom: 8px;
  }
  .done-sub { font-size: 14px; color: #7aaabb; }
</style>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────

def file_to_b64(uploaded_file) -> str:
    """Convert a Streamlit uploaded file to a base64 data URI."""
    raw  = uploaded_file.read()
    mime = uploaded_file.type or "image/jpeg"
    b64  = base64.b64encode(raw).decode()
    return f"data:{mime};base64,{b64}"


def load_review_data() -> dict:
    if not os.path.exists(REVIEW_DATA_FILE):
        st.error(f"❌ Cannot find `{REVIEW_DATA_FILE}`. Run `main.py` first.")
        st.stop()
    with open(REVIEW_DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_approved(articles: list) -> None:
    with open(APPROVED_FILE, "w", encoding="utf-8") as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)


def render_header() -> None:
    st.markdown("""
    <div class="review-header">
      <div>
        <div class="review-title-en">Weekly News Review</div>
        <div class="review-subtitle">Select articles to include in this week's newsletter</div>
      </div>
      <div class="review-title-ar">مراجعة أخبار الأسبوع</div>
    </div>
    """, unsafe_allow_html=True)


def render_progress(page: int) -> None:
    steps = 3
    html  = '<div class="progress-bar">'
    for i in range(steps):
        cls = "done" if i < page else ("active" if i == page else "")
        html += f'<div class="progress-step {cls}"></div>'
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


def render_article_card(article: dict, selected: bool, lang: str) -> None:
    """Render article card with auto image shown."""
    img_src       = article.get("image_b64") or ""
    title         = article.get("title", "")
    summary       = article.get("summary", "")
    score         = article.get("final_score", 0)
    cats          = "+".join(article.get("matched_categories", []))
    source        = article.get("source", "")
    selected_cls  = "selected" if selected else ""
    title_cls     = "article-title-ar"   if lang == "ar" else "article-title-en"
    summary_cls   = "article-summary-ar" if lang == "ar" else "article-summary-en"
    img_tag       = f'<img src="{img_src}" alt="">' if img_src else ""

    st.markdown(f"""
    <div class="article-card {selected_cls}">
      {img_tag}
      <div class="article-card-body">
        <div class="article-score">{score} pts · {cats} · {source}</div>
        <div class="{title_cls}">{title}</div>
        <div class="{summary_cls}">{summary}</div>
      </div>
    </div>
    """, unsafe_allow_html=True)


def render_image_picker(article: dict, idx: int, lang: str) -> str:
    """
    Show the auto image and an upload option side by side.
    Returns the final chosen image_b64 string.
    """
    auto_b64    = article.get("image_b64", "")
    upload_key  = f"upload_{lang}_{idx}"
    choice_key  = f"img_choice_{lang}_{idx}"

    # Default choice is auto
    if choice_key not in st.session_state:
        st.session_state[choice_key] = "auto"

    uploaded = st.session_state.get(f"uploaded_b64_{lang}_{idx}")

    col_auto, col_upload = st.columns(2)

    with col_auto:
        st.markdown('<div class="img-label">Auto image</div>', unsafe_allow_html=True)
        if auto_b64:
            st.image(auto_b64, use_container_width=True)
        else:
            st.info("No auto image available")
        if st.button("Use this image", key=f"use_auto_{lang}_{idx}",
                     disabled=not auto_b64):
            st.session_state[choice_key] = "auto"
            st.rerun()
        if st.session_state[choice_key] == "auto":
            st.markdown('<div class="img-selected-badge">✓ SELECTED</div>',
                        unsafe_allow_html=True)

    with col_upload:
        st.markdown('<div class="img-label">Upload your image</div>',
                    unsafe_allow_html=True)
        uploaded_file = st.file_uploader(
            "Upload image", type=["jpg", "jpeg", "png", "webp"],
            key=upload_key, label_visibility="collapsed",
        )
        if uploaded_file:
            uploaded = file_to_b64(uploaded_file)
            st.session_state[f"uploaded_b64_{lang}_{idx}"] = uploaded

        if uploaded:
            st.image(uploaded, use_container_width=True)
            if st.button("Use this image", key=f"use_upload_{lang}_{idx}"):
                st.session_state[choice_key] = "upload"
                st.rerun()
            if st.session_state[choice_key] == "upload":
                st.markdown('<div class="img-selected-badge">✓ SELECTED</div>',
                            unsafe_allow_html=True)

    # Return the chosen image
    if st.session_state[choice_key] == "upload" and uploaded:
        return uploaded
    return auto_b64


# ── Pages ─────────────────────────────────────────────────────────────────────

def page_select(lang: str, articles: list, state_key: str, next_label: str) -> None:
    render_header()
    render_progress(0 if lang == "ar" else 1)

    label     = "اختر خبرين باللغة العربية" if lang == "ar" else "Select 2 English Articles"
    direction = "rtl" if lang == "ar" else "ltr"
    st.markdown(
        f'<div class="section-label" style="direction:{direction}">{label}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="instruction">Choose exactly {SELECT_COUNT} articles. '
        f'For each selected article you can replace the auto image with your own.</div>',
        unsafe_allow_html=True,
    )

    selected_indices = st.session_state.get(state_key, [])

    cols_per_row = 3
    for row_start in range(0, len(articles), cols_per_row):
        row_articles = articles[row_start: row_start + cols_per_row]
        cols = st.columns(len(row_articles))
        for col, article, idx in zip(
            cols, row_articles, range(row_start, row_start + len(row_articles))
        ):
            with col:
                is_selected = idx in selected_indices
                render_article_card(article, is_selected, lang)
                checked = st.checkbox(
                    "✓ Selected" if is_selected else "Select",
                    value=is_selected,
                    key=f"{state_key}_cb_{idx}",
                )
                if checked and idx not in selected_indices:
                    selected_indices.append(idx)
                elif not checked and idx in selected_indices:
                    selected_indices.remove(idx)

                # Show image picker only for selected articles
                if is_selected:
                    with st.expander("🖼 Choose image", expanded=False):
                        chosen_img = render_image_picker(article, idx, lang)
                        # Store chosen image back into session
                        key = f"final_img_{lang}_{idx}"
                        st.session_state[key] = chosen_img

    st.session_state[state_key] = selected_indices
    count = len(selected_indices)

    if count == 0:
        st.info(f"Select {SELECT_COUNT} articles to continue.")
    elif count < SELECT_COUNT:
        st.warning(f"Select {SELECT_COUNT - count} more article(s).")
    elif count == SELECT_COUNT:
        st.success(f"✓ {SELECT_COUNT} articles selected.")
    else:
        st.error(f"Too many selected ({count}). Please deselect {count - SELECT_COUNT}.")

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button(next_label, disabled=(count != SELECT_COUNT)):
        st.session_state.page += 1
        st.rerun()


def page_done(ar_articles: list, en_articles: list) -> None:
    render_header()
    render_progress(2)

    approved = ar_articles + en_articles
    save_approved(approved)

    st.markdown(f"""
    <div class="done-box">
      <div class="done-icon">✅</div>
      <div class="done-title">Newsletter Approved</div>
      <div class="done-sub">
        {len(ar_articles)} Arabic + {len(en_articles)} English articles saved.<br>
        The newsletter will now be generated automatically.
      </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("**Selected articles:**")
    for art in approved:
        tag   = "🇸🇦" if art.get("language") == "ar" else "🇬🇧"
        score = art.get("final_score", 0)
        title = art.get("title", "")
        st.markdown(f"- {tag} **[{score}pts]** {title}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    if "page"        not in st.session_state: st.session_state.page        = 0
    if "ar_selected" not in st.session_state: st.session_state.ar_selected = []
    if "en_selected" not in st.session_state: st.session_state.en_selected = []

    data        = load_review_data()
    ar_articles = data.get("ar", [])
    en_articles = data.get("en", [])
    page        = st.session_state.page

    if page == 0:
        page_select(
            lang="ar", articles=ar_articles,
            state_key="ar_selected",
            next_label="Next → English Articles",
        )

    elif page == 1:
        page_select(
            lang="en", articles=en_articles,
            state_key="en_selected",
            next_label="Approve & Generate Newsletter ✓",
        )

    elif page >= 2:
        # Build final article list with reviewer-chosen images
        def _with_chosen_img(articles, indices, lang):
            result = []
            for i, idx in enumerate(indices):
                art = dict(articles[idx])
                img_key = f"final_img_{lang}_{idx}"
                if img_key in st.session_state:
                    art["image_b64"] = st.session_state[img_key]
                result.append(art)
            return result

        selected_ar = _with_chosen_img(ar_articles, st.session_state.ar_selected, "ar")
        selected_en = _with_chosen_img(en_articles, st.session_state.en_selected, "en")
        page_done(selected_ar, selected_en)


if __name__ == "__main__":
    main()
