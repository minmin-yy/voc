"""基础隐私脱敏服务：手机号、身份证号、邮箱、银行卡/长订单号脱敏。"""
from __future__ import annotations

import re

PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d)(\d{4})(\d{4})(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)([1-9]\d{3})\d{10}(\d{3}[\dXx])(?!\d)")
EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
ORDER_NO_RE = re.compile(r"(订单号|运单号|快递单号|单号)\s*[:：]?\s*([A-Za-z0-9]{10,24})")


def mask_pii_text(text: str | None) -> tuple[str | None, int, list[str]]:
    """对客诉原文中的个人敏感信息做脱敏，返回 (脱敏后文本, 命中次数, 命中类型列表)。"""
    if not text:
        return text, 0, []
    result = str(text)
    total_hits = 0
    hit_types: list[str] = []

    def _apply(pattern: re.Pattern[str], repl, label: str) -> None:
        nonlocal result, total_hits
        new_text, count = pattern.subn(repl, result)
        if count > 0:
            result = new_text
            total_hits += count
            hit_types.append(label)

    _apply(ID_CARD_RE, r"\1**********\2", "id_card")
    _apply(PHONE_RE, r"\1****\3", "phone")
    _apply(EMAIL_RE, r"\1***@\2", "email")
    _apply(ORDER_NO_RE, lambda m: f"{m.group(1)}：{m.group(2)[:3]}****{m.group(2)[-3:]}", "order_no")
    return result, total_hits, hit_types
