import { useMemo, useState } from "react";
import { RiSearchLine } from "@remixicon/react";
import { Table, TableHeader, TableColumn, TableBody, TableRow, TableCell } from "@/components/base/table/table";
import { Button } from "@/components/base/buttons/button";
import { Chip } from "@/components/base/badges/chip";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { EvidenceDrawer } from "@/shared/EvidenceDrawer";
import { useApi, VOC, VOC_ORDER, pct, shortText } from "@/lib/api";

type FullRec = { id: number; source: string; text: string; time: string | null; voc_type: string | null; is_safety: boolean; function_tag_l2: string[]; item_title: string | null; owner_dept: string | null; category_l3?: string | null; [k: string]: any };
import { boardPage, isProblemRec, countBy, monthsOf, monthOf, monthLabel } from "@/lib/dataset";

const PAGE = 20;

export function ReviewsPage() {
  const { data, error } = useApi<{ rows: FullRec[] }>("board-reviews", () => boardPage<{ rows: FullRec[] }>("reviews"));
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [plat, setPlat] = useState("");
  const [cat, setCat] = useState("");
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<number | null>(null);
  const m = useMemo(() => {
    if (!data) return null;
    const rows = [...data.rows].sort((a, b) => (b.time ?? "").localeCompare(a.time ?? "") || b.id - a.id);
    const months = monthsOf(rows);
    return { rows, months, plats: countBy(rows, (r) => r.source).map(([p]) => p), cats: countBy(rows, (r) => r.category_l3).map(([c]) => c) };
  }, [data]);
  const header = <PageHeader title="原声数据" desc="逐条查看原声、AI 打标结果与客户维度，点击一行查看完整详情" />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!m) return <>{header}<Loading /></>;
  const rows = m.rows;
  const kw = q.trim();
  const filtered = rows.filter((r) => (!type || r.voc_type === type) && (!plat || r.source === plat) && (!cat || r.category_l3 === cat) && (!kw || r.text.includes(kw) || (r.item_title ?? "").includes(kw) || String(r.id) === kw));
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE));
  const cur = Math.min(page, pages);
  const view = filtered.slice((cur - 1) * PAGE, cur * PAGE);
  const prob = rows.filter(isProblemRec).length;
  const safety = rows.filter((r) => r.is_safety || r.voc_type === "T6").length;
  const neg = rows.filter((r) => r["评价等级"] === "差评").length;
  const kpis: Kpi[] = [
    { label: "原声总量", value: rows.length, unit: "条", delta: m.plats.length + " 个渠道", spark: m.months.map((mo) => rows.filter((r) => monthOf(r) === mo).length), sparkLabels: m.months.map(monthLabel), note: "右：月度入库" },
    { label: "问题类原声", value: prob, unit: "条", delta: pct(prob, rows.length) + "%", dist: VOC_ORDER.map((t) => ({ label: VOC[t], value: rows.filter((r) => r.voc_type === t).length })), note: "右：类型构成" },
    { label: "差评", value: neg, unit: "条", delta: pct(neg, rows.length) + "%", dist: countBy(rows, (r) => r["评价等级"]).map(([l, v]) => ({ label: l, value: v })), note: "按评价等级" },
    { label: "安全风险", value: safety, unit: "条", delta: pct(safety, rows.length) + "%", lines: countBy(rows.filter((r) => r.is_safety || r.voc_type === "T6"), (r) => r.category_l3).slice(0, 3).map(([c, n]) => ({ label: c, value: n + " 条" })), note: "右：涉及品类前三", accent: safety > 0 },
  ];
  const selCls = "rounded-lg border border-border-button-default bg-background-primary-default px-2.5 py-1.5 text-body-regular text-text-primary";
  const reset = () => { setPage(1); };
  const selRec: FullRec | undefined = sel != null ? m.rows.find((r) => r.id === sel) : undefined;
  return (
    <>
      {header}
      <KpiCards items={kpis} />
      <Panel title="原声明细" desc={"筛选结果 " + filtered.length + " 条 · 第 " + cur + " / " + pages + " 页"} right={
        <div className="flex flex-wrap items-center gap-2">
          <label className="relative"><RiSearchLine className="pointer-events-none absolute start-2 top-1/2 size-4 -translate-y-1/2 text-foreground-icon-secondary" /><input value={q} onChange={(e) => { setQ(e.target.value); reset(); }} placeholder="搜索原声、商品或编号" className={selCls + " w-56 ps-7"} /></label>
          <select aria-label="原声类型" value={type} onChange={(e) => { setType(e.target.value); reset(); }} className={selCls}><option value="">全部类型</option>{VOC_ORDER.map((t) => <option key={t} value={t}>{VOC[t]}</option>)}</select>
          <select aria-label="渠道" value={plat} onChange={(e) => { setPlat(e.target.value); reset(); }} className={selCls}><option value="">全部渠道</option>{m.plats.map((p) => <option key={p}>{p}</option>)}</select>
          <select aria-label="品类" value={cat} onChange={(e) => { setCat(e.target.value); reset(); }} className={selCls}><option value="">全部品类</option>{m.cats.map((c) => <option key={c}>{c}</option>)}</select>
        </div>
      }>
        <Table aria-label="原声明细" size="sm" onRowAction={(k) => setSel(Number(String(k).replace("r", "")))}>
          <TableHeader>
            <TableColumn isRowHeader>编号</TableColumn><TableColumn>时间</TableColumn><TableColumn>渠道</TableColumn><TableColumn>品类</TableColumn><TableColumn>原声</TableColumn><TableColumn>类型</TableColumn><TableColumn>问题标签</TableColumn><TableColumn>评价</TableColumn><TableColumn>责任部门</TableColumn>
          </TableHeader>
          <TableBody>
            {view.map((r) => (
              <TableRow key={r.id} id={"r" + r.id}>
                <TableCell>#{r.id}</TableCell>
                <TableCell><span className="whitespace-nowrap">{(r.time ?? "").slice(0, 16)}</span></TableCell>
                <TableCell>{r.source}</TableCell>
                <TableCell>{r.category_l3 ?? "—"}</TableCell>
                <TableCell><span className="text-body-regular">{shortText(r.text, 36)}</span></TableCell>
                <TableCell><Chip variant="caption" color={r.voc_type === "T6" ? "orange" : "neutral"}>{r.voc_type ? VOC[r.voc_type] : "未分类"}</Chip></TableCell>
                <TableCell>{(r.function_tag_l2 ?? []).slice(0, 2).join("、") || "—"}</TableCell>
                <TableCell>{r["评价等级"] ?? "—"}</TableCell>
                <TableCell>{r.owner_dept ?? "—"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <div className="flex items-center justify-end gap-2">
          <Button variant="secondary" size="small" disabled={cur <= 1} onClick={() => setPage(cur - 1)}>上一页</Button>
          <span className="text-body-regular text-text-secondary">{cur} / {pages}</span>
          <Button variant="secondary" size="small" disabled={cur >= pages} onClick={() => setPage(cur + 1)}>下一页</Button>
        </div>
      </Panel>
      <EvidenceDrawer open={sel != null} onClose={() => setSel(null)} title={selRec ? "原声 #" + selRec.id : "原声"} description={selRec ? [selRec.source, selRec.time, selRec.category_l3, selRec["用户类型"], selRec["大区"], selRec["购买平台"] ? "购买于" + selRec["购买平台"] : null, selRec["情绪维度"]].filter(Boolean).join(" · ") : ""} ids={sel != null ? [sel] : undefined} />
    </>
  );
}
