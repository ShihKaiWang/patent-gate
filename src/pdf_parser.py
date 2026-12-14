# -*- coding: utf-8 -*-
"""
PDF 解析器：將專利法、施行細則、審查基準切片為可索引的文字塊
策略：
  - 依標題層級切片（條文號、章節標題）
  - 每塊保留 source（檔名）、page（頁碼）、section（章節）元資料
  - 控制每塊在 300~800 字之間，太長再切、太短與下一塊合併
"""

import re
import os
from dataclasses import dataclass, field
from typing import List
import pymupdf  # pymupdf 2.x 用 pymupdf 而非 fitz


# ── 資料結構 ──────────────────────────────────────────────────

@dataclass
class Chunk:
    text: str
    source: str      # 檔名（不含路徑）
    page: int        # 起始頁碼（1-based）
    section: str     # 最近一個章節標題
    chunk_id: str    # source__page__idx


# ── 設定 ──────────────────────────────────────────────────────

CHUNK_MIN  = 150   # 最小字數，低於此與下一塊合併
CHUNK_MAX  = 600   # 最大字數，超過此強制切割

# 章節標題正則：匹配「第X條」「第X章」「壹、」「一、」「（一）」等
SECTION_RE = re.compile(
    r'^(?:'
    r'第\s*[一二三四五六七八九十百零\d]+\s*(?:條|章|節|篇|款|目)'
    r'|[壹貳參肆伍陸柒捌玖拾]、'
    r'|[一二三四五六七八九十]+、'
    r'|（[一二三四五六七八九十]+）'
    r'|【[^】]+】'
    r'|\d+\.'
    r')',
    re.MULTILINE
)


# ── 主要函式 ──────────────────────────────────────────────────

def parse_pdf(pdf_path: str) -> List[Chunk]:
    """解析單一 PDF，回傳 Chunk 清單"""
    doc      = pymupdf.open(pdf_path)
    source   = os.path.basename(pdf_path)
    chunks   = []
    buffer   = ""
    buf_page = 1
    buf_sec  = ""
    cur_sec  = ""
    idx      = 0

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")

        for line in text.split('\n'):
            line = line.strip()
            if not line:
                continue

            # 偵測章節標題
            if SECTION_RE.match(line) and len(line) < 60:
                cur_sec = line

            buffer += line + "\n"

            # 超過最大字數 → 強制輸出
            if len(buffer) >= CHUNK_MAX:
                if buffer.strip():
                    chunks.append(_make_chunk(buffer, source, buf_page, buf_sec, idx))
                    idx += 1
                buffer   = ""
                buf_page = page_num + 1
                buf_sec  = cur_sec

        # 換頁時，若 buffer 超過最小字數就輸出
        if len(buffer) >= CHUNK_MIN:
            chunks.append(_make_chunk(buffer, source, buf_page, buf_sec, idx))
            idx += 1
            buffer   = ""
            buf_page = page_num + 1
            buf_sec  = cur_sec

    # 最後剩餘
    if buffer.strip() and len(buffer) >= 30:
        chunks.append(_make_chunk(buffer, source, buf_page, buf_sec, idx))

    doc.close()
    return chunks


def parse_all_pdfs(data_dir: str) -> List[Chunk]:
    """
    解析 data_dir 下所有指定 PDF，回傳合併 Chunk 清單
    只處理與專利相關的核心文件
    """
    TARGET_FILES = [
        "專利法.pdf",
        "專利法施行細則.pdf",
        "01第一篇+程序審查及專利權管理基準_合輯彙編(2022年12月1日施行版).pdf",
        "02第二篇+發明專利實體審查基準_合輯彙編(2024年7月1日施行版) (1).pdf",
        "03第三篇+設計專利實體審查基準_合輯彙編(2021年7月14日施行版).pdf",
        "04第四篇+新型專利形式審查基準_合輯彙編(2021年7月14日施行版).pdf",
        "05第五篇+舉發審查基準_合輯彙編(2024年7月1日施行版).pdf",
        "專利申請細節.pdf",
    ]

    all_chunks = []
    for fname in TARGET_FILES:
        fpath = os.path.join(data_dir, fname)
        if not os.path.exists(fpath):
            print(f"  [跳過] 找不到：{fname}")
            continue
        print(f"  [解析] {fname} ...", end=" ", flush=True)
        try:
            chunks = parse_pdf(fpath)
            all_chunks.extend(chunks)
            print(f"{len(chunks)} 塊")
        except Exception as e:
            print(f"錯誤：{e}")

    print(f"\n總計：{len(all_chunks)} 塊")
    return all_chunks


def _make_chunk(text: str, source: str, page: int, section: str, idx: int) -> Chunk:
    clean = re.sub(r'\n{3,}', '\n\n', text).strip()
    return Chunk(
        text=clean,
        source=source,
        page=page,
        section=section,
        chunk_id=f"{source}__{page}__{idx}",
    )
