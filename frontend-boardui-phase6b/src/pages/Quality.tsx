import { useEffect, useMemo, useState } from "react";
import { BarListCard } from "@/components/application/charts/bar-list-card";
import { HeatmapChartCard } from "@/components/application/charts/heatmap-chart-card";
import { AreaChartCard } from "@/components/application/charts/area-chart-card";
import { Table, TableHeader, TableColumn, TableBody, TableRow, TableCell } from "@/components/base/table/table";
import { Chip } from "@/components/base/badges/chip";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { EvidenceDrawer, type Evidence } from "@/shared/EvidenceDrawer";
import { useApi, pct, shortText, getJson } from "@/lib/api";
import { boardPage, monthLabel } from "@/lib/dataset";

type Dim = "category" | "production" | "parts" | "function";
const CFG: Record<Dim, { title: string; desc: string; unit: string }> = {
  category: { title: "品类分析", desc: "哪个品类问题最多、集中在什么问题，以及对应的改动建议", unit: "品类" },
  production: { title: "生产环节", desc: "问题归因到哪个生产环节，根因线索与改动建议", unit: "环节" },
  parts: { title: "产品部件", desc: "问题出在哪个部件，涉及哪些品类，以及改动建议", unit: "部件" },
  function: { title: "功能分析", desc: "按功能问题分类看问题规模、涉及品类与改动建议", unit: "功能问题" },
};

const DEPT_BY_TYPE: Record<string, string> = { T2: "仓储物流", T5: "客服中心", T1: "电商运营", T7: "品牌营销" };
type Pair = [string, number] | null;
type Item = { name: string; n: number; probN: number; group?: string | null; topType: Pair; topCat: Pair; topTag: Pair; topPart: Pair; stage?: string | null; dept: Pair; basis: Pair; safety: number; mom: number | null; monthly: number[]; types: Record<string, number> };
type QualityData = { rowsN: number; allN: number; months: string[]; items: Item[]; topNames: string[]; heat: { label: string; values: number[] }[]; groups: [string, number][]; monthRows: number[] };

function suggestion(dim: Dim, name: string, topType: string | undefined, topCat: string | undefined, stage: string | null | undefined, tag: string | undefined): string {
  const tg = "「" + (tag ?? name) + "」";
  const where = topCat && dim !== "category" ? "，优先覆盖" + topCat : "";
  if (dim === "production") {
    if (stage === "原材料") return "针对" + tg + "追溯" + name + "相关供应商批次，增加来料与出厂检验项" + where;
    if (stage === "包装运输") return "针对" + tg + "复核包装防护方案与跌落测试，物流环节加防撞标识" + where;
    if (stage === "生产制造") return "针对" + tg + "排查" + name + "工序与过程检验记录，对问题批次复检" + where;
    if (stage === "购买咨询") return "详情页补充" + tg + "的说明与对比，客服配置标准答复" + where;
  }
  if (dim === "parts") return "对「" + name + "」做" + tg + "专项可靠性测试与来料检验" + where;
  if (dim === "function") return "围绕" + tg + "立项改进" + where + (topType === "售前咨询" || topType === "表扬与建议" ? "，并优化详情页与客服答复" : "，整改后跟踪同类原声变化");
  const act = topType === "物流与交付" ? "核查仓储发货与包装防护流程" : topType === "售后服务" ? "梳理售后响应时效与处理标准" : topType === "售前咨询" ? "补充详情页说明与客服标准答复" : topType === "安全风险" ? "立即排查安全隐患并评估召回或整改" : "安排品质复测并定位失效部件";
  return name + "以" + tg + "为主：" + act + "，纳入行动卡跟踪";
}

