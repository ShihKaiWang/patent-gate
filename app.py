# -*- coding: utf-8 -*-
"""
專利任意門 — Patent Gateway  v2.1
架構書對齊版：法規回饋整合在撰寫介面，依區塊即時顯示對應審查基準

啟動前請先建構向量資料庫（只需一次）：
    python build_db.py

啟動方式：
    python app.py
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import gradio as gr

from templates       import get_template, get_patent_info_md
from rules_engine    import check_all, format_issues
from prior_art_db    import search_prior_art, format_prior_art_md
from reclassify      import analyze_reclassify, format_reclassify_md
from risk_assessment import assess_all, format_risk_md
from rag_query       import query_by_block, query_rag_no_llm, is_db_ready, detect_current_block

# ── 常數 ──────────────────────────────────────────────────────
PATENT_CHOICES = {
    "💡 發明專利": "invention",
    "🔧 新型專利": "new_model",
    "🎨 設計專利": "design",
}

DISCLAIMER = """\
> **免責聲明**：本工具為輔助撰寫工具，不提供法律意見，不能取代合格專利師之專業服務。
> 實際申請前請至[智慧財產局](https://www.tipo.gov.tw/)確認最新規定，
> 並視需要諮詢[專利師公會](https://www.paa.org.tw/)認證之專利師。
"""

# ── Debounce：停止輸入 1.5 秒後才觸發 RAG ────────────────────
import threading
_rag_timer: threading.Timer = None
_rag_lock  = threading.Lock()

def _debounced_rag(choice: str, text: str, callback):
    """延遲 1.5 秒後執行 RAG，期間若再次觸發則重設計時器"""
    global _rag_timer
    with _rag_lock:
        if _rag_timer is not None:
            _rag_timer.cancel()
        _rag_timer = threading.Timer(1.5, callback, args=[choice, text])
        _rag_timer.start()

# ══════════════════════════════════════════════════════════════
#  回呼函式
# ══════════════════════════════════════════════════════════════

def on_patent_type_change(choice: str):
    ptype = PATENT_CHOICES.get(choice, "invention")
    return get_patent_info_md(ptype), get_template(ptype)

def on_load_template(choice: str, _current: str):
    ptype = PATENT_CHOICES.get(choice, "invention")
    return get_template(ptype)

def on_draft_change_fast(choice: str, text: str):
    """
    即時觸發（每次輸入）：只跑規則引擎 + 前案 + 字數
    不跑 RAG，速度極快
    """
    if not text or len(text.strip()) < 10:
        return "（請輸入草稿內容…）", "（請輸入草稿內容…）", "字數：0"

    ptype     = PATENT_CHOICES.get(choice, "invention")
    issues_md = format_issues(check_all(ptype, text))
    prior_md  = format_prior_art_md(search_prior_art(text[:300], top_k=3))
    wc        = f"字數：{len(text.replace(chr(10),'').replace(' ',''))}"
    return issues_md, prior_md, wc


def on_draft_change_rag(choice: str, text: str):
    """
    Debounce 觸發（停止輸入 1.5 秒後）：只跑 RAG 區塊感知法條
    """
    if not text or len(text.strip()) < 10:
        return "（請輸入草稿內容…）"

    if is_db_ready():
        block = detect_current_block(text)
        law_md, _ = query_by_block(text)
        header = f"**📌 目前區塊：{block}**\n\n" if block else "**📌 通用審查基準**\n\n"
        return header + law_md
    else:
        return (
            "⚠️ **向量資料庫未建構**\n\n"
            "執行 `python build_db.py` 後此處將顯示對應法條。"
        )

def on_draft_change(choice: str, text: str):
    """
    舊版相容介面（同時回傳全部，供完稿分析等使用）
    """
    if not text or len(text.strip()) < 10:
        return "（請輸入草稿內容…）", "（請輸入草稿內容…）", "（請輸入草稿內容…）", "字數：0"
    issues_md = format_issues(check_all(PATENT_CHOICES.get(choice, "invention"), text))
    prior_md  = format_prior_art_md(search_prior_art(text[:300], top_k=3))
    law_md    = on_draft_change_rag(choice, text)
    wc        = f"字數：{len(text.replace(chr(10),'').replace(' ',''))}"
    return issues_md, prior_md, law_md, wc


def on_law_question(text: str, question: str):
    """使用者在法規欄位輸入自訂問題時觸發"""
    if not question.strip():
        return "（請輸入問題，或等待系統依區塊自動顯示）"
    if not is_db_ready():
        return "⚠️ 向量資料庫未建構，請先執行 `python build_db.py`"
    answer, _ = query_by_block(text, extra_question=question)
    return answer


def on_full_analysis(choice: str, text: str):
    if not text or len(text.strip()) < 50:
        return "（請先輸入草稿內容再執行完稿分析。）", "（請先輸入草稿內容。）"
    ptype   = PATENT_CHOICES.get(choice, "invention")
    prior   = search_prior_art(text, top_k=3)
    risk_md = format_risk_md(assess_all(ptype, text, prior))
    reclass = format_reclassify_md(analyze_reclassify(ptype, text))
    prior_md = format_prior_art_md(prior)
    return risk_md, prior_md + "\n\n" + reclass

def on_copy_suggestion(choice: str):
    ptype = PATENT_CHOICES.get(choice, "invention")
    suggestions = {
        "invention": [
            "本發明提供一種（XXXX），包含：一第一模組(10)，用以（XXXX）；一第二模組(20)，耦接該第一模組(10)，用以（XXXX）。",
            "透過上述技術手段，本發明可達成（XXXX）之功效，相較先前技術具有（XXXX）之優點。",
        ],
        "new_model": [
            "本新型提供一種（XXXX），包含：一本體(10)，具有（XXXX）之形狀；一固定件(20)，設置於該本體(10)之（XXXX）側。",
        ],
        "design": [
            "本設計係供（XXXX）使用之（XXXX），其外觀如圖式所示。",
        ],
    }
    lines = suggestions.get(ptype, [])
    return "\n\n".join([f"**範例 {i+1}：**\n> {s}" for i, s in enumerate(lines)])


# ══════════════════════════════════════════════════════════════
#  Gradio UI
# ══════════════════════════════════════════════════════════════

def build_app():
    with gr.Blocks(title="專利任意門 Patent Gateway v2.1") as demo:

        # ── 標題 ─────────────────────────────────────────────
        gr.HTML("""
        <div style='font-size:2em;font-weight:bold;text-align:center;
                    color:#2563eb;margin-bottom:0.2em'>
            🚪 專利任意門 Patent Gateway
        </div>
        <div style='text-align:center;color:#6b7280;margin-bottom:0.5em'>
            人主 AI 輔・地端保密・三類專利一站導航
        </div>
        """)
        gr.Markdown(DISCLAIMER)

        # ── 步驟一：選擇類型 ─────────────────────────────────
        with gr.Row():
            with gr.Column(scale=1):
                gr.Markdown("### 步驟一：選擇專利類型")
                patent_choice = gr.Radio(
                    choices=list(PATENT_CHOICES.keys()),
                    value="💡 發明專利",
                    label="專利類型",
                )
                load_btn = gr.Button("📄 載入官方模板", variant="primary", size="sm")
            with gr.Column(scale=2):
                patent_info_md = gr.Markdown(value=get_patent_info_md("invention"))

        gr.Markdown("---")

        # ── 步驟二：撰寫草稿（三欄佈局）────────────────────
        gr.Markdown("### 步驟二：撰寫草稿")
        gr.Markdown(
            "輸入草稿後，右側即時顯示：**格式偵錯**、**審查基準法條**（依當前區塊）、**相似前案**。"
        )

        with gr.Row():
            # 左：草稿編輯區
            with gr.Column(scale=5):
                draft_text = gr.Textbox(
                    value="",
                    label="📝 草稿編輯區",
                    placeholder=(
                        "請在此輸入或貼上您的專利說明書草稿…\n\n"
                        "點擊「載入官方模板」取得標準格式框架。\n"
                        "系統會依您目前編輯的區塊（如【技術領域】【請求項】）\n"
                        "自動顯示對應的審查基準規定。"
                    ),
                    lines=28,
                    max_lines=80,
                )
                word_count = gr.Markdown("字數：0")
                with gr.Accordion("💬 合規句型範例", open=False):
                    suggestions_md = gr.Markdown(value=on_copy_suggestion("💡 發明專利"))

            # 右：三合一輔助面板
            with gr.Column(scale=4):

                # A. 偵錯
                with gr.Accordion("🔴 即時偵錯", open=True):
                    issues_output = gr.Markdown("（請輸入草稿內容…）")

                # B. 審查基準法條（區塊感知 RAG）
                with gr.Accordion("📚 對應審查基準法條", open=True):
                    law_output = gr.Markdown(
                        "（輸入草稿後，系統依當前編輯區塊自動顯示對應法條）\n\n"
                        "⚠️ 需先執行 `python build_db.py` 建構資料庫"
                        if not is_db_ready() else
                        "（請輸入草稿內容…）"
                    )
                    # 自訂問題輸入
                    with gr.Row():
                        law_question = gr.Textbox(
                            label="💬 詢問特定法規問題（選填）",
                            placeholder="例：摘要可以寫幾個字？",
                            lines=1,
                            scale=4,
                        )
                        law_ask_btn = gr.Button("查詢", size="sm", scale=1)

                # C. 前案
                with gr.Accordion("🔵 相似前案", open=False):
                    prior_art_output = gr.Markdown("（請輸入草稿內容…）")

        gr.Markdown("---")

        # ── 步驟三：完稿分析 ─────────────────────────────────
        gr.Markdown("### 步驟三：完稿全文分析")
        analyze_btn = gr.Button(
            "🔍 執行完稿分析（三要件風險 + 改請診斷）",
            variant="primary",
        )
        with gr.Row():
            with gr.Column():
                gr.Markdown("#### ⚖️ 三要件風險燈號")
                risk_output = gr.Markdown("（尚未執行分析）")
            with gr.Column():
                gr.Markdown("#### 🔄 改請建議 ＋ 前案詳細")
                reclassify_output = gr.Markdown("（尚未執行分析）")

        gr.Markdown("---")

        # ── 步驟四：專業轉介 ─────────────────────────────────
        with gr.Accordion("📋 步驟四：高風險情境 — 專業轉介", open=False):
            gr.Markdown("""
**下列情況建議攜稿諮詢合格專利師：**
- 🔴 三要件任一紅燈
- 🔄 出現改請建議（一案兩請、改請類型）
- 📋 涉及跨國申請或複雜技術布局
- ⚖️ 新型行使權利前（需取得技術報告，第115條）
- 📝 收到審查意見通知

**資源連結：**
[中華民國專利師公會](https://www.paa.org.tw/) ｜
[智慧財產局](https://www.tipo.gov.tw/) ｜
[TIPO 專利e申請](https://efile.tipo.gov.tw/)
""")

        gr.Markdown(
            "<center style='color:#9ca3af;font-size:0.85em'>"
            "專利任意門 v2.1 ｜ 2026 NextWave AI法創黑客松 ｜ 多拉AI夢團隊<br>"
            "本工具完全在本機執行，草稿不會上傳至任何外部伺服器。"
            "</center>"
        )

        # ══════════════════════════════════════════════════════
        #  事件綁定
        # ══════════════════════════════════════════════════════

        patent_choice.change(
            fn=on_patent_type_change,
            inputs=[patent_choice],
            outputs=[patent_info_md, draft_text],
        )
        load_btn.click(
            fn=on_load_template,
            inputs=[patent_choice, draft_text],
            outputs=[draft_text],
        )

        # 草稿變動 → 即時：規則引擎 + 前案 + 字數（無延遲）
        draft_text.change(
            fn=on_draft_change_fast,
            inputs=[patent_choice, draft_text],
            outputs=[issues_output, prior_art_output, word_count],
        )

        # 草稿變動 → 延遲 1.5 秒：RAG 區塊感知法條
        draft_text.change(
            fn=on_draft_change_rag,
            inputs=[patent_choice, draft_text],
            outputs=[law_output],
            show_progress="hidden",
        )

        # 合規句型隨類型更新
        patent_choice.change(
            fn=on_copy_suggestion,
            inputs=[patent_choice],
            outputs=[suggestions_md],
        )

        # 自訂法規問題
        law_ask_btn.click(
            fn=on_law_question,
            inputs=[draft_text, law_question],
            outputs=[law_output],
        )
        law_question.submit(
            fn=on_law_question,
            inputs=[draft_text, law_question],
            outputs=[law_output],
        )

        # 完稿分析
        analyze_btn.click(
            fn=on_full_analysis,
            inputs=[patent_choice, draft_text],
            outputs=[risk_output, reclassify_output],
        )

    return demo


# ══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = build_app()
    app.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
    )
