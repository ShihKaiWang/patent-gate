---
title: 專利任意門 Patent Gateway
emoji: 🚪
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: "4.44.0"
app_file: app.py
pinned: true
license: mit
---

# 🚪 專利任意門 Patent Gateway

> **2026 NextWave：AI法創黑客松** ｜ 多拉AI夢團隊

「專利任意門」是協助個人發明人、新創與中小企業跨入專利申請的 AI 導航系統。
以「人工決策並以AI輔助、地端保密」為核心，讓使用者邊寫邊偵錯、邊寫邊參考範例。

---

## ✨ 功能特色

| 功能 | 說明 |
|------|------|
| 🗂️ **三類專利選型導引** | 發明／新型／設計三種類型差異說明，一鍵載入官方模板 |
| 🔴 **即時規則引擎偵錯** | 段落缺漏、標號跨區一致性、請求項語法、口語用詞即時攔截 |
| 🔵 **前案相似度導航** | TF-IDF 語意相似搜尋，推送 Top-3 相似示範前案 |
| ⚖️ **三要件風險評估** | 產業利用性、新穎性、進步性（設計為創作性）燈號評估 |
| 🔄 **改請建議引擎** | 自動偵測新型含方法、發明著重外觀等改請或一案兩請情形 |
| 📋 **專業轉介指引** | 高風險情境強制觸發專利師轉介資訊 |
| 🔒 **地端離線** | 純規則引擎 + 本地 TF-IDF，不依賴外部 API，草稿不外洩 |

---

## 🚀 快速開始

### 環境需求

- Python 3.9 以上
- 不需 GPU，CPU 即可運行

### 安裝與啟動

```bash
# 1. 複製儲存庫
git clone https://github.com/<your-username>/patent-gate.git
cd patent-gate

# 2. 建立虛擬環境（建議）
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

# 3. 安裝依賴
pip install -r requirements.txt

# 4. 啟動應用
python app.py
```

開啟瀏覽器至 `http://localhost:7860` 即可使用。

---

## 📁 專案結構

```
patent-gate/
├── app.py                  # Gradio 主程式（進入點）
├── requirements.txt
├── README.md
└── src/
    ├── __init__.py
    ├── rules_engine.py     # 規則引擎：格式、標號、語法偵錯
    ├── templates.py        # 三類專利官方模板
    ├── prior_art_db.py     # 前案示範資料庫（TF-IDF 語意搜尋）
    ├── reclassify.py       # 改請建議引擎
    └── risk_assessment.py  # 三要件風險評估
```

---

## ⚙️ 未來擴充（路線圖）

- [ ] **接入真實 TIPO 公報**：替換 TF-IDF 為 BERT-Siamese 雙塔語意檢索
- [ ] **GPT-2 合規續寫**：微調 `ckiplab/gpt2-base-chinese` 推薦合規句型
- [ ] **多語系前案**：整合 USPTO、CNIPA 語料支援海外布局
- [ ] **對話式問答**：整合 LLM 提供互動式法規問答
- [ ] **答辯輔助**：針對審查意見通知自動生成答辯草稿框架

---

## ⚠️ 免責聲明

本工具為輔助撰寫工具，**不提供法律意見**，不能取代合格專利師之專業服務。
所有偵錯結果與風險評估僅供參考，實際申請前請至
[智慧財產局](https://www.tipo.gov.tw/)確認最新規定，並視需要諮詢
[專利師公會](https://www.paa.org.tw/)認證之專利師。

---

## 📄 授權

MIT License — 歡迎自由使用與二次開發，請保留原始聲明。

---

## 📚 參考資料

- 中華民國專利法及專利法施行細則
- 經濟部智慧財產局專利審查基準（2024版）
- Chai, Y. et al. (2026). *Towards automated quality assurance of patent specifications*. World Patent Information.
- Yadav, N. et al. (2025). *AI-assisted patent drafting tools*. World Patent Information.
