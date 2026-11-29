# -*- coding: utf-8 -*-
"""
規則引擎 — 負責即時偵測專利說明書中的格式、標號與語意缺失
涵蓋：段落結構、元件標號跨區一致性、請求項語法、設計專屬規則
"""

import re
from dataclasses import dataclass, field
from typing import List, Tuple, Dict

# ── 資料結構 ────────────────────────────────────────────────
@dataclass
class Issue:
    level: str          # "error" | "warning" | "info"
    code: str           # 機器可讀代碼
    message: str        # 白話說明
    law_ref: str        # 法規出處
    suggestion: str     # 修正範例或建議
    line_no: int = -1   # 觸發行號（-1 = 全文）


# ── 常數設定 ─────────────────────────────────────────────────

# 發明／新型法定段落（依施行細則第17條順序）
INVENTION_SECTIONS = [
    "【發明名稱】", "【技術領域】", "【先前技術】",
    "【發明內容】", "【圖式簡單說明】", "【實施方式】", "【符號說明】",
]
NEWMODEL_SECTIONS = [
    "【新型名稱】", "【技術領域】", "【先前技術】",
    "【新型內容】", "【圖式簡單說明】", "【實施方式】", "【符號說明】",
]
DESIGN_SECTIONS = [
    "【設計名稱】", "【物品用途】", "【設計說明】",
]

# 口語化贅字黑名單
COLLOQUIAL_WORDS = [
    "因為我們", "我們的", "本公司", "敝公司", "您好", "你好",
    "老鼠",  # 常見錯字（應為「滑鼠」）
    "非常好", "最好的", "全球第一", "革命性", "劃時代",  # 商業宣傳語
    "宣傳", "廣告", "促銷",
]

# 不明確用語
VAGUE_TERMS = ["大約", "約", "若干", "適當", "必要時", "視情況", "相關", "某些"]

# 附屬項引用格式：中文數字或「第X項」→ 應用阿拉伯數字
CHINESE_CLAIM_REF = re.compile(r"如請求項[一二三四五六七八九十百]+")
WRONG_CLAIM_REF   = re.compile(r"如請求項\s*[零一二三四五六七八九十]+")

# 摘要字數上限
ABSTRACT_MAX = 250

# ── 工具函式 ──────────────────────────────────────────────────

def _strip_prefix(term: str) -> str:
    """剝除「一」「該」「所述」「其」前綴，取得元件核心名稱"""
    return re.sub(r'^(一個?|該|所述|其)\s*', '', term.strip())

def _extract_components(text: str) -> Dict[str, List[int]]:
    """
    從文字中擷取所有 元件名稱(標號) 形式的配對。
    回傳 {核心名稱: [標號, ...]}
    """
    pattern = re.compile(r'([^\s，。；（(]{2,12})\s*[（(](\d+)[）)]')
    result: Dict[str, List[int]] = {}
    for m in pattern.finditer(text):
        name = _strip_prefix(m.group(1))
        num  = int(m.group(2))
        result.setdefault(name, [])
        if num not in result[name]:
            result[name].append(num)
    return result

def _extract_numbers(text: str) -> Dict[int, List[str]]:
    """回傳 {標號: [元件名稱, ...]}，用來偵測同號多元件"""
    pattern = re.compile(r'([^\s，。；（(]{2,12})\s*[（(](\d+)[）)]')
    result: Dict[int, List[str]] = {}
    for m in pattern.finditer(text):
        name = _strip_prefix(m.group(1))
        num  = int(m.group(2))
        result.setdefault(num, [])
        if name not in result[num]:
            result[num].append(name)
    return result


# ══════════════════════════════════════════════════════════════
#  主偵錯函式
# ══════════════════════════════════════════════════════════════

def check_all(patent_type: str, text: str) -> List[Issue]:
    """
    對全文執行所有規則，回傳 Issue 清單。
    patent_type: "invention" | "new_model" | "design"
    """
    issues: List[Issue] = []
    issues += check_sections(patent_type, text)
    issues += check_component_numbers(text)
    issues += check_abstract(text)
    issues += check_claims(patent_type, text)
    issues += check_colloquial(text)
    if patent_type == "design":
        issues += check_design_specific(text)
    return issues


# ── 1. 段落結構檢查 ───────────────────────────────────────────

