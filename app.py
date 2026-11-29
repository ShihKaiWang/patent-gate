# -*- coding: utf-8 -*-
"""
專利任意門 — Patent Gateway
可立即運行的完整功能版 Gradio App

啟動方式：
    pip install -r requirements.txt
    python app.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import gradio as gr

from templates      import get_template, get_patent_info_md, PATENT_INFO
from rules_engine   import check_all, format_issues
from prior_art_db   import search_prior_art, format_prior_art_md
from reclassify     import analyze_reclassify, format_reclassify_md
from risk_assessment import assess_all, format_risk_md

# ── 常數 ──────────────────────────────────────────────────────
PATENT_CHOICES = {
    "💡 發明專利": "invention",
    "🔧 新型專利": "new_model",
    "🎨 設計專利": "design",
}

DISCLAIMER = """
> **免責聲明**：本工具為輔助撰寫工具，不提供法律意見，不能取代合格專利師之專業服務。
> 所有偵錯結果與風險評估僅供參考，實際申請前請至[智慧財產局](https://www.tipo.gov.tw/)確認最新規定，
> 並視需要諮詢[專利師公會](https://www.paa.org.tw/)認證之專利師。
"""

# ══════════════════════════════════════════════════════════════
#  核心回呼函式
# ══════════════════════════════════════════════════════════════

def on_patent_type_change(choice: str):
    """選擇專利類型 → 更新說明 + 載入模板"""
    ptype = PATENT_CHOICES.get(choice, "invention")
    info_md = get_patent_info_md(ptype)
    template = get_template(ptype)
    return info_md, template


def on_load_template(choice: str, current_text: str):
    """載入模板按鈕 → 覆蓋編輯區（詢問確認交給 Gradio 前端）"""
    ptype = PATENT_CHOICES.get(choice, "invention")
    return get_template(ptype)


def on_realtime_check(choice: str, text: str):
    """即時偵錯（規則引擎）"""
    if not text or len(text.strip()) < 20:
        return "（請輸入草稿內容…）", "（請輸入草稿內容…）"
    ptype = PATENT_CHOICES.get(choice, "invention")

    # 規則偵錯
    issues = check_all(ptype, text)
    issues_md = format_issues(issues)

    # 前案導航（逐行觸發，只用前300字避免卡頓）
    snippet = text[:300]
    prior = search_prior_art(snippet, top_k=3)
    prior_md = format_prior_art_md(prior)

    return issues_md, prior_md


def on_full_analysis(choice: str, text: str):
    """完稿全文分析：三要件風險 + 改請建議"""
    if not text or len(text.strip()) < 50:
        return "（請先輸入草稿內容再執行完稿分析。）", "（請先輸入草稿內容。）"
    ptype = PATENT_CHOICES.get(choice, "invention")

    # 前案
    prior = search_prior_art(text, top_k=3)

    # 三要件
    risk_results = assess_all(ptype, text, prior)
    risk_md = format_risk_md(risk_results)

    # 改請建議
    reclassify = analyze_reclassify(ptype, text)
    reclassify_md = format_reclassify_md(reclassify)

    # 前案詳細
    prior_md = format_prior_art_md(prior)

    full_prior_md = prior_md + "\n\n" + reclassify_md

    return risk_md, full_prior_md


def on_copy_suggestion(choice: str):
    """取得該類型的合規句型範例"""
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
#  Gradio UI 建構
# ══════════════════════════════════════════════════════════════

CSS = """
.patent-title { font-size: 2em; font-weight: bold; text-align: center; color: #2563eb; margin-bottom: 0.2em; }
.patent-sub   { text-align: center; color: #6b7280; margin-bottom: 1em; }
.section-label { font-weight: bold; color: #374151; }
.red-light    { color: #dc2626; }
.yellow-light { color: #d97706; }
.green-light  { color: #16a34a; }
footer { display: none !important; }
"""

def build_app():
    with gr.Blocks(title="專利任意門 Patent Gateway") as demo:

        # ── 標題列 ───────────────────────────────────────────
        gr.HTML("""
        <div class='patent-title'>🚪 專利任意門 Patent Gateway</div>
        <div class='patent-sub'>人主 AI 輔・地端保密・三類專利一站導航</div>
        """)

        gr.Markdown(DISCLAIMER)

        # ── 步驟一：選擇專利類型 ─────────────────────────────
        with gr.Row():
            with gr.Column(scale=1):
                gr.Markdown("### 步驟一：選擇專利類型")
                patent_choice = gr.Radio(
                    choices=list(PATENT_CHOICES.keys()),
                    value="💡 發明專利",
                    label="專利類型",
                    info="游標懸停各選項可看差異說明",
                )
                load_btn = gr.Button("📄 載入官方模板", variant="primary", size="sm")

            with gr.Column(scale=2):
                patent_info_md = gr.Markdown(
                    value=get_patent_info_md("invention"),
                    label="類型說明",
                )

        gr.Markdown("---")

        # ── 步驟二：撰寫草稿 ─────────────────────────────────
        gr.Markdown("### 步驟二：撰寫草稿（即時偵錯）")
        gr.Markdown(
            "輸入草稿後，系統自動偵測格式錯誤與標號問題，並推送相似前案。"
            "點擊「載入官方模板」可取得法定格式框架。"
        )

        with gr.Row():
            with gr.Column(scale=3):
                draft_text = gr.Textbox(
                    value="",
                    label="📝 草稿編輯區",
                    placeholder="請在此輸入或貼上您的專利說明書草稿…\n\n（點擊左上方「載入官方模板」取得標準格式框架）",
                    lines=25,
                    max_lines=60,
                )
                word_count = gr.Markdown("字數：0")

            with gr.Column(scale=2):
                gr.Markdown("#### 🔴 即時偵錯結果")
                issues_output = gr.Markdown(
                    value="（請輸入草稿內容…）",
                    label="偵錯結果",
                )
                gr.Markdown("#### 🔵 相似前案推送")
                prior_art_realtime = gr.Markdown(
                    value="（請輸入草稿內容…）",
                    label="前案",
                )

        # 合規句型建議
        with gr.Accordion("💬 合規句型範例（點擊展開）", open=False):
            suggestions_md = gr.Markdown(value=on_copy_suggestion("💡 發明專利"))

        gr.Markdown("---")

        # ── 步驟三：完稿全文分析 ─────────────────────────────
        gr.Markdown("### 步驟三：完稿全文分析")
        gr.Markdown(
            "草稿完成後點擊下方按鈕，執行三要件風險評估、改請建議與完整前案比對。"
        )

        analyze_btn = gr.Button("🔍 執行完稿分析（三要件 + 改請診斷）", variant="primary")

        with gr.Row():
            with gr.Column():
                gr.Markdown("#### ⚖️ 三要件風險燈號")
                risk_output = gr.Markdown(value="（尚未執行分析）")

            with gr.Column():
                gr.Markdown("#### 🔄 改請建議 ＋ 前案詳細")
                reclassify_output = gr.Markdown(value="（尚未執行分析）")

        gr.Markdown("---")

        # ── 步驟四：專業轉介 ─────────────────────────────────
        with gr.Accordion("📋 步驟四：高風險情境 — 專業轉介資訊", open=False):
            gr.Markdown("""
### 何時應諮詢專利師？

下列情況建議攜稿諮詢合格專利師：

- 🔴 **三要件任一紅燈**：進步性、新穎性或產業利用性有疑慮
- 🔄 **改請建議出現**：涉及一案兩請、改請類型決策
- 📋 **涉及複雜技術布局**：多件申請、跨國申請、競爭對手迴避設計
- ⚖️ **行使權利前（新型）**：依法需先取得技術報告（專利法第115條）
- 📝 **收到審查意見通知**：申復答辯涉及實質判斷，專業代理成效更佳

### 尋找合格專利師

- [中華民國專利師公會會員查詢](https://www.paa.org.tw/)
- [智慧財產局專利申請資訊](https://www.tipo.gov.tw/tw/mp-1.html)
- [TIPO 專利e申請服務](https://efile.tipo.gov.tw/)

> 本系統評估**僅供參考**，不構成法律意見。最終申請決策與文件責任由申請人自行承擔。
""")

        gr.Markdown("---")
        gr.Markdown(
            "<center>專利任意門 v1.0 ｜ 2026 NextWave AI法創黑客松 ｜ 多拉AI夢團隊</center>"
            "<center>本工具採地端離線推論，草稿內容不會上傳至任何外部伺服器。</center>"
        )

        # ══════════════════════════════════════════════════════
        #  事件綁定
        # ══════════════════════════════════════════════════════

        # 選擇專利類型 → 更新說明
        patent_choice.change(
            fn=on_patent_type_change,
            inputs=[patent_choice],
            outputs=[patent_info_md, draft_text],
        )

        # 載入模板按鈕
        load_btn.click(
            fn=on_load_template,
            inputs=[patent_choice, draft_text],
            outputs=[draft_text],
        )

        # 即時偵錯（每次輸入觸發）
        draft_text.change(
            fn=on_realtime_check,
            inputs=[patent_choice, draft_text],
            outputs=[issues_output, prior_art_realtime],
        )

        # 字數統計
        draft_text.change(
            fn=lambda t: f"字數：{len(t.replace(chr(10),'').replace(' ',''))}",
            inputs=[draft_text],
            outputs=[word_count],
        )

        # 合規句型隨類型更新
        patent_choice.change(
            fn=on_copy_suggestion,
            inputs=[patent_choice],
            outputs=[suggestions_md],
        )

        # 完稿分析按鈕
        analyze_btn.click(
            fn=on_full_analysis,
            inputs=[patent_choice, draft_text],
            outputs=[risk_output, reclassify_output],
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
        share=True,   # 產生 gradio.live 公開連結，任何人都能連
        show_error=True,
    )
