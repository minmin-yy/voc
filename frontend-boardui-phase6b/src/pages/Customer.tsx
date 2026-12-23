import { useState } from "react";
import { RiUserHeartLine, RiEmotionUnhappyLine, RiUserAddLine, RiRepeatLine } from "@remixicon/react";
import { HeatmapChartCard } from "@/components/application/charts/heatmap-chart-card";
import { Table, TableHeader, TableColumn, TableBody, TableRow, TableCell } from "@/components/base/table/table";
import { Chip } from "@/components/base/badges/chip";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { useApi, pct, shortText } from "@/lib/api";
import { boardPage, monthLabel } from "@/lib/dataset";

const DIMS: { key: string; label: string; order?: string[] }[] = [
  { key: "用户类型", label: "用户类型" },
  { key: "大区", label: "地域（大区）" },
  { key: "城市线级", label: "城市线级", order: ["一线", "新一线", "二线", "三线", "四线及以下"] },
  { key: "购买平台", label: "购买渠道" },
  { key: "购买价格带", label: "价格带", order: ["99-199", "199-299", "299-499"] },
  { key: "会员等级", label: "会员等级", order: ["非会员", "普通会员", "银卡", "金卡"] },
  { key: "年龄", label: "年龄段", order: ["18-24", "25-30", "31-40", "41-50", "50+"] },
  { key: "使用场景", label: "使用场景" },
];
const CROSS: { key: string; label: string }[] = [
  { key: "voc", label: "问题类型" },
  { key: "category_l3", label: "品类" },
  { key: "情绪维度", label: "情绪" },
];


type Distinct = { tag: string; n: number; share: number; overallShare: number; lift: number } | null;
type Group = { name: string; n: number; probN: number; negN: number; topCat: [string, number] | null; topType: [string, number] | null; topTag: [string, number] | null; topEmo: [string, number] | null; distinct: Distinct; sample: { id: number; text: string; source: string; category_l3?: string | null } | null; monthly: number[] };
type CustomerData = { total: number; probN: number; months: string[]; monthTotals: number[]; female: number; dims: Record<string, { groups: Group[]; heat: Record<string, { cols: string[]; rows: { label: string; values: number[] }[] }> }>; focus: { k: string; n: number; p: number }[]; overallTags: [string, number][] };

