// 数据层：全部走同源 /api（本地预览经 Vite 只读代理到线上）
import { useEffect, useState } from "react";

export const VOC: Record<string, string> = { T1: "售前咨询", T2: "物流与交付", T3: "产品故障", T4: "使用体验", T5: "售后服务", T6: "安全风险", T7: "表扬与建议" };
export const VOC_ORDER = ["T1", "T2", "T3", "T4", "T5", "T6", "T7"];
export const PROBLEM_TYPES = new Set(["T2", "T3", "T4", "T5", "T6"]); // 问题类原声：物流/故障/体验/售后/安全
/** 全站固定：同一原声类型永远同一颜色。安全风险用橙色（全站唯一的风险强调色） */
export const VOC_COLOR: Record<string, [string, string]> = {
  T1: ["var(--color-slate-300)", "var(--color-slate-400)"],
  T2: ["var(--color-orange-200)", "var(--color-orange-300)"],
  T3: ["var(--color-slate-500)", "var(--color-slate-600)"],
  T4: ["var(--color-slate-400)", "var(--color-slate-500)"],
  T5: ["var(--color-orange-300)", "var(--color-orange-400)"],
  T6: ["var(--color-orange-500)", "var(--color-orange-600)"],
  T7: ["var(--color-slate-200)", "var(--color-slate-300)"],
};
export const vocColor = (label: string) => { const k = Object.keys(VOC).find((t) => VOC[t] === label); return k ? { color: VOC_COLOR[k][0], activeColor: VOC_COLOR[k][1] } : {}; };
/** 有序阶段/分组：石板灰由浅到深 */
export const RAMP: [string, string][] = [
  ["var(--color-slate-300)", "var(--color-slate-400)"],
  ["var(--color-slate-400)", "var(--color-slate-500)"],
  ["var(--color-slate-500)", "var(--color-slate-600)"],
  ["var(--color-slate-600)", "var(--color-slate-700)"],
  ["var(--color-slate-700)", "var(--color-slate-800)"],
  ["var(--color-slate-800)", "var(--color-slate-900)"],
];
export const ACCENT: [string, string] = ["var(--color-orange-400)", "var(--color-orange-500)"];
export const NEUTRAL: [string, string] = ["var(--color-slate-400)", "var(--color-slate-500)"];

export const DATASET_LABEL = "演示数据集 · 小熊电器 1000 条";
export const DATA_RANGE = "数据区间 2026.05.01 – 2026.10.31";

export type Complaint = { id: number; source: string; text: string; time: string | null; voc_type: string | null; severity: number | null; is_safety: boolean; function_tag_l2: string[]; item_title: string | null; owner_dept: string | null; part_name?: string[] };
export type Leaf = { label: string; complaints: Complaint[] };
export type Section = { label: string; children: Leaf[] };

export async function getJson<T = any>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, { headers: { Accept: "application/json" }, ...init });
  if (!r.ok) throw new Error(url.split("?")[0] + "：HTTP " + r.status);
  return r.json();
}
export const v1 = <T = any>(p: string) => getJson<{ data: T; meta: any }>("/api/v1/" + p).then((x) => x.data);

const cache = new Map<string, Promise<any>>();
export function cached<T>(key: string, fn: () => Promise<T>): Promise<T> {
  if (!cache.has(key)) cache.set(key, fn().catch((e) => { cache.delete(key); throw e; }));
  return cache.get(key)!;
}
export function useApi<T>(key: string, fn: () => Promise<T>) {
  const [state, set] = useState<{ data?: T; error?: string }>({});
  useEffect(() => { let alive = true; cached(key, fn).then((data) => alive && set({ data }), (e) => alive && set({ error: String(e.message ?? e) })); return () => { alive = false; }; }, [key]);
  return state;
}

export type Rec = Complaint & Record<string, any>;
/** 把「分段树」（每段是一个维度的分组）按原声 id 合并成逐条记录，便于交叉统计 */
export function mergeSections(tree: Section[]) {
  const recs = new Map<number, Rec>();
  const sec: Record<string, { label: string; ids: number[] }[]> = {};
  for (const s of tree) {
    sec[s.label] = s.children.map((c) => ({ label: c.label, ids: c.complaints.map((x) => x.id) }));
    for (const c of s.children) for (const x of c.complaints) { const r = recs.get(x.id) ?? ({ ...x } as Rec); r[s.label] = c.label; recs.set(x.id, r); }
  }
  return { recs, all: [...recs.values()], sec };
}
export const isProblem = (r: { voc_type: string | null }) => PROBLEM_TYPES.has(r.voc_type ?? "");
export function pct(a: number, b: number, d = 1) { return b ? +((a / b) * 100).toFixed(d) : 0; }
export function topBy<T>(arr: T[], key: (t: T) => string | undefined | null) {
  const m = new Map<string, number>();
  arr.forEach((t) => { const k = key(t); if (k) m.set(k, (m.get(k) ?? 0) + 1); });
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}
export function shortText(s: string, n = 34) { return s.length > n ? s.slice(0, n) + "…" : s; }
export const fmtN = (n: number) => n.toLocaleString("zh-CN") + " 条";