def check_sections(patent_type: str, text: str) -> List[Issue]:
    issues = []
    if patent_type == "invention":
        required = INVENTION_SECTIONS
    elif patent_type == "new_model":
        required = NEWMODEL_SECTIONS
    else:
        required = DESIGN_SECTIONS

    for sec in required:
        if sec not in text:
            issues.append(Issue(
                level="error",
                code="MISSING_SECTION",
                message=f"缺少必要段落 {sec}",
                law_ref="專利法施行細則第17條",
                suggestion=f"請在說明書中加入 {sec} 段落，並填入對應內容。",
            ))

    # 段落順序檢查（只對有出現的段落做相對順序驗證）
    positions = [(sec, text.find(sec)) for sec in required if text.find(sec) != -1]
    for i in range(len(positions) - 1):
        if positions[i][1] > positions[i+1][1]:
            issues.append(Issue(
                level="error",
                code="WRONG_SECTION_ORDER",
                message=f"段落順序錯誤：{positions[i][0]} 出現在 {positions[i+1][0]} 之後",
                law_ref="專利法施行細則第17條",
                suggestion=f"請依法定順序排列：{'→'.join(required)}",
            ))

    # 【發明內容】需包含「問題」「手段」「功效」三小節
    if patent_type == "invention" and "【發明內容】" in text:
        for keyword in ["所欲解決", "解決問題", "技術手段", "功效"]:
            block_start = text.find("【發明內容】")
            block_end   = text.find("【", block_start + 1)
            block_end   = block_end if block_end != -1 else len(text)
            block       = text[block_start:block_end]
            if not any(kw in block for kw in ["所欲解決", "問題點", "目的"]):
                issues.append(Issue(
                    level="warning",
                    code="INVENTION_CONTENT_INCOMPLETE",
                    message="【發明內容】建議包含：所欲解決問題、解決手段、功效三部分",
                    law_ref="專利審查基準第2章第2.3節",
                    suggestion="可分三段撰寫：(1)本發明所欲解決之問題… (2)解決問題之技術手段… (3)對照先前技術之功效…",
                ))
            break

    # 請求項編號連續性
    claim_nums = re.findall(r'【請求項(\d+)】', text)
    if claim_nums:
        nums = [int(n) for n in claim_nums]
        for i, n in enumerate(nums):
            if n != i + 1:
                issues.append(Issue(
                    level="error",
                    code="CLAIM_NUM_NOT_SEQUENTIAL",
                    message=f"請求項編號不連續：預期第 {i+1} 項，實際為第 {n} 項",
                    law_ref="專利法施行細則第18條",
                    suggestion="請求項須從【請求項1】開始連續編號，不可跳號或重複。",
                ))

    return issues


# ── 2. 元件標號跨區一致性 ─────────────────────────────────────

def check_component_numbers(text: str) -> List[Issue]:
    issues = []

    name_to_nums = _extract_components(text)
    num_to_names = _extract_numbers(text)

    # 一個元件多個標號
    for name, nums in name_to_nums.items():
        if len(nums) > 1:
            issues.append(Issue(
                level="error",
                code="ONE_COMPONENT_MULTI_NUM",
                message=f"元件「{name}」對應多個標號：{nums}",
                law_ref="專利審查基準第2章§2.2（元件標號一致性）",
                suggestion=f"請統一「{name}」只使用一個標號，並在全文（說明書、請求項、摘要）保持一致。",
            ))

    # 一個標號多個元件
    for num, names in num_to_names.items():
        if len(names) > 1:
            issues.append(Issue(
                level="error",
                code="ONE_NUM_MULTI_COMPONENT",
                message=f"標號 ({num}) 同時用於多個元件：{names}",
                law_ref="專利審查基準第2章§2.2（元件標號一致性）",
                suggestion=f"標號 ({num}) 僅能指稱一個元件。請為其中一個元件重新編號。",
            ))

    return issues


# ── 3. 摘要檢查 ───────────────────────────────────────────────

def check_abstract(text: str) -> List[Issue]:
    issues = []
    m = re.search(r'【摘要】(.*?)(?=【|\Z)', text, re.DOTALL)
    if not m:
        return issues

    abstract = m.group(1).strip()

    # 字數
    char_count = len(abstract.replace('\n', '').replace(' ', ''))
    if char_count > ABSTRACT_MAX:
        issues.append(Issue(
            level="error",
            code="ABSTRACT_TOO_LONG",
            message=f"摘要超過 {ABSTRACT_MAX} 字（目前約 {char_count} 字）",
            law_ref="專利法施行細則第17條第5項",
            suggestion="請將摘要精簡至250字以內，僅保留技術重點，刪除背景說明與功效宣傳。",
        ))

    # 商業宣傳語
    for word in ["最好", "最佳", "第一", "革命", "獨家", "無可匹敵", "卓越"]:
        if word in abstract:
            issues.append(Issue(
                level="error",
                code="ABSTRACT_PROMOTIONAL",
                message=f"摘要含商業宣傳用語「{word}」",
                law_ref="專利審查基準第2章§2.5（摘要）",
                suggestion="摘要應客觀描述技術內容，不得包含商業宣傳語，請刪除或改為中性技術描述。",
            ))

    return issues


# ── 4. 請求項語法 ─────────────────────────────────────────────

