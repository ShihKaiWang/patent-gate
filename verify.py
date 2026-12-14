# -*- coding: utf-8 -*-
"""驗證腳本 — 測試所有模組是否正常"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

print("=" * 55)
print("專利任意門 v2.0 — 驗證腳本")
print("=" * 55)

# ── 1. PDF 解析器 ─────────────────────────────────────────
print("\n[1] 測試 PDF 解析器...")
from pdf_parser import parse_pdf, parse_all_pdfs

chunks = parse_pdf(r"d:\AI法律\專利法.pdf")
assert len(chunks) > 0, "專利法 PDF 解析失敗"
print(f"    ✅ 專利法.pdf 切出 {len(chunks)} 塊")
print(f"    第1塊來源：{chunks[0].source}，第{chunks[0].page}頁，前60字：")
print(f"    {chunks[0].text[:60]}")

# 測試全部 PDF
print("\n    掃描全部 PDF（只統計，不寫入資料庫）...")
all_chunks = parse_all_pdfs(r"d:\AI法律")
print(f"    ✅ 全部 PDF 共切出 {len(all_chunks)} 塊")

# ── 2. RAG 模組 ───────────────────────────────────────────
print("\n[2] 測試 RAG 模組...")
from rag_query import is_db_ready, query_rag_no_llm

db_ready = is_db_ready()
status = "已就緒" if db_ready else "未建構（需執行 build_db.py）"
print(f"    向量資料庫狀態：{status}")

if db_ready:
    print("    測試查詢：「附屬項引用格式」...")
    answer, sources = query_rag_no_llm("附屬項引用格式")
    assert len(answer) > 10, "查詢結果異常"
    print(f"    ✅ 查詢成功，回傳 {len(answer)} 字")
    print(f"    來源：{sources[:80]}")
else:
    print("    ⚠️  跳過查詢測試（資料庫未建構）")

# ── 3. Gradio App ─────────────────────────────────────────
print("\n[3] 測試 Gradio App 建構...")
from app import build_app
demo = build_app()
assert type(demo).__name__ == "Blocks", "Gradio 建構失敗"
print(f"    ✅ Gradio Blocks 建構成功")

# ── 結果 ──────────────────────────────────────────────────
print("\n" + "=" * 55)
if db_ready:
    print("✅ 所有測試通過！系統完整就緒。")
    print("   執行 python app.py 啟動應用程式")
else:
    print("✅ 程式碼測試通過！")
    print("   下一步：執行 python build_db.py 建構向量資料庫")
    print("   完成後再執行 python app.py 啟動應用程式")
print("=" * 55)
