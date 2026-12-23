"""页面聚合接口：服务端把各维度明细树按原声 id 合并后计算页面所需汇总，浏览器不再下载逐条明细。

- GET /api/v1/board/page/<page>
    page ∈ sources, customer, lifecycle, orders, brand, reviews, status, cockpit, category, production, parts, function
- GET /api/v1/board/evidence?dim=<category|production|parts|function>&name=<名称>
    品质研发页点击某行时按需取该组前 20 条原声
进程内缓存 TTL 5 分钟；导入接口成功写入后调用 invalidate() 立即失效。
合并规则与前端 lib/dataset.ts 保持一致，保证数字不变。
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request

from . import analytics as A

bp = Blueprint("board_pages", __name__, url_prefix="/api/v1/board")

TTL = 300
_lock = threading.Lock()
_cache: dict = {"at": 0.0, "version": 0, "trees": None, "pages": {}, "fp": None}
_version = 0

# ---- 行数据缓存：analytics 的各接口每次都会重新从数据库装载全部原声（ORM 实例化是主要耗时），
# 这里按数据指纹缓存 _query_rows 的结果；指纹变化（导入、打标完成）即自动重建。只读共享，返回浅拷贝。
_rows_cache: dict = {"fp": None, "rows": None}
_orig_query_rows = A._query_rows


def _cached_query_rows():
    fp = _fingerprint()
    with _lock:
        if _rows_cache["rows"] is not None and _rows_cache["fp"] == fp:
            return [dict(r) for r in _rows_cache["rows"]]
    rows = _orig_query_rows()
    with _lock:
        _rows_cache.update(fp=fp, rows=rows)
    return [dict(r) for r in rows]


A._query_rows = _cached_query_rows

VOC = {"T1": "售前咨询", "T2": "物流与交付", "T3": "产品故障", "T4": "使用体验", "T5": "售后服务", "T6": "安全风险", "T7": "表扬与建议"}
VOC_ORDER = ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]
PROBLEM = {"T2", "T3", "T4", "T5", "T6"}
DIM_KEYS = {
    "category": ["category_l1", "category_l2", "category_l3"],
    "customer": None, "orders": None, "semantic": None, "brand": None,
    "lifecycle": ["生命周期"],
    "production": ["生产环节", "生产子环节"],
    "parts": ["部件大类", "部件"],
    "function": ["功能大类", "功能标签"],
}
ALL_DIMS = list(DIM_KEYS)


def invalidate() -> None:
    """数据变化（导入等）后清空缓存。"""
    global _version
    with _lock:
        _version += 1
        _cache["trees"] = None
        _cache["pages"] = {}
        _rows_cache["rows"] = None
        _rows_cache["fp"] = None


def warm_up(app) -> None:
    """进程启动后在后台预热缓存，避免重启后第一个访客承担冷启动计算。"""
    def run():
        try:
            with app.app_context():
                with app.test_request_context("/"):
                    for name in ("cockpit", "sources", "brand", "customer", "reviews"):
                        try:
                            _cached_page(name)
                        except Exception:  # noqa: BLE001
                            pass
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------- 数据合并（复刻前端 dataset.ts）
def _assign(recs, nodes, keys, depth=0):
    for n in nodes:
        for c in n.get("complaints") or []:
            r = recs.get(c["id"])
            if r is None:
                r = dict(c)
                recs[c["id"]] = r
            r[keys[depth]] = n["label"]
        if n.get("children"):
            for c in n["children"]:
                for x in c.get("complaints") or []:
                    r = recs.get(x["id"])
                    if r is None:
                        r = dict(x)
                        recs[x["id"]] = r
                    r[keys[depth]] = n["label"]
            _assign(recs, n["children"], keys, depth + 1)


def _fingerprint():
    """数据指纹：原声条数/最大 id、分析结果条数/最大 id、行动卡数量。任一变化即视为数据已更新，
    gunicorn 多进程下无需共享内存也能在下一次请求时重建缓存。"""
    from sqlalchemy import text
    from ..db import db
    row = db.session.execute(text(
        "SELECT (SELECT count(*) FROM dataset_info), (SELECT coalesce(max(id),0) FROM dataset_info), "
        "(SELECT count(*) FROM analysis_result), (SELECT coalesce(max(id),0) FROM analysis_result), "
        "(SELECT count(*) FROM action_card)"
    )).first()
    return tuple(int(x or 0) for x in row)


def _trees():
    now = time.time()
    fp = _fingerprint()
    with _lock:
        if _cache["trees"] is not None and _cache.get("fp") != fp:
            _cache["trees"] = None
            _cache["pages"] = {}
    with _lock:
        if _cache["trees"] is not None and _cache["version"] == _version and now - _cache["at"] < TTL:
            return _cache["trees"]
        version = _version
    rows = A._query_rows()
    filtered, _end = A._filtered_rows(rows, 6, None)
    trees = {d: A._dimension_tree(d, filtered) for d in ALL_DIMS}
    with _lock:
        if version == _version:
            _cache.update(at=now, version=version, trees=trees, pages={}, fp=fp)
    return trees


def merged(dims):
    trees = _trees()
    recs: dict = {}
    for d in ALL_DIMS:  # 固定顺序，与前端一致
        if d not in dims:
            continue
        tree = trees[d]
        keys = DIM_KEYS[d]
        if keys is None:
            for s in tree:
                _assign(recs, s.get("children") or [], [s["label"]])
        else:
            _assign(recs, tree, keys)
    return list(recs.values())


def _sections(dimension):
    """复刻前端 mergeSections：返回 (all, sec)"""
    tree = _trees()[dimension]
    recs: dict = {}
    sec: dict = {}
    for s in tree:
        sec[s["label"]] = [{"label": c["label"], "ids": [x["id"] for x in c.get("complaints") or []]} for c in s.get("children") or []]
        for c in s.get("children") or []:
            for x in c.get("complaints") or []:
                r = recs.get(x["id"])
                if r is None:
                    r = dict(x)
                    recs[x["id"]] = r
                r[s["label"]] = c["label"]
    return list(recs.values()), sec, recs


# ---------------------------------------------------------------- 小工具（与前端同名函数语义一致）
def is_problem(r):
    return (r.get("voc_type") or "") in PROBLEM


def month_of(r):
    t = r.get("time")
    return t[:7] if t else ""


def months_of(rows):
    return sorted({month_of(r) for r in rows if month_of(r)})


def month_label(m):
    return str(int(m[5:7])) + " 月"


def count_by(arr, key):
    c: dict = {}
    for t in arr:
        k = key(t)
        if k:
            c[k] = c.get(k, 0) + 1
    return [[k, v] for k, v in sorted(c.items(), key=lambda kv: -kv[1])]


def tag_counts(rows):
    c: dict = {}
    for r in rows:
        for t in r.get("function_tag_l2") or []:
            c[t] = c.get(t, 0) + 1
    return [[k, v] for k, v in sorted(c.items(), key=lambda kv: -kv[1])]


def first(lst):
    return lst[0] if lst else None


def voc_of(r):
    t = r.get("voc_type")
    return VOC.get(t) if t else None


def _parse_time(t):
    if not t:
        return None
    try:
        return datetime.fromisoformat(str(t).replace(" ", "T"))
    except ValueError:
        return None


def week_key(t):
    d = _parse_time(t)
    if d is None:
        return None
    return (d - timedelta(days=d.weekday())).strftime("%Y-%m-%d")


def week_of(t):
    d = _parse_time(t)
    if d is None:
        return None
    return (d - timedelta(days=d.weekday())).strftime("%m/%d")


def slim(r):
    if not r:
        return None
    return {"id": r.get("id"), "text": r.get("text") or "", "source": r.get("source"), "time": r.get("time"),
            "category_l3": r.get("category_l3"), "item_title": r.get("item_title"), "voc_type": r.get("voc_type")}


def _resp_json(resp):
    if isinstance(resp, tuple):
        resp = resp[0]
    return resp.get_json()


# ---------------------------------------------------------------- 页面计算
def page_cockpit():
    from .actions import list_actions
    ck = _resp_json(A.cockpit())["data"]
    ao = _resp_json(A.action_overview())["data"]
    ac = _resp_json(list_actions())
    rows = merged(["category", "semantic"])
    months = months_of(rows)
    types = [t for t in VOC_ORDER if any(r.get("voc_type") == t for r in rows)]
    monthly = [dict({"label": month_label(mo)}, **{t: sum(1 for r in rows if month_of(r) == mo and r.get("voc_type") == t) for t in types}) for mo in months]
    wk = sorted({week_key(r.get("time")) for r in rows if week_key(r.get("time"))})
    weekly = []
    for w in wk:
        in_w = [r for r in rows if week_key(r.get("time")) == w]
        weekly.append(dict({"label": week_of(in_w[0].get("time")) or w}, **{t: sum(1 for r in in_w if r.get("voc_type") == t) for t in types}))
    cats = [c for c, _ in count_by(rows, lambda r: r.get("category_l3"))]
    prob_rows = [r for r in rows if is_problem(r)]
    return {
        "ck": ck, "ao": ao, "ac": ac, "n": len(rows), "months": months, "types": types, "monthly": monthly, "weekly": weekly,
        "monthTotals": [sum(1 for r in rows if month_of(r) == mo) for mo in months],
        "monthSafe": [sum(1 for r in rows if month_of(r) == mo and (r.get("voc_type") == "T6" or r.get("is_safety"))) for mo in months],
        "radar": [{"label": VOC[t], "count": sum(1 for r in rows if r.get("voc_type") == t)} for t in VOC_ORDER],
        "heat": [{"label": c, "values": [sum(1 for r in rows if r.get("category_l3") == c and r.get("voc_type") == t) for t in VOC_ORDER]} for c in cats],
        "evals": count_by(rows, lambda r: r.get("评价等级")),
        "emotions": count_by(rows, lambda r: r.get("情绪维度")),
        "plats": count_by(rows, lambda r: r.get("source")),
        "tags": tag_counts(prob_rows)[:8],
        "probN": len(prob_rows),
    }


def page_sources():
    from ..models import DatasetInfo
    ck = _resp_json(A.cockpit())["data"]
    total = DatasetInfo.query.count()
    all_rows, sec, _ = _sections("brand")
    plat = sec.get("购买平台", [])
    by_plat = {s["label"]: len(s["ids"]) for s in plat}
    ids_time = {}
    for s in _trees()["brand"]:
        if s["label"] == "购买平台":
            for c in s.get("children") or []:
                ids_time[c["label"]] = [x.get("time") for x in c.get("complaints") or []]
    oct_by_plat = {k: sum(1 for t in v if t and t.startswith(ck["month"])) for k, v in ids_time.items()}
    cat_rows = merged(["category"])
    months = months_of(cat_rows)
    return {
        "total": total, "ck": ck, "byPlat": by_plat, "octByPlat": oct_by_plat, "months": months,
        "monthly": [sum(1 for r in cat_rows if month_of(r) == mo) for mo in months],
        "types": count_by(cat_rows, lambda r: r.get("voc_type")),
    }


CUST_DIMS = [
    {"key": "用户类型", "order": None},
    {"key": "大区", "order": None},
    {"key": "城市线级", "order": ["一线", "新一线", "二线", "三线", "四线及以下"]},
    {"key": "购买平台", "order": None},
    {"key": "购买价格带", "order": ["99-199", "199-299", "299-499"]},
    {"key": "会员等级", "order": ["非会员", "普通会员", "银卡", "金卡"]},
    {"key": "年龄", "order": ["18-24", "25-30", "31-40", "41-50", "50+"]},
    {"key": "使用场景", "order": None},
]


def _distinctive(prob_rows, group_prob, overall_tags):
    """该人群相对整体「高出最多」的问题标签：lift = 人群内占比 / 整体占比，要求人群内至少 3 条且 lift > 1.15"""
    if not group_prob:
        return None
    total_prob = len(prob_rows) or 1
    best = None
    for tag, n in tag_counts(group_prob):
        if n < 3:
            continue
        g_share = n / len(group_prob)
        o_share = overall_tags.get(tag, 0) / total_prob
        if not o_share:
            continue
        lift = g_share / o_share
        if lift > 1.15 and (best is None or lift > best["lift"] + 1e-9):
            best = {"tag": tag, "n": n, "share": round(g_share * 100, 1), "overallShare": round(o_share * 100, 1), "lift": round(lift, 2)}
    return best


def page_customer():
    rows = merged(["category", "customer", "orders", "semantic"])
    total = len(rows)
    prob = [r for r in rows if is_problem(r)]
    months = months_of(rows)
    overall_tags = {k: v for k, v in tag_counts(prob)}
    voc_cols = [VOC[t] for t in VOC_ORDER]
    cat_cols = [c for c, _ in count_by(rows, lambda r: r.get("category_l3"))]
    emo_cols = [c for c, _ in count_by(rows, lambda r: r.get("情绪维度"))]
    out_dims = {}
    for d in CUST_DIMS:
        k = d["key"]
        names = [n for n, _ in count_by(rows, lambda r: r.get(k))]
        if d["order"]:
            names.sort(key=lambda n: d["order"].index(n) if n in d["order"] else len(d["order"]))
        groups = []
        for name in names:
            rs = [r for r in rows if r.get(k) == name]
            pr = [r for r in rs if is_problem(r)]
            sample = next((r for r in pr if (r.get("severity") or 0) >= 3), pr[0] if pr else None)
            groups.append({
                "name": name, "n": len(rs), "probN": len(pr),
                "negN": sum(1 for r in rs if r.get("情绪维度") in ("愤怒", "恐惧")),
                "topCat": first(count_by(pr, lambda r: r.get("category_l3"))),
                "topType": first(count_by(pr, voc_of)),
                "topTag": first(tag_counts(pr)),
                "topEmo": first(count_by([r for r in rs if r.get("情绪维度") != "平静"], lambda r: r.get("情绪维度"))),
                "distinct": _distinctive(prob, pr, overall_tags),
                "sample": slim(sample),
                "monthly": [sum(1 for r in rs if month_of(r) == mo) for mo in months],
            })
        heat = {}
        for ck, cols, fn in (("voc", voc_cols, voc_of), ("category_l3", cat_cols, lambda r: r.get("category_l3")), ("情绪维度", emo_cols, lambda r: r.get("情绪维度"))):
            heat[ck] = {"cols": cols, "rows": [{"label": n, "values": [sum(1 for r in rows if r.get(k) == n and fn(r) == c) for c in cols]} for n in names]}
        out_dims[k] = {"groups": groups, "heat": heat}
    combos: dict = {}
    for r in rows:
        if r.get("用户类型") and r.get("年龄"):
            combos.setdefault(r["用户类型"] + " · " + r["年龄"], []).append(r)
    focus = sorted(({"k": k, "n": len(rs), "p": sum(1 for r in rs if is_problem(r))} for k, rs in combos.items()), key=lambda x: -x["p"])[:3]
    return {
        "total": total, "probN": len(prob), "months": months,
        "monthTotals": [sum(1 for r in rows if month_of(r) == mo) for mo in months],
        "female": sum(1 for r in rows if r.get("性别") == "女"),
        "dims": out_dims, "focus": focus,
        "overallTags": tag_counts(prob)[:5],
    }


STAGES = ["售前咨询", "签收 7 天内", "使用 7–30 天", "使用 1–3 个月", "使用 3–12 个月", "使用 1 年以上"]
GROUPS = [
    {"key": "pre", "stages": ["售前咨询"]},
    {"key": "early", "stages": ["签收 7 天内", "使用 7–30 天"]},
    {"key": "mid", "stages": ["使用 1–3 个月", "使用 3–12 个月"]},
    {"key": "late", "stages": ["使用 1 年以上"]},
]


def page_lifecycle():
    leaves = _trees()["lifecycle"]
    by = {l["label"]: l.get("complaints") or [] for l in leaves}
    order = [s for s in STAGES if s in by] + [l["label"] for l in leaves if l["label"] not in STAGES]
    months = sorted({(c.get("time") or "")[:7] for l in leaves for c in l.get("complaints") or [] if c.get("time")})[-6:]
    stages = []
    for s in order:
        cs = by.get(s, [])
        prob = [c for c in cs if is_problem(c)]
        issue = first(count_by([{"t": t} for c in prob for t in c.get("function_tag_l2") or []], lambda x: x["t"]))
        typ = first(count_by(cs, voc_of))
        sample = next((c for c in prob if issue[0] in (c.get("function_tag_l2") or [])), None) if issue else (cs[0] if cs else None)
        stages.append({"s": s, "n": len(cs), "probN": len(prob), "issue": issue, "type": typ, "sample": slim(sample),
                       "types": {t: sum(1 for c in cs if c.get("voc_type") == t) for t in VOC_ORDER},
                       "monthly": [sum(1 for c in cs if (c.get("time") or "").startswith(mo)) for mo in months]})
    return {"order": order, "months": months, "stages": stages, "total": sum(len(l.get("complaints") or []) for l in leaves)}


def page_orders():
    all_rows, sec, recs = _sections("orders")

    def rs(ids):
        return [recs[i] for i in ids]
    months = sorted(s["label"] for s in sec.get("投诉月份", []))
    counts = lambda label: [{"label": s["label"], "n": len(s["ids"]), "prob": sum(1 for r in rs(s["ids"]) if is_problem(r))} for s in sec.get(label, [])]
    return {
        "total": len(all_rows), "prob": sum(1 for r in all_rows if is_problem(r)), "months": months,
        "promo": counts("促销类型"), "warranty": counts("在保状态"), "gift": counts("是否赠品"), "priceBand": counts("购买价格带"),
        "tabs": {label: counts(label) for label in ("购买价格带", "购买平台", "购买到投诉时长", "投诉季节")},
        "monthProb": [sum(1 for r in all_rows if (r.get("time") or "").startswith(mo) and is_problem(r)) for mo in months],
        "monthPromo": [sum(1 for r in all_rows if (r.get("time") or "").startswith(mo) and r.get("促销类型") and r.get("促销类型") != "日常价") for mo in months],
    }


def page_brand():
    all_rows, sec, recs = _sections("brand")
    ao = _resp_json(A.action_overview())["data"]

    def rs(ids):
        return [recs[i] for i in ids]
    counts = lambda label: [{"label": s["label"], "n": len(s["ids"]), "prob": sum(1 for r in rs(s["ids"]) if is_problem(r))} for s in sec.get(label, [])]
    promos = [s["label"] for s in sec.get("促销类型", [])]
    heat = [{"label": p["label"], "values": [sum(1 for r in rs(p["ids"]) if r.get("促销类型") == pr and is_problem(r)) for pr in promos]} for p in sec.get("购买平台", [])]
    months = months_of(all_rows)
    return {
        "total": len(all_rows), "platforms": ao["platforms"], "promos": promos, "heat": heat,
        "platRate": counts("购买平台"), "promoRate": counts("促销类型"), "months": months,
        "monthLive": [sum(1 for r in all_rows if month_of(r) == mo and r.get("促销类型") == "直播间专享") for mo in months],
    }


REVIEW_KEYS = ["id", "source", "text", "time", "voc_type", "is_safety", "function_tag_l2", "item_title", "owner_dept",
               "category_l3", "评价等级", "情绪维度", "用户类型", "大区", "购买平台"]


def page_reviews():
    rows = merged(["category", "customer", "semantic"])
    rows = sorted(rows, key=lambda r: r["id"], reverse=True)
    rows = sorted(rows, key=lambda r: r.get("time") or "", reverse=True)
    return {"rows": [{k: r.get(k) for k in REVIEW_KEYS} for r in rows]}


def page_status():
    rows = merged(["category"])
    times = sorted(r.get("time") for r in rows if r.get("time"))
    return {"total": len(rows), "analyzed": sum(1 for r in rows if r.get("voc_type")),
            "types": count_by(rows, lambda r: VOC.get(r.get("voc_type")) if r.get("voc_type") else "未分类"),
            "range": ((times[0][:10] if times else "") + " 至 " + (times[-1][:10] if times else ""))}


QCFG = {
    "category": {"key": "category_l3", "group": "category_l2"},
    "production": {"key": "生产子环节", "group": "生产环节"},
    "parts": {"key": "部件", "group": "部件大类"},
    "function": {"key": "功能标签", "group": "功能大类"},
}


def _quality_rows(dim):
    dims = ["category"] if dim == "category" else ["category", dim]
    data_rows = merged(dims)
    key = QCFG[dim]["key"]
    return data_rows, [r for r in data_rows if r.get(key)]


def page_quality(dim):
    cfg = QCFG[dim]
    key, gkey = cfg["key"], cfg["group"]
    data_rows, rows = _quality_rows(dim)
    months = months_of(data_rows)
    items = []
    for name, n in count_by(rows, lambda r: r.get(key)):
        rs = [r for r in rows if r.get(key) == name]
        prob = [r for r in rs if is_problem(r)]
        base = prob if prob else rs
        monthly = [sum(1 for r in rs if month_of(r) == mo) for mo in months]
        last = monthly[-1] if monthly else 0
        prev = monthly[-2] if len(monthly) > 1 else 0
        parts = [{"p": p} for r in base for p in (r.get("part_name") or [])]
        items.append({
            "name": name, "n": n, "probN": len(prob), "group": rs[0].get(gkey),
            "topType": first(count_by(base, voc_of)),
            "topCat": first(count_by(base, lambda r: r.get("category_l3"))),
            "topTag": first(tag_counts(base)),
            "topPart": first(count_by(parts, lambda x: x["p"])),
            "stage": rs[0].get("生产环节"),
            "dept": first(count_by(base, lambda r: r.get("owner_dept"))),
            "basis": first(count_by(base, lambda r: r.get("attribution_basis"))),
            "safety": sum(1 for r in rs if r.get("is_safety") or r.get("voc_type") == "T6"),
            "mom": float("%.1f" % ((last - prev) / prev * 100)) if prev else None,
            "monthly": monthly,
            "types": {t: sum(1 for r in rs if r.get("voc_type") == t) for t in VOC_ORDER},
        })
    cats = [c for c, _ in count_by(rows, lambda r: r.get("category_l3"))]
    top_names = [x["name"] for x in items[:10]]
    heat = [{"label": c, "values": [sum(1 for r in rows if r.get("category_l3") == c and r.get(key) == nm) for nm in top_names]} for c in cats]
    return {"rowsN": len(rows), "allN": len(data_rows), "months": months, "items": items, "topNames": top_names, "heat": heat,
            "groups": count_by(rows, lambda r: r.get(gkey)),
            "monthRows": [sum(1 for r in rows if month_of(r) == mo) for mo in months]}


def evidence(dim, name):
    key = QCFG[dim]["key"]
    _all, rows = _quality_rows(dim)
    rs = [r for r in rows if r.get(key) == name]
    return [{"id": r.get("id"), "text": r.get("text") or "", "platform": r.get("source"), "time": r.get("time"), "item_title": r.get("item_title")} for r in rs[:20]]


PAGES = {
    "cockpit": page_cockpit, "sources": page_sources, "customer": page_customer, "lifecycle": page_lifecycle,
    "orders": page_orders, "brand": page_brand, "reviews": page_reviews, "status": page_status,
    "category": lambda: page_quality("category"), "production": lambda: page_quality("production"),
    "parts": lambda: page_quality("parts"), "function": lambda: page_quality("function"),
}


def _cached_page(name):
    _trees()  # 确保缓存有效（过期或失效时重建并清空 pages）
    with _lock:
        hit = _cache["pages"].get(name)
        if hit is not None:
            return hit, True
    data = PAGES[name]()
    with _lock:
        _cache["pages"][name] = data
    return data, False


@bp.get("/page/<name>")
def board_page(name):
    if name not in PAGES:
        return jsonify({"error": "未知页面"}), 404
    t0 = time.time()
    data, hit = _cached_page(name)
    resp = jsonify({"data": data, "meta": {"page": name, "cached": hit, "elapsedMs": round((time.time() - t0) * 1000, 1)}})
    resp.headers["Cache-Control"] = "private, max-age=0, stale-while-revalidate=600"
    return resp


@bp.get("/evidence")
def board_evidence():
    dim = request.args.get("dim", "")
    name = request.args.get("name", "")
    if dim not in QCFG:
        return jsonify({"error": "未知维度"}), 400
    return jsonify({"data": {"items": evidence(dim, name)}})
