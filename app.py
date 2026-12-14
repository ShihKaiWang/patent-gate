# -*- coding: utf-8 -*-
"""
專利任意門 — Patent Gateway  v2.0
新增：RAG 法規問答頁籤（向量資料庫 + 本地 LLM）

啟動前請先建構向量資料庫：
    python build_db.py

啟動方式：
    python app.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import gradio as gr

from templates       import get_template, get_patent_info_md
from rules_engine    import check_all, format_issues
from prior_art_db    import search_prior_art, format_prior_art_md
from reclassify      import analyze_reclassify, format_reclassify_md
from risk_assessment import assess_all, format_risk_md
from rag_query       import query_rag, query_rag_no_llm, is_db_ready

# ── 常數 ──────────────────────────────────────────────────────
PATENT_CHOICES = {
    "💡 發明專利": "invention",
    "🔧 新型專利": "new_model",
    "🎨 設計專利": "design",
}

DISCLAIMER = """\
> **免責聲明**：本工具為輔助撰寫工具，不提供法律意見，不能取代合格專利師之專業服務。
> 所有偵錯結果與風險評估僅供參考，實際申請前請至[智慧財產局](https://www.tipo.gov.tw/)確認最新規定，
> 並視需要諮詢[專利師公會](https://www.paa.org.tw/)認證之專利師。
"""

# 常見問題範例
EXAMPLE_QUESTIONS = [
    "新型專利和發明專利的差異是什麼？",
    "摘要的字數上限是多少？",
    "附屬項引用應該用什麼格式？",
    "什麼情況會喪失新穎性？",
    "一案兩請是什麼意思？",
    "設計專利的保護期限是幾年？",
    "請求項的獨立項和附屬項有什麼不同？",
    "元件標號在說明書和請求項之間不一致會怎樣？",
]

# ══════════════════════════════════════════════════════════════
#  原有功能回呼（維持不變）
# ══════════════════════════════════════════════════════════════

def on_patent_type_change(choice: str):
    ptype = PATENT_CHOICES.get(choice, "invention")
    return get_patent_info_md(ptype), get_template(ptype)

def on_load_template(choice: str, current_text: str):
    ptype = PATENT_CHOICES.get(choice, "invention")
    return get_template(ptype)

def on_realtime_check(choice: str, text: str):
    if not text or len(text.strip()) < 20:
        return "（請輸入草稿內容…）", "（請輸入草稿內容…）"
    ptype   = PATENT_CHOICES.get(choice, "invention")
    issues  = check_all(ptype, text)
    prior   = search_prior_art(text[:300], top_k=3)
    return format_issues(issues), format_prior_art_md(prior)

def on_full_analysis(choice: str, text: str):
    if not text or len(text.strip()) < 50:
        return "（請先輸入草稿內容再執行完稿分析。）", "（請先輸入草稿內容。）"
    ptype      = PATENT_CHOICES.get(choice, "invention")
    prior      = search_prior_art(text, top_k=3)
    risk_md    = format_risk_md(assess_all(ptype, text, prior))
    reclassify = format_reclassify_md(analyze_reclassify(ptype, text))
    prior_md   = format_prior_art_md(prior)
    return risk_md, prior_md + "\n\n" + reclassify

def on_copy_suggestion(choice: str):
    ptype = PATENT_CHOICES.get(choice, "invention")
    suggestions = {
        "invention": [
            "本發明提供一種（XXXX），包含：一第一模組(10)，用以（XXXX）；一第二模組(20)，耦接該第一模組(10)，用以（XXXX）。",
            "透過上述技術手段，本發明可達成（XXXX）之功效，相較先前技術具有（XXXX）之優點。",
            "請參閱第1圖，本發明之（XXXX）包含：",
        ],
        "new_model": [
            "本新型提供一種（XXXX），包含：一本體(10)，具有（XXXX）之形狀；一固定件(20)，設置於該本體(10)之（XXXX）側。",
            "本新型之（XXXX）結構簡單、組裝方便，可有效解決先前技術中（XXXX）之問題。",
        ],
        "design": [
            "本設計係供（XXXX）使用之（XXXX），其外觀如圖式所示。",
            "本設計之特徵在於（XXXX）之視覺外觀，包含（XXXX）之形狀輪廓與（XXXX）之裝飾線條。",
        ],
    }
    lines = suggestions.get(ptype, [])
    return "\n\n".join([f"**範例 {i+1}：**\n> {s}" for i, s in enumerate(lines)])


# ══════════════════════════════════════════════════════════════
#  RAG 法規問答回呼
# ══════════════════════════════════════════════════════════════

def on_rag_ask(question: str, use_llm: bool, history: list):
    """RAG 問答主函式"""
    if not question or not question.strip():
        return history, "", "（請輸入問題）"

    history = history or []

    # 檢查資料庫狀態
    if not is_db_ready():
        answer = (
            "⚠️ **向量資料庫尚未建構**\n\n"
            "請先在終端機執行：\n```\npython build_db.py\n```\n"
            "約需 5~15 分鐘，建構完成後即可使用法規問答功能。"
        )
        history.append([question, answer])
        return history, "", "資料庫未建構"

    # 執行查詢
    if use_llm:
        answer, sources = query_rag(question)
    else:
        answer, sources = query_rag_no_llm(question)

    history.append([question, answer])
    return history, "", sources


def on_example_click(example: str):
    """點擊範例問題 → 填入輸入框"""
    return example


def get_db_status() -> str:
    """回傳資料庫狀態說明"""
    if is_db_ready():
        return "✅ 向量資料庫已就緒，可使用法規問答"
    return "⚠️ 向量資料庫未建構，請執行 `python build_db.py`"


# ══════════════════════════════════════════════════════════════
#  Gradio UI
# ══════════════════════════════════════════════════════════════

def build_app():
    with gr.Blocks(title="專利任意門 Patent Gateway v2") as demo:

        # ── 標題 ─────────────────────────────────────────────
        gr.HTML("""
        <div style='font-size:2em;font-weight:bold;text-align:center;color:#2563eb;margin-bottom:0.2em'>
            🚪 專利任意門 Patent Gateway
        </div>
        <div style='text-align:center;color:#6b7280;margin-bottom:1em'>
            人主 AI 輔・地端保密・三類專利一站導航
        </div>
        """)
        gr.Markdown(DISCLAIMER)

        # ══════════════════════════════════════════════════════
        #  頁籤
        # ══════════════════════════════════════════════════════
        with gr.Tabs():

            # ────────────────────────────────────────────────
            #  頁籤一：撰寫助手（原有功能）
            # ────────────────────────────────────────────────
            with gr.TabItem("📝 撰寫助手"):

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
                gr.Markdown("### 步驟二：撰寫草稿（即時偵錯）")

                with gr.Row():
                    with gr.Column(scale=3):
                        draft_text = gr.Textbox(
                            value="",
                            label="📝 草稿編輯區",
                            placeholder="請在此輸入或貼上您的專利說明書草稿…\n\n（點擊「載入官方模板」取得標準格式框架）",
                            lines=25,
                            max_lines=60,
                        )
                        word_count = gr.Markdown("字數：0")
                    with gr.Column(scale=2):
                        gr.Markdown("#### 🔴 即時偵錯結果")
                        issues_output = gr.Markdown("（請輸入草稿內容…）")
                        gr.Markdown("#### 🔵 相似前案推送")
                        prior_art_realtime = gr.Markdown("（請輸入草稿內容…）")

                with gr.Accordion("💬 合規句型範例（點擊展開）", open=False):
                    suggestions_md = gr.Markdown(value=on_copy_suggestion("💡 發明專利"))

                gr.Markdown("---")
                gr.Markdown("### 步驟三：完稿全文分析")
                analyze_btn = gr.Button("🔍 執行完稿分析（三要件 + 改請診斷）", variant="primary")

                with gr.Row():
                    with gr.Column():
                        gr.Markdown("#### ⚖️ 三要件風險燈號")
                        risk_output = gr.Markdown("（尚未執行分析）")
                    with gr.Column():
                        gr.Markdown("#### 🔄 改請建議 ＋ 前案詳細")
                        reclassify_output = gr.Markdown("（尚未執行分析）")

                gr.Markdown("---")
                with gr.Accordion("📋 步驟四：高風險情境 — 專業轉介資訊", open=False):
                    gr.Markdown("""
### 何時應諮詢專利師？
- 🔴 **三要件任一紅燈**
- 🔄 **出現改請建議**
- 📋 **涉及複雜跨國布局**
- ⚖️ **新型行使權利前**（需取得技術報告，專利法第115條）
- 📝 **收到審查意見通知**

### 資源連結
- [中華民國專利師公會](https://www.paa.org.tw/)
- [智慧財產局](https://www.tipo.gov.tw/)
- [TIPO 專利e申請](https://efile.tipo.gov.tw/)
""")

            # ────────────────────────────────────────────────
            #  頁籤二：法規問答（RAG）
            # ────────────────────────────────────────────────
            with gr.TabItem("🔎 法規問答（RAG）"):

                gr.Markdown("""
### 📚 法規問答
直接用自然語言詢問專利法、施行細則與審查基準，系統從資料庫找出相關法條後回答。
""")

                # 資料庫狀態
                db_status = gr.Markdown(value=get_db_status())

                with gr.Row():
                    with gr.Column(scale=3):

                        # 對話框
                        chatbot = gr.Chatbot(
                            label="法規問答對話",
                            height=450,
                        )

                        with gr.Row():
                            question_input = gr.Textbox(
                                label="輸入問題",
                                placeholder="例如：附屬項引用應該用阿拉伯數字還是中文數字？",
                                lines=2,
                                scale=4,
                            )
                            ask_btn = gr.Button("送出", variant="primary", scale=1)

                        with gr.Row():
                            use_llm_toggle = gr.Checkbox(
                                label="🤖 使用本地 LLM 回答（需先安裝 Ollama + qwen2.5:7b）",
                                value=False,
                                info="關閉時直接顯示原文法條片段，開啟時由 AI 整合後回答",
                            )
                            clear_btn = gr.Button("🗑️ 清除對話", size="sm")

                    with gr.Column(scale=1):
                        gr.Markdown("#### 💡 常見問題範例")
                        for eq in EXAMPLE_QUESTIONS:
                            ex_btn = gr.Button(eq, size="sm", variant="secondary")
                            ex_btn.click(
                                fn=on_example_click,
                                inputs=[gr.State(eq)],
                                outputs=[question_input],
                            )

                # 引用來源
                with gr.Accordion("📄 引用來源", open=False):
                    sources_output = gr.Markdown("（尚未查詢）")

                gr.Markdown("""
---
> **使用說明**
> - **不開 LLM**：直接顯示資料庫中最相關的原文法條片段（速度快，100% 無幻覺）
> - **開啟 LLM**：由本地 AI 整合法條後給出完整解釋（需先執行 `ollama pull qwen2.5:7b`）
> - 所有查詢完全在本機執行，不上傳任何資料
""")

            # ────────────────────────────────────────────────
            #  頁籤三：使用說明
            # ────────────────────────────────────────────────
            with gr.TabItem("ℹ️ 使用說明"):
                gr.Markdown("""
## 🚪 專利任意門 使用說明

### 功能總覽

| 功能 | 位置 | 說明 |
|------|------|------|
| 三類專利選型導引 | 撰寫助手 | 發明／新型／設計差異比較與模板載入 |
| 即時規則引擎偵錯 | 撰寫助手 | 標號衝突、段落缺漏、請求項語法即時攔截 |
| 相似前案推送 | 撰寫助手 | 輸入草稿自動搜尋相似示範前案 |
| 三要件風險燈號 | 撰寫助手 | 完稿後產業利用性/新穎性/進步性評估 |
| 改請建議 | 撰寫助手 | 偵測類型選錯並建議改請或一案兩請 |
| **法規問答** | **法規問答（RAG）** | **直接用自然語言查詢法條與審查基準** |

### 法規問答啟用步驟

1. 在終端機執行：
   ```
   python build_db.py
   ```
   （首次約需 10~15 分鐘，之後無需重複執行）

2. 若要啟用 AI 整合回答，安裝 Ollama：
   - 下載：https://ollama.com/download
   - 下載模型：`ollama pull qwen2.5:7b`（約 4.7GB）

3. 重新啟動 app.py 後切換至「法規問答」頁籤

### 資料來源
- 中華民國《專利法》
- 《專利法施行細則》
- 智慧局審查基準（第一～五篇）
- 專利申請書格式說明

### 隱私保護
本工具完全在本機執行，草稿與問答內容**不會**上傳至任何外部伺服器。
""")

        # ══════════════════════════════════════════════════════
        #  事件綁定
        # ══════════════════════════════════════════════════════

        # 撰寫助手
        patent_choice.change(fn=on_patent_type_change, inputs=[patent_choice], outputs=[patent_info_md, draft_text])
        load_btn.click(fn=on_load_template, inputs=[patent_choice, draft_text], outputs=[draft_text])
        draft_text.change(fn=on_realtime_check, inputs=[patent_choice, draft_text], outputs=[issues_output, prior_art_realtime])
        draft_text.change(fn=lambda t: f"字數：{len(t.replace(chr(10),'').replace(' ',''))}", inputs=[draft_text], outputs=[word_count])
        patent_choice.change(fn=on_copy_suggestion, inputs=[patent_choice], outputs=[suggestions_md])
        analyze_btn.click(fn=on_full_analysis, inputs=[patent_choice, draft_text], outputs=[risk_output, reclassify_output])

        # 法規問答
        ask_btn.click(
            fn=on_rag_ask,
            inputs=[question_input, use_llm_toggle, chatbot],
            outputs=[chatbot, question_input, sources_output],
        )
        question_input.submit(
            fn=on_rag_ask,
            inputs=[question_input, use_llm_toggle, chatbot],
            outputs=[chatbot, question_input, sources_output],
        )
        clear_btn.click(fn=lambda: ([], "（尚未查詢）"), outputs=[chatbot, sources_output])

        gr.Markdown(
            "<center style='color:#9ca3af;font-size:0.85em'>專利任意門 v2.0 ｜ 2026 NextWave AI法創黑客松 ｜ 多拉AI夢團隊</center>"
        )

    return demo


# ══════════════════════════════════════════════════════════════
#  進入點
# ══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = build_app()
    app.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
    )
