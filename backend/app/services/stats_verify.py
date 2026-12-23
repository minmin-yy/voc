"""行动卡改善效果统计检验（纯 Python，无外部科学计算依赖）。

基于改进前后两段周度计数的泊松速率对比（two-rate z-test），
输出改进前/后周均值、变化率、z 值、双尾 p 值与是否达到 95% 置信度显著。
"""
from __future__ import annotations

import math
from typing import Any


def _two_tailed_p_from_z(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def evaluate_before_after(
    weeks: list[dict[str, Any]],
    split_date: str | None = None,
) -> dict[str, Any]:
    """对按周排列的计数序列做改进前后统计对比。

    weeks: [{"week": "YYYY-MM-DD", "count": int}, ...]
    split_date: 行动卡创建/整改生效日期（ISO YYYY-MM-DD）；若为空或落在区间外则按序列中点切分。
    """
    if len(weeks) < 2:
        return {
            "enough_data": False,
            "before_weeks": len(weeks),
            "after_weeks": 0,
            "before_avg": None,
            "after_avg": None,
            "change_pct": None,
            "z_score": None,
            "p_value": None,
            "significant": False,
            "verdict": "样本周数不足（需至少 2 周），暂无法进行统计检验",
        }

    before = []
    after = []
    if split_date:
        cutoff = str(split_date)[:10]
        for w in weeks:
            if str(w.get("week") or "")[:10] < cutoff:
                before.append(int(w.get("count") or 0))
            else:
                after.append(int(w.get("count") or 0))

    if not before or not after:
        mid = len(weeks) // 2
        before = [int(w.get("count") or 0) for w in weeks[:mid]]
        after = [int(w.get("count") or 0) for w in weeks[mid:]]

    n1, n2 = len(before), len(after)
    s1, s2 = sum(before), sum(after)
    avg1 = s1 / n1
    avg2 = s2 / n2
    change_pct = round((avg2 - avg1) * 100 / avg1, 1) if avg1 > 0 else (0.0 if avg2 == 0 else 100.0)

    # 双泊松速率检验：H0: lambda1 == lambda2
    pooled_rate = (s1 + s2) / (n1 + n2)
    if pooled_rate <= 0:
        z_score = 0.0
        p_value = 1.0
    else:
        se = math.sqrt(pooled_rate * (1.0 / n1 + 1.0 / n2))
        z_score = (avg2 - avg1) / se if se > 0 else 0.0
        p_value = _two_tailed_p_from_z(z_score)

    significant = p_value < 0.05
    if avg2 < avg1 and significant:
        verdict = f"周均原声显著下降 {abs(change_pct):.1f}%（p={p_value:.3f} < 0.05，改善有效）"
    elif avg2 < avg1:
        verdict = f"周均原声下降 {abs(change_pct):.1f}%（p={p_value:.3f}，尚未达到 95% 统计显著，建议继续观察）"
    elif avg2 > avg1 and significant:
        verdict = f"周均原声显著上升 {change_pct:.1f}%（p={p_value:.3f} < 0.05，需复盘整改措施）"
    elif avg2 > avg1:
        verdict = f"周均原声上升 {change_pct:.1f}%（p={p_value:.3f}，波动未达显著）"
    else:
        verdict = "改进前后周均原声基本持平"

    return {
        "enough_data": True,
        "before_weeks": n1,
        "after_weeks": n2,
        "before_total": s1,
        "after_total": s2,
        "before_avg": round(avg1, 2),
        "after_avg": round(avg2, 2),
        "change_pct": change_pct,
        "z_score": round(z_score, 3),
        "p_value": round(p_value, 4),
        "significant": significant,
        "verdict": verdict,
    }