function QualityPage({ dim }: { dim: Dim }) {
  const cfg = CFG[dim];
  const { data: m, error } = useApi<QualityData>("board-" + dim, () => boardPage<QualityData>(dim));
  const [sel, setSel] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<Evidence[] | undefined>(undefined);
  useEffect(() => {
    if (!sel) return;
    let alive = true;
    setEvidence(undefined);
    getJson<{ data: { items: Evidence[] } }>("/api/v1/board/evidence?dim=" + dim + "&name=" + encodeURIComponent(sel)).then((r) => alive && setEvidence(r.data.items)).catch(() => alive && setEvidence([]));
    return () => { alive = false; };
  }, [sel, dim]);
  const view = useMemo(() => {
    if (!m) return null;
    const top5 = m.items.slice(0, 5);
    const byProb = [...m.items].sort((a, b) => b.probN - a.probN || b.n - a.n);
    const trend = m.months.map((mo, i) => ({ label: monthLabel(mo), ...Object.fromEntries(top5.map((x, j) => ["s" + j, x.monthly[i]])) }));
    return { top5, byProb, trend };
  }, [m]);
  const header = <PageHeader title={cfg.title} desc={cfg.desc} />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!m || !view) return <>{header}<Loading /></>;
  const top = view.byProb[0];
  const rising = [...m.items].filter((x) => x.mom != null && x.n >= 10).sort((a, b) => (b.mom ?? 0) - (a.mom ?? 0))[0];
  const ml = m.months.map(monthLabel);
  const kpis: Kpi[] = [
    { label: "纳入分析的原声", value: m.rowsN, unit: "条", delta: "占全部 " + pct(m.rowsN, m.allN) + "%", spark: m.monthRows, sparkLabels: ml, note: dim === "production" || dim === "parts" ? "仅统计已归因的原声" : "全部原声" },
    { label: cfg.unit + "数量", value: m.items.length, unit: "个", lines: m.items.slice(0, 3).map((x) => ({ label: x.name, value: x.n + " 条" })), note: "右：前三名" },
    { label: "问题最多的" + cfg.unit, value: top?.name ?? "—", delta: "问题类 " + (top?.probN ?? 0) + " 条", dist: m.groups.length ? m.groups.slice(0, 4).map(([g, n]) => ({ label: g, value: n })) : undefined, note: top?.topType ? "主要类型 " + top.topType[0] : undefined },
    { label: "环比上升最快", value: rising?.name ?? "—", delta: rising?.mom != null ? (rising.mom > 0 ? "+" : "") + rising.mom + "%" : "—", spark: rising?.monthly, sparkLabels: ml, note: "10 月较 9 月，≥10 条", accent: !!rising && (rising.mom ?? 0) > 0 },
  ];
  const selItem = m.items.find((x) => x.name === sel);
  const deptOf = (x: Item) => x.dept?.[0] ?? DEPT_BY_TYPE[x.topType?.[0] ?? ""] ?? "品质部";
  return (
    <>
      {header}
      <KpiCards items={kpis} />
      <div className="grid gap-5 xl:grid-cols-3">
        <BarListCard title={cfg.unit + "原声量排行"} items={m.items.map((x) => ({ label: x.name, value: x.n }))} metricLabel="原声条数" metric="value" format={(n) => n + " 条"} limit={10} />
        <div className="min-w-0 xl:col-span-2">
          {dim === "category" ? (
            <HeatmapChartCard title="品类 × 问题类型" rows={m.items.map((x) => ({ label: x.name, values: ["T1", "T2", "T3", "T4", "T5", "T6", "T7"].map((t) => x.types[t] ?? 0) }))} columns={["售前咨询", "物流与交付", "产品故障", "使用体验", "售后服务", "安全风险", "表扬与建议"]} headline={m.rowsN} delta={NaN} format={(n) => n + " 条"} />
          ) : (
            <HeatmapChartCard title={"品类 × " + cfg.unit + "（前 10）"} rows={m.heat} columns={m.topNames} headline={m.rowsN} delta={NaN} format={(n) => n + " 条"} />
          )}
        </div>
      </div>
      <AreaChartCard title={"TOP5 " + cfg.unit + "月度走势"} data={view.trend} series={view.top5.map((x, j) => ({ key: "s" + j, label: x.name, color: ["var(--color-slate-700)", "var(--color-slate-400)", "var(--color-orange-500)", "var(--color-orange-300)", "var(--color-slate-300)"][j], activeColor: ["var(--color-slate-800)", "var(--color-slate-500)", "var(--color-orange-600)", "var(--color-orange-400)", "var(--color-slate-400)"][j] }))} headline={view.top5.reduce((a, x) => a + x.n, 0)} delta={NaN} format={(n) => n + " 条"} />
      <Panel title={"问题 → 根因 → 改动建议"} desc="根因线索取 AI 归因依据或该组最集中的部件/品类；改动建议按环节与问题类型生成，供评审后纳入行动卡。点击一行查看原声">
        <Table aria-label="问题与建议" size="sm" onRowAction={(k) => setSel(String(k))}>
          <TableHeader>
            <TableColumn isRowHeader>{cfg.unit}</TableColumn><TableColumn>原声</TableColumn><TableColumn>问题类</TableColumn><TableColumn>环比</TableColumn><TableColumn>主要问题</TableColumn><TableColumn>根因线索</TableColumn><TableColumn>改动建议</TableColumn><TableColumn>责任部门</TableColumn>
          </TableHeader>
          <TableBody>
            {view.byProb.slice(0, 12).map((x) => {
              const cause = x.basis?.[0] ?? (dim === "parts" ? (x.topCat ? "主要涉及" + x.topCat[0] + "（" + x.topCat[1] + " 条）" : "—") : x.topPart ? "多涉及" + x.topPart[0] + "（" + x.topPart[1] + " 条）" : x.topCat ? "集中在" + x.topCat[0] : "—");
              return (
                <TableRow key={x.name} id={x.name}>
                  <TableCell><span className="flex items-center gap-1.5">{x.name}{x.safety > 0 && <Chip variant="caption" color="orange">安全 {x.safety}</Chip>}</span></TableCell>
                  <TableCell>{x.n}</TableCell>
                  <TableCell>{x.probN}</TableCell>
                  <TableCell>{x.mom == null ? "—" : (x.mom > 0 ? "+" : "") + x.mom + "%"}</TableCell>
                  <TableCell>{x.topType ? x.topType[0] : "—"}</TableCell>
                  <TableCell><span className="text-body-regular">{shortText(cause, 40)}</span></TableCell>
                  <TableCell><span className="text-body-regular">{suggestion(dim, x.name, x.topType?.[0], x.topCat?.[0], x.stage, x.topTag?.[0])}</span></TableCell>
                  <TableCell>{deptOf(x)}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Panel>
      <EvidenceDrawer open={!!selItem} onClose={() => setSel(null)} title={(selItem?.name ?? "") + " · 原声"} description={selItem ? "共 " + selItem.n + " 条，显示前 " + Math.min(20, selItem.n) + " 条" : ""} evidence={evidence ?? []} />
    </>
  );
}

export function CategoryPage() { return <QualityPage dim="category" />; }
export function ProductionPage() { return <QualityPage dim="production" />; }
export function PartsPage() { return <QualityPage dim="parts" />; }
export function FunctionPage() { return <QualityPage dim="function" />; }