export function CustomerPage() {
  const { data: m, error } = useApi<CustomerData>("board-customer", () => boardPage<CustomerData>("customer"));
  const [dim, setDim] = useState("用户类型");
  const [cross, setCross] = useState("voc");
  const header = <PageHeader title="客户画像" desc="按人群交叉品类、问题类型与情绪，找出每类人群的主要痛点与改动建议" />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!m) return <>{header}<Loading /></>;
  const ut = m.dims["用户类型"].groups;
  const rate = (g?: Group) => (g ? pct(g.probN, g.n) : 0);
  const overall = pct(m.probN, m.total);
  const newc = ut.find((g) => g.name === "新客"), old = ut.find((g) => g.name === "复购老客");
  const ml = m.months.map(monthLabel);
  const kpis: Kpi[] = [
    { icon: RiUserHeartLine, label: "覆盖客户原声", value: m.total, unit: "条", delta: "近 6 个月", spark: m.monthTotals, sparkLabels: ml, note: "女性 " + pct(m.female, m.total) + "%" },
    { icon: RiEmotionUnhappyLine, label: "整体问题率", value: overall, unit: "%", delta: m.probN + " 条问题类", dist: ut.map((g) => ({ label: g.name, value: g.n })), note: "右：用户类型构成" },
    { icon: RiUserAddLine, label: "新客问题率", value: rate(newc), unit: "%", delta: (newc?.n ?? 0) + " 条", spark: newc?.monthly, sparkLabels: ml, note: newc?.topTag ? "主要痛点 " + newc.topTag[0] : undefined },
    { icon: RiRepeatLine, label: "复购老客问题率", value: rate(old), unit: "%", delta: (old?.n ?? 0) + " 条", spark: old?.monthly, sparkLabels: ml, note: old?.topTag ? "主要痛点 " + old.topTag[0] : undefined },
  ];
  const groups = m.dims[dim]?.groups ?? [];
  const heatData = m.dims[dim]?.heat[cross] ?? { cols: [], rows: [] };
  const cols = heatData.cols;
  const heat = heatData.rows;
  const sorted = [...groups].sort((a, b) => b.probN - a.probN);
  const dimLabel = DIMS.find((d) => d.key === dim)?.label ?? dim;
  const pill = (on: boolean) => "rounded-full border px-3 py-1 text-body-medium transition " + (on ? "border-accent-500 bg-accent-50 text-accent-700" : "border-border-button-default text-text-secondary hover:text-text-primary");
  const advice = (g: Group) => {
    if (!g.topTag) return "以咨询或好评为主，保持现有体验";
    const t = g.topType?.[0] ?? "";
    const who = t === "物流与交付" ? "仓储物流" : t === "售后服务" ? "客服中心" : t === "售前咨询" ? "电商运营" : "品质/研发";
    const base = "优先处理「" + g.topTag[0] + "」" + (g.topCat ? "（集中在" + g.topCat[0] + "）" : "");
    const diff = g.distinct && g.distinct.tag !== g.topTag[0] ? "；该人群「" + g.distinct.tag + "」占比是整体的 " + g.distinct.lift + " 倍，建议针对性改进" : "";
    return base + diff + "，由" + who + "跟进并回访该人群";
  };
  return (
    <>
      {header}
      <KpiCards items={kpis} />
      <Panel title="人群交叉分析" desc="选择人群维度和交叉维度；问题率 = 物流、故障、体验、售后、安全类原声 ÷ 该人群全部原声（本数据集中差评与问题类原声完全重合）" right={
        <div className="flex flex-wrap gap-1.5">{CROSS.map((c) => <button key={c.key} className={pill(cross === c.key)} onClick={() => setCross(c.key)}>× {c.label}</button>)}</div>
      }>
        <div className="flex flex-wrap gap-1.5">{DIMS.map((d) => <button key={d.key} className={pill(dim === d.key)} onClick={() => setDim(d.key)}>{d.label}</button>)}</div>
        <HeatmapChartCard title={dimLabel + " × " + (CROSS.find((c) => c.key === cross)?.label ?? "")} rows={heat} columns={cols} headline={m.total} delta={NaN} format={(n) => n + " 条"} />
      </Panel>
      <Panel title={dimLabel + "：主要痛点与改动建议"} desc="主要痛点取该人群问题类原声中最多的问题标签；「相对整体高出最多」= 该标签在此人群问题类原声中的占比 ÷ 在全部问题类原声中的占比（至少 3 条、倍数 > 1.15），用来区分各人群">
        <Table aria-label="人群痛点" size="sm">
          <TableHeader><TableColumn isRowHeader>{dimLabel}</TableColumn><TableColumn>原声</TableColumn><TableColumn>问题率</TableColumn><TableColumn>愤怒/恐惧占比</TableColumn><TableColumn>主要品类</TableColumn><TableColumn>主要问题类型</TableColumn><TableColumn>主要痛点</TableColumn><TableColumn>相对整体高出最多</TableColumn><TableColumn>主要情绪</TableColumn><TableColumn>改动建议</TableColumn></TableHeader>
          <TableBody>
            {sorted.map((g) => (
              <TableRow key={g.name} id={g.name}>
                <TableCell>{g.name}</TableCell>
                <TableCell>{g.n}</TableCell>
                <TableCell><span className={pct(g.probN, g.n) > overall ? "text-accent-600" : ""}>{pct(g.probN, g.n)}%</span></TableCell>
                <TableCell>{pct(g.negN, g.n)}%</TableCell>
                <TableCell>{g.topCat ? g.topCat[0] + "（" + g.topCat[1] + "）" : "—"}</TableCell>
                <TableCell>{g.topType ? g.topType[0] : "—"}</TableCell>
                <TableCell>{g.topTag ? g.topTag[0] + "（" + g.topTag[1] + "）" : "—"}</TableCell>
                <TableCell>{g.topEmo ? g.topEmo[0] : "—"}</TableCell>
                <TableCell>{g.distinct ? <span className="flex flex-col"><span className="text-body-medium text-accent-600">{g.distinct.tag} · {g.distinct.lift} 倍</span><span className="text-body-regular text-text-tertiary">该人群 {g.distinct.share}% / 整体 {g.distinct.overallShare}%（{g.distinct.n} 条）</span></span> : <span className="text-text-tertiary">无明显偏高</span>}</TableCell>
                <TableCell><span className="text-body-regular">{advice(g)}</span></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <div className="grid gap-3 md:grid-cols-3">
          {sorted.slice(0, 3).map((g) => g.sample && (
            <div key={g.name} className="flex flex-col gap-1 rounded-2xl bg-background-secondary-default p-3">
              <span className="text-body-medium text-text-primary">{g.name} · 典型原声</span>
              <span className="text-body-regular text-text-secondary">“{shortText(g.sample.text, 60)}”</span>
              <span className="text-body-regular text-text-tertiary">{g.sample.source} · {g.sample.category_l3 ?? ""}</span>
            </div>
          ))}
        </div>
      </Panel>
      <Panel title="问题集中人群" desc="用户类型 × 年龄段中问题类原声最多的 3 组">
        <div className="grid gap-3 md:grid-cols-3">
          {m.focus.map((g, i) => (
            <div key={g.k} className="flex items-center justify-between gap-2 rounded-2xl bg-background-secondary-default p-4">
              <span className="text-headline-semibold text-text-primary">{String(i + 1).padStart(2, "0")} {g.k}</span>
              <Chip variant="caption" color={i === 0 ? "orange" : "neutral"}>问题类 {g.p} / {g.n} 条</Chip>
            </div>
          ))}
        </div>
      </Panel>
    </>
  );
}