def check_claims(patent_type: str, text: str) -> List[Issue]:
    issues = []

    # 附屬項以中文數字引用
    for m in CHINESE_CLAIM_REF.finditer(text):
        issues.append(Issue(
            level="error",
            code="CLAIM_REF_CHINESE_NUM",
            message=f"請求項引用應使用阿拉伯數字，發現：「{m.group()}」",
            law_ref="專利法施行細則第18條第5項",
            suggestion=f"將「{m.group()}」改為「如請求項1」等阿拉伯數字形式。",
            line_no=text[:m.start()].count('\n') + 1,
        ))

    # 多項附屬項直接依附另一多項附屬項（禁止）
    multi_dep = re.compile(r'如請求項(\d+)(?:或|、)(\d+).*?(?:如請求項(\d+)(?:或|、)(\d+))')
    for m in multi_dep.finditer(text):
        issues.append(Issue(
            level="error",
            code="MULTI_DEP_CLAIM_CHAIN",
            message="多項附屬項不得直接或間接依附另一多項附屬項",
            law_ref="專利法施行細則第18條第7項",
            suggestion="請改用單一引用方式，或將共用技術特徵提升至獨立項。",
        ))

    # 不明確用語
    for term in VAGUE_TERMS:
        if term in text:
            # 只在請求項區塊警示
            claims_block_m = re.search(r'(【請求項\d+】.*?)(?=【[^請]|\Z)', text, re.DOTALL)
            if claims_block_m and term in claims_block_m.group(1):
                issues.append(Issue(
                    level="warning",
                    code="VAGUE_TERM_IN_CLAIM",
                    message=f"請求項中含不明確用語「{term}」",
                    law_ref="專利法第26條第2項（請求項明確性）",
                    suggestion=f"請以具體數值、結構或步驟取代「{term}」，例如將「約10mm」改為「8mm至12mm」。",
                ))

    return issues


# ── 5. 口語化贅字 ─────────────────────────────────────────────

def check_colloquial(text: str) -> List[Issue]:
    issues = []
    lines = text.split('\n')
    for i, line in enumerate(lines, 1):
        for word in COLLOQUIAL_WORDS:
            if word in line:
                suggestion = ""
                if word == "老鼠":
                    suggestion = "疑似錯字，若指輸入裝置請改為「滑鼠」。"
                elif word in ["因為我們", "我們的", "本公司", "敝公司"]:
                    suggestion = f"請改用客觀第三人稱，例如將「{word}」改為「本發明」或「本新型」。"
                else:
                    suggestion = f"「{word}」屬商業宣傳語，不符專利說明書客觀中立原則，請刪除。"

                issues.append(Issue(
                    level="warning",
                    code="COLLOQUIAL_WORD",
                    message=f"第 {i} 行含口語或不當用語：「{word}」",
                    law_ref="專利審查基準第2章§2.1（說明書撰寫原則）",
                    suggestion=suggestion,
                    line_no=i,
                ))
    return issues


# ── 6. 設計專利專屬規則 ───────────────────────────────────────

def check_design_specific(text: str) -> List[Issue]:
    issues = []

    # 必須指定物品名稱
    if "【物品用途】" in text:
        block_m = re.search(r'【物品用途】(.*?)(?=【|\Z)', text, re.DOTALL)
        if block_m and len(block_m.group(1).strip()) < 5:
            issues.append(Issue(
                level="error",
                code="DESIGN_NO_ARTICLE",
                message="【物品用途】內容過短，未充分說明物品名稱與用途",
                law_ref="專利法第126條第1項",
                suggestion="請明確填寫物品名稱（如「行動電話外殼」）及其主要用途。",
            ))

    # 聲明不主張色彩但附彩色圖
    if "不主張色彩" in text and re.search(r'\.(jpg|jpeg|png|color)', text, re.IGNORECASE):
        issues.append(Issue(
            level="warning",
            code="DESIGN_COLOR_MISMATCH",
            message="聲明「不主張色彩」但疑似附有彩色圖式",
            law_ref="專利審查基準第3篇§2.4（設計圖式）",
            suggestion="若不主張色彩，請改附黑白線條圖；若主張色彩，請刪除「不主張色彩」聲明。",
        ))

    # 一設計一申請提醒（若出現多個設計名稱）
    design_names = re.findall(r'設計名稱[：:]\s*(.+)', text)
    if len(design_names) > 1:
        issues.append(Issue(
            level="error",
            code="DESIGN_ONE_DESIGN_RULE",
            message="偵測到多個設計名稱，設計專利須「一設計一申請」",
            law_ref="專利法第129條",
            suggestion="每件申請案只能包含一個設計，請分拆為獨立申請案。",
        ))

    return issues


# ── 格式化輸出 ────────────────────────────────────────────────

LEVEL_EMOJI = {"error": "🔴", "warning": "🟡", "info": "🔵"}

def format_issues(issues: List[Issue]) -> str:
    if not issues:
        return "✅ 未發現問題，格式符合基本規範。"

    lines = [f"共發現 {len(issues)} 項問題：\n"]
    for i, iss in enumerate(issues, 1):
        emoji = LEVEL_EMOJI.get(iss.level, "⚪")
        lines.append(
            f"{emoji} **[{i}] {iss.message}**\n"
            f"   📌 法規依據：{iss.law_ref}\n"
            f"   💡 修正建議：{iss.suggestion}\n"
        )
    return "\n".join(lines)
