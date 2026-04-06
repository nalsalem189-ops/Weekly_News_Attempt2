"""
review_app.py
Human review dashboard for the SIMAH weekly news pipeline.

Flow:
    Loading — shows pipeline progress while main.py is running
    Page 1  — Select 2 Arabic articles, edit text, pick image
    Page 2  — Select 2 English articles, edit text, pick image
    Done    — Saves approved_articles.json, pipeline continues

Run with:
    streamlit run review_app.py

Reads  : review_data.json       (written by main.py)
Writes : approved_articles.json (read by main.py after approval)
"""

import base64
import json
import os
import time

import streamlit as st

# ── Config ────────────────────────────────────────────────────────────────────
REVIEW_DATA_FILE = "review_data.json"
APPROVED_FILE    = "approved_articles.json"
STATUS_FILE      = "pipeline_status.json"
SELECT_COUNT     = 2

st.set_page_config(page_title="SIMAH News Review", page_icon="📋", layout="wide")

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Tajawal:wght@400;600;700;800&family=Roboto:wght@400;500;700;900&display=swap');

/* ── Base ── */
.stApp { background-color: #f0f4f8 !important; }
#MainMenu, footer, header { visibility: hidden; }
section[data-testid="stSidebar"] { display: none; }

/* ── Header ── */
.page-header {
  background: #014169;
  border-radius: 12px;
  padding: 20px 28px;
  margin-bottom: 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.page-header-left { direction: ltr; }
.page-header-right { direction: rtl; text-align: right; }
.phase-label {
  font-family: 'Roboto', sans-serif;
  font-size: 11px; font-weight: 700;
  color: #5fc6d2; letter-spacing: 2px;
  text-transform: uppercase; margin-bottom: 4px;
}
.phase-title {
  font-family: 'Roboto', sans-serif;
  font-size: 22px; font-weight: 900; color: #ffffff;
}
.phase-title-ar {
  font-family: 'Tajawal', sans-serif;
  font-size: 20px; font-weight: 800; color: #5fc6d2;
}
.phase-sub {
  font-family: 'Roboto', sans-serif;
  font-size: 12px; color: rgba(255,255,255,0.6); margin-top: 2px;
}

/* ── Progress bar ── */
.prog-wrap { display: flex; gap: 6px; margin-bottom: 20px; align-items: center; }
.prog-step {
  flex: 1; height: 5px; border-radius: 3px;
  background: #d0dde8;
}
.prog-step.done   { background: #5fc6d2; }
.prog-step.active { background: #014169; }
.prog-label {
  font-family: 'Roboto', sans-serif;
  font-size: 11px; color: #6b8294; margin-bottom: 6px;
  letter-spacing: 0.5px;
}

/* ── Section title ── */
.section-title {
  font-family: 'Roboto', sans-serif;
  font-size: 15px; font-weight: 700;
  color: #014169; margin-bottom: 16px;
  padding-bottom: 10px;
  border-bottom: 2px solid #5fc6d2;
}
.section-title-ar {
  font-family: 'Tajawal', sans-serif;
  font-size: 17px; font-weight: 700;
  color: #014169; margin-bottom: 16px;
  padding-bottom: 10px;
  border-bottom: 2px solid #5fc6d2;
  direction: rtl; text-align: right;
}

/* ── Instruction banner ── */
.instruction {
  background: #e8f4f8; border-left: 4px solid #5fc6d2;
  border-radius: 6px; padding: 12px 16px;
  font-family: 'Roboto', sans-serif;
  font-size: 13px; color: #2d5a73;
  margin-bottom: 20px;
}

/* ── Article card ── */
.art-card {
  background: #ffffff;
  border-radius: 10px;
  border: 2px solid #d0dde8;
  overflow: hidden;
  height: 100%;
  display: flex;
  flex-direction: column;
}
.art-card.selected {
  border-color: #014169;
  box-shadow: 0 0 0 3px rgba(1,65,105,0.12);
}
.art-card img {
  width: 100%; height: 140px;
  object-fit: cover; display: block;
  flex-shrink: 0;
}
.art-card-body {
  padding: 12px 14px;
  flex: 1;
  display: flex;
  flex-direction: column;
}
.art-rank {
  display: inline-block;
  background: #014169; color: #ffffff;
  font-family: 'Roboto', sans-serif;
  font-size: 10px; font-weight: 700;
  padding: 2px 8px; border-radius: 4px;
  margin-bottom: 8px; letter-spacing: 0.5px;
}
.art-score {
  font-family: 'Roboto', sans-serif;
  font-size: 10px; color: #6b8294;
  margin-bottom: 8px;
}
.art-title-ar {
  font-family: 'Tajawal', sans-serif;
  font-size: 13px; font-weight: 700;
  color: #014169; line-height: 1.55;
  margin-bottom: 8px;
  direction: rtl; text-align: right;
  flex-shrink: 0;
}
.art-title-en {
  font-family: 'Roboto', sans-serif;
  font-size: 12px; font-weight: 700;
  color: #014169; line-height: 1.45;
  margin-bottom: 8px;
  flex-shrink: 0;
}
.art-summary-ar {
  font-family: 'Tajawal', sans-serif;
  font-size: 11px; color: #3d5a6e;
  line-height: 1.65;
  direction: rtl; text-align: right;
  flex: 1;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
}
.art-summary-en {
  font-family: 'Roboto', sans-serif;
  font-size: 11px; color: #3d5a6e;
  line-height: 1.6;
  flex: 1;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
}

/* ── Selected badge ── */
.selected-badge {
  display: inline-block;
  background: #5fc6d2; color: #ffffff;
  font-size: 10px; font-weight: 700;
  padding: 2px 8px; border-radius: 4px;
  margin-top: 4px;
}

/* ── Buttons ── */
.stButton > button {
  background: #014169 !important;
  color: #ffffff !important;
  border: none !important;
  border-radius: 8px !important;
  font-family: 'Roboto', sans-serif !important;
  font-weight: 700 !important;
  font-size: 14px !important;
  padding: 10px 24px !important;
}
.stButton > button:hover {
  background: #5fc6d2 !important;
  color: #ffffff !important;
}
.stButton > button:disabled {
  background: #b0c4d0 !important;
  color: #ffffff !important;
  opacity: 0.6 !important;
}

/* ── Checkbox ── */
.stCheckbox label {
  color: #014169 !important;
  font-family: 'Roboto', sans-serif !important;
  font-weight: 600 !important;
  font-size: 13px !important;
}
.stCheckbox > div { background: transparent !important; }

/* ── Text inputs ── */
.stTextArea textarea, .stTextInput input {
  background: #f7fafc !important;
  border: 1.5px solid #c0d4e0 !important;
  border-radius: 6px !important;
  color: #1a3a4e !important;
  font-size: 13px !important;
}
.stTextArea label, .stTextInput label {
  color: #014169 !important;
  font-weight: 600 !important;
  font-size: 12px !important;
}

/* ── File uploader ── */
.stFileUploader label {
  color: #014169 !important;
  font-weight: 600 !important;
  font-size: 12px !important;
}
.stFileUploader > div {
  background: #f0f8fc !important;
  border: 2px dashed #5fc6d2 !important;
  border-radius: 8px !important;
  color: #014169 !important;
}

/* ── Status messages ── */
.stSuccess, .stInfo, .stWarning, .stError {
  border-radius: 8px !important;
}

/* ── Expander ── */
.streamlit-expanderHeader {
  background: #e8f4f8 !important;
  color: #014169 !important;
  font-weight: 700 !important;
  border-radius: 8px !important;
}

/* ── Loading page ── */
.loading-box {
  text-align: center;
  padding: 60px 24px;
}
.loading-title {
  font-family: 'Tajawal', sans-serif;
  font-size: 26px; font-weight: 900;
  color: #014169; margin-bottom: 8px;
  direction: rtl;
}
.loading-sub {
  font-family: 'Tajawal', sans-serif;
  font-size: 14px; color: #5a7a8a;
  margin-bottom: 32px;
  direction: rtl;
}
.loading-step {
  background: #ffffff;
  border-radius: 8px;
  border: 1px solid #d0dde8;
  padding: 12px 20px;
  margin: 6px auto;
  max-width: 420px;
  font-family: 'Tajawal', sans-serif;
  font-size: 14px; color: #014169;
  text-align: right;
  direction: rtl;
}
.loading-step.active { border-color: #5fc6d2; background: #e8f4f8; font-weight: 700; }
.loading-step.done   { color: #5fc6d2; }

/* ── Done page ── */
.done-box { text-align: center; padding: 48px 24px; }
.done-icon { font-size: 64px; margin-bottom: 16px; }
.done-title {
  font-family: 'Roboto', sans-serif;
  font-size: 26px; font-weight: 900;
  color: #014169; margin-bottom: 8px;
}
.done-sub { font-size: 14px; color: #5a7a8a; }

/* ── Image picker label ── */
.img-label {
  font-family: 'Roboto', sans-serif;
  font-size: 11px; font-weight: 700;
  color: #014169; letter-spacing: 1px;
  text-transform: uppercase; margin-bottom: 6px;
}
.img-selected-badge {
  display: inline-block;
  background: #014169; color: #ffffff;
  font-size: 10px; font-weight: 700;
  padding: 2px 8px; border-radius: 4px;
}
.art-link {
  display: inline-block;
  font-family: 'Tajawal', sans-serif;
  font-size: 11px; font-weight: 600;
  color: #5fc6d2;
  text-decoration: none;
  margin-top: 8px;
  padding: 4px 0;
  border-bottom: 1px solid rgba(95,198,210,0.4);
  direction: rtl;
}
.art-link:hover { color: #014169; border-bottom-color: #014169; }
</style>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────

def file_to_b64(uploaded_file) -> str:
    raw  = uploaded_file.read()
    mime = uploaded_file.type or "image/jpeg"
    b64  = base64.b64encode(raw).decode()
    return f"data:{mime};base64,{b64}"


def load_review_data() -> dict | None:
    if not os.path.exists(REVIEW_DATA_FILE):
        return None
    with open(REVIEW_DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_approved(articles: list) -> None:
    with open(APPROVED_FILE, "w", encoding="utf-8") as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)


def render_header(subtitle: str, subtitle_ar: str) -> None:
    st.markdown(f"""
    <div class="page-header">
      <div class="page-header-left">
        <div class="phase-label">SIMAH · Weekly Newsletter</div>
        <div class="phase-title">Editorial Review</div>
        <div class="phase-sub">{subtitle}</div>
      </div>
      <div class="page-header-right">
        <div class="phase-title-ar">{subtitle_ar}</div>
      </div>
    </div>
    """, unsafe_allow_html=True)


def render_progress(page: int) -> None:
    labels = ["Arabic Articles", "English Articles", "Complete"]
    html = '<div class="prog-label">'
    html += f"Step {min(page+1, 3)} of 3 — {labels[min(page,2)]}"
    html += '</div><div class="prog-wrap">'
    for i in range(3):
        cls = "done" if i < page else ("active" if i == page else "")
        html += f'<div class="prog-step {cls}"></div>'
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


def render_article_card(article: dict, selected: bool, rank: int, lang: str) -> None:
    img_src     = article.get("image_b64") or ""
    title       = article.get("title", "")
    summary     = article.get("summary", "")
    score       = article.get("final_score", 0)
    cats        = " · ".join(article.get("matched_categories", []))
    source      = article.get("source", "")
    sel_cls     = "selected" if selected else ""
    title_cls   = "art-title-ar"   if lang == "ar" else "art-title-en"
    summary_cls = "art-summary-ar" if lang == "ar" else "art-summary-en"
    img_tag     = f'<img src="{img_src}" alt="">' if img_src else ""
    sel_badge   = '<div class="selected-badge">Selected</div>' if selected else ""
    link     = article.get("link", "")
    raw_link = article.get("raw_link", "")
    bad      = ("googleusercontent.com", "analytics.js", "google-analytics.com")
    # Use resolved link if real, else fall back to raw google article link
    use_link = link if (link and not any(b in link for b in bad)) else raw_link
    link_tag = f'<a href="{use_link}" target="_blank" class="art-link">اقرأ المقال كاملاً &rarr;</a>' if use_link else ""

    st.markdown(f"""
    <div class="art-card {sel_cls}">
      {img_tag}
      <div class="art-card-body">
        <div class="art-rank">#{rank} · {score} pts</div>
        <div class="art-score">{cats} · {source}</div>
        <div class="{title_cls}">{title}</div>
        <div class="{summary_cls}">{summary}</div>
        {link_tag}
        {sel_badge}
      </div>
    </div>
    """, unsafe_allow_html=True)


def render_edit_panel(article: dict, idx: int, lang: str) -> dict:
    """Editable title + summary + image picker. Returns updated article dict."""
    updated = dict(article)

    st.markdown("**تعديل العنوان والملخص**")

    if lang == "ar":
        new_title = st.text_input(
            "Title (Arabic)", value=article.get("title", ""),
            key=f"edit_title_{lang}_{idx}",
        )
        new_summary = st.text_area(
            "Summary (Arabic)", value=article.get("summary", ""),
            height=100, key=f"edit_summary_{lang}_{idx}",
        )
    else:
        new_title = st.text_input(
            "Title", value=article.get("title", ""),
            key=f"edit_title_{lang}_{idx}",
        )
        new_summary = st.text_area(
            "Summary", value=article.get("summary", ""),
            height=100, key=f"edit_summary_{lang}_{idx}",
        )

    updated["title"]   = new_title
    updated["summary"] = new_summary

    # ── Image picker ──
    st.markdown("**اختيار الصورة**")
    auto_b64   = article.get("image_b64", "")
    choice_key = f"img_choice_{lang}_{idx}"
    upload_key = f"upload_{lang}_{idx}"

    if choice_key not in st.session_state:
        st.session_state[choice_key] = "auto"

    col_auto, col_upload = st.columns(2)

    with col_auto:
        st.markdown('<div class="img-label">Auto image</div>', unsafe_allow_html=True)
        if auto_b64:
            st.image(auto_b64, use_container_width=True)
            if st.button("Use auto image", key=f"use_auto_{lang}_{idx}"):
                st.session_state[choice_key] = "auto"
                st.rerun()
            if st.session_state[choice_key] == "auto":
                st.markdown('<div class="img-selected-badge">Active</div>',
                            unsafe_allow_html=True)
        else:
            st.info("No auto image")

    with col_upload:
        st.markdown('<div class="img-label">Upload image</div>', unsafe_allow_html=True)
        uploaded_file = st.file_uploader(
            "Upload image", type=["jpg", "jpeg", "png", "webp"],
            key=upload_key, label_visibility="collapsed",
        )
        if uploaded_file:
            b64 = file_to_b64(uploaded_file)
            st.session_state[f"uploaded_b64_{lang}_{idx}"] = b64

        stored = st.session_state.get(f"uploaded_b64_{lang}_{idx}")
        if stored:
            st.image(stored, use_container_width=True)
            if st.button("Use uploaded image", key=f"use_upload_{lang}_{idx}"):
                st.session_state[choice_key] = "upload"
                st.rerun()
            if st.session_state[choice_key] == "upload":
                st.markdown('<div class="img-selected-badge">Active</div>',
                            unsafe_allow_html=True)

    # Apply chosen image
    if st.session_state[choice_key] == "upload":
        stored = st.session_state.get(f"uploaded_b64_{lang}_{idx}")
        if stored:
            updated["image_b64"] = stored

    return updated


# ── Pages ─────────────────────────────────────────────────────────────────────

def _get_status() -> str:
    """Read current pipeline step from status file."""
    if not os.path.exists(STATUS_FILE):
        return "Starting up..."
    try:
        with open(STATUS_FILE, encoding="utf-8") as f:
            return json.load(f).get("step", "Running...")
    except Exception:
        return "Running..."


def page_loading() -> None:
    """Shown while review_data.json doesn't exist yet."""
    render_header("جارٍ تحضير الأخبار — يُرجى الانتظار", "جارٍ تحضير الأخبار...")

    status = _get_status()

    steps = [
        ("Scraping news sites...",                       "جارٍ جلب الأخبار من المصادر..."),
        ("Scoring and ranking articles...",              "جارٍ تقييم المقالات وترتيبها..."),
        ("Fetching content and generating summaries...", "جارٍ توليد الملخصات..."),
        ("Resolving images...",                          "جارٍ جلب الصور..."),
    ]

    steps_html = ""
    found_active = False
    for step_key, step_label_ar in steps:
        if status == step_key and not found_active:
            steps_html += f'<div class="loading-step active">{step_label_ar}</div>'
            found_active = True
        elif not found_active:
            steps_html += f'<div class="loading-step done">{step_label_ar}</div>'
        else:
            steps_html += f'<div class="loading-step">{step_label_ar}</div>'

    st.markdown(f"""
    <div class="loading-box">
      <div class="loading-title">جارٍ تحضير أخبار هذا الأسبوع</div>
      <div class="loading-sub">يقوم النظام بجمع الأخبار ومعالجتها تلقائياً.<br>
      ستُحدَّث هذه الصفحة تلقائياً — لا يلزمك اتخاذ أي إجراء الآن.</div>
      <div class="loading-step done">تم تشغيل النظام</div>
      {steps_html}
      <div class="loading-step">مراجعة المقالات</div>
      <div class="loading-step">توليد النشرة الإخبارية</div>
    </div>
    """, unsafe_allow_html=True)

    time.sleep(3)
    st.rerun()


def page_select(lang: str, articles: list, state_key: str, next_label: str) -> None:
    if lang == "ar":
        render_header("Step 1 of 2 — Select Arabic Articles", "اختر الأخبار العربية")
        render_progress(0)
        st.markdown('<div class="section-title-ar">اختر خبرين باللغة العربية</div>',
                    unsafe_allow_html=True)
    else:
        render_header("Step 2 of 2 — Select English Articles", "اختر الأخبار الإنجليزية")
        render_progress(1)
        st.markdown('<div class="section-title">Select 2 English Articles</div>',
                    unsafe_allow_html=True)

    st.markdown(
        '<div class="instruction">Select exactly 2 articles. '
        'After selecting, expand the panel below each card to edit the text or swap the image.</div>',
        unsafe_allow_html=True,
    )

    # Auto-select top 2 on first visit, human can change
    if state_key not in st.session_state:
        st.session_state[state_key] = [0, 1]
    selected_indices = list(st.session_state.get(state_key, []))

    cols_per_row = 3
    for row_start in range(0, len(articles), cols_per_row):
        row_articles = articles[row_start: row_start + cols_per_row]
        cols = st.columns(len(row_articles))

        for col, article, idx in zip(
            cols, row_articles,
            range(row_start, row_start + len(row_articles))
        ):
            with col:
                is_selected = idx in selected_indices
                render_article_card(article, is_selected, rank=idx + 1, lang=lang)

                checked = st.checkbox(
                    "Selected" if is_selected else "Select this article",
                    value=is_selected,
                    key=f"{state_key}_cb_{idx}",
                )
                if checked and idx not in selected_indices:
                    selected_indices.append(idx)
                elif not checked and idx in selected_indices:
                    selected_indices.remove(idx)

        # Edit panels — one per selected article in this row, shown below the row
        for article, idx in zip(
            row_articles,
            range(row_start, row_start + len(row_articles))
        ):
            if idx in selected_indices:
                with st.expander(
                    f"تعديل المقال #{idx + 1}: {article.get('title','')[:60]}...",
                    expanded=False,
                ):
                    updated = render_edit_panel(article, idx, lang)
                    st.session_state[f"edited_{lang}_{idx}"] = updated

    st.session_state[state_key] = selected_indices
    count = len(selected_indices)

    st.markdown("---")
    if count == 0:
        st.info(f"Select {SELECT_COUNT} articles above to continue.")
    elif count < SELECT_COUNT:
        st.warning(f"Select {SELECT_COUNT - count} more article(s).")
    elif count == SELECT_COUNT:
        st.success(f"{count} articles selected. Ready to continue.")
    else:
        st.error(f"Too many selected ({count}). Please deselect {count - SELECT_COUNT}.")

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button(next_label, disabled=(count != SELECT_COUNT)):
        st.session_state.page += 1
        st.rerun()


def page_done(ar_articles: list, en_articles: list) -> None:
    render_header("Newsletter approved — generating now", "تمت الموافقة")
    render_progress(2)

    approved = ar_articles + en_articles
    save_approved(approved)

    st.markdown(f"""
    <div class="done-box">
      <div class="done-icon"></div>
      <div class="done-title">Newsletter Approved</div>
      <div class="done-sub">
        {len(ar_articles)} Arabic + {len(en_articles)} English articles saved.<br>
        The newsletter is being generated — your browser will open it shortly.
      </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("**Selected articles:**")
    for art in approved:
        tag   = "[AR]" if art.get("language") == "ar" else "[EN]"
        score = art.get("final_score", 0)
        title = art.get("title", "")
        st.markdown(f"- {tag} **[{score} pts]** {title}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    if "page" not in st.session_state: st.session_state.page = 0

    # Loading screen until review_data.json is ready
    data = load_review_data()
    if data is None:
        page_loading()
        return

    ar_articles = data.get("ar", [])
    en_articles = data.get("en", [])
    page        = st.session_state.page

    def _get_article(articles, indices, lang):
        result = []
        for idx in indices:
            art = dict(articles[idx])
            # Apply any edits made by reviewer
            edited = st.session_state.get(f"edited_{lang}_{idx}")
            if edited:
                art.update(edited)
            # Apply chosen image
            img_key = f"final_img_{lang}_{idx}"
            if img_key in st.session_state:
                art["image_b64"] = st.session_state[img_key]
            result.append(art)
        return result

    if page == 0:
        page_select(
            lang="ar", articles=ar_articles,
            state_key="ar_selected",
            next_label="Next → English Articles ›",
        )

    elif page == 1:
        page_select(
            lang="en", articles=en_articles,
            state_key="en_selected",
            next_label="Approve & Generate Newsletter ✓",
        )

    elif page >= 2:
        selected_ar = _get_article(ar_articles, st.session_state.ar_selected, "ar")
        selected_en = _get_article(en_articles, st.session_state.en_selected, "en")
        page_done(selected_ar, selected_en)


if __name__ == "__main__":
    main()