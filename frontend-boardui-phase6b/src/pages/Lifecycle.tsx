import { useMemo } from "react";
import { RiQuestionAnswerLine, RiBox3Line, RiAlarmWarningLine, RiTimerLine } from "@remixicon/react";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { StageBarsCard } from "@/components/application/charts/stage-bars-card";
import { SankeyChartCard } from "@/components/application/charts/sankey-chart-card";
import { AreaChartCard } from "@/components/application/charts/area-chart-card";
import { Chip } from "@/components/base/badges/chip";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { useApi, VOC, VOC_ORDER, VOC_COLOR, RAMP, pct, shortText } from "@/lib/api";
import { boardPage } from "@/lib/dataset";

type LStage = { s: string; n: number; probN: number; issue: [string, number] | null; type: [string, number] | null; sample: { text: string } | null; types: Record<string, number>; monthly: number[] };
type LC = { order: string[]; months: string[]; stages: LStage[]; total: number };

const GROUPS = [
  { key: "pre", label: "售前", stages: ["售前咨询"] },
  { key: "early", label: "开箱期（≤30 天）", stages: ["签收 7 天内", "使用 7–30 天"] },
  { key: "mid", label: "使用期（1–12 个月）", stages: ["使用 1–3 个月", "使用 3–12 个月"] },
  { key: "late", label: "长期（1 年以上）", stages: ["使用 1 年以上"] },
];
const short = (s: string) => s.replace(/^使用 /, "").replace("签收 7 天内", "签收 7 天");
const ramp = (i: number) => RAMP[Math.min(i, RAMP.length - 1)];

export function LifecyclePage() {
  const { data, error } = useApi<LC>("board-lifecycle", () => boardPage<LC>("lifecycle"));
  const m = useMemo(() => {
    if (!data) return null;
    const st = new Map(data.stages.map((x) => [x.s, x]));
    const order = data.order;
    const total = data.total;
    const count = (s: string) => st.get(s)?.n ?? 0;
    const probCount = (s: string) => st.get(s)?.probN ?? 0;
    const peak = order.filter((s) => s !== "售前咨询").sort((a, b) => probCount(b) - probCount(a))[0];
    const sname = (s: string) => (s === "售前咨询" ? "售前阶段" : short(s));
    const links: { source: string; target: string; value: number }[] = [];
    order.forEach((s) => VOC_ORDER.forEach((t) => { const v = st.get(s)?.types[t] ?? 0; if (v > 0) links.push({ source: sname(s), target: VOC[t], value: v }); }));
    const targets = VOC_ORDER.filter((t) => links.some((l) => l.target === VOC[t]));
    const nodes = [...order.map((s, i) => ({ name: sname(s), color: ramp(i)[0], activeColor: ramp(i)[1] })), ...targets.map((t) => ({ name: VOC[t], color: VOC_COLOR[t][0], activeColor: VOC_COLOR[t][1] }))];
    const months = data.months;
    const area = months.map((mo, i) => ({ label: Number(mo.slice(5)) + " 月", ...Object.fromEntries(GROUPS.map((g) => [g.key, g.stages.reduce((a, s) => a + (st.get(s)?.monthly[i] ?? 0), 0)])) }));
    const insights = order.map((s) => { const x = st.get(s); return { s, n: x?.n ?? 0, probN: x?.probN ?? 0, issue: x?.issue ?? undefined, type: x?.type ?? undefined, sample: x?.sample ?? undefined }; });
    const mser = (ss: string[]) => months.map((_, i) => ss.reduce((a, s) => a + (st.get(s)?.monthly[i] ?? 0), 0));
    const mlab = months.map((mo) => Number(mo.slice(5)) + " 月");
    const early = count("签收 7 天内") + count("使用 7–30 天");
    const earlyProb = probCount("签收 7 天内") + probCount("使用 7–30 天");
    return { total, count, probCount, order, peak, nodes, links, area, insights, early, earlyProb, mser, mlab, st };
  }, [data]);
  const header = <PageHeader title="生命周期" desc="从咨询、开箱到长期使用，问题在哪个阶段出现、流向哪类诉求" />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!m) return <>{header}<Loading /></>;
  const peakTypes = VOC_ORDER.map((t) => ({ label: VOC[t], value: (m.st.get(m.peak)?.types[t] ?? 0) })).filter((x) => x.value > 0).sort((a, b) => b.value - a.value).slice(0, 4);
  const stats: Kpi[] = [
    { icon: RiQuestionAnswerLine, label: "售前咨询占比", value: pct(m.count("售前咨询"), m.total), unit: "%", delta: m.count("售前咨询") + " 条", spark: m.mser(["售前咨询"]), sparkLabels: m.mlab, note: "购买前的疑问与顾虑" },
    { icon: RiBox3Line, label: "开箱期原声（≤30 天）", value: m.early, unit: "条", delta: "问题类 " + m.earlyProb, spark: m.mser(["签收 7 天内", "使用 7–30 天"]), sparkLabels: m.mlab, note: "签收后 30 天" },
    { icon: RiAlarmWarningLine, label: "问题高发阶段", value: short(m.peak), delta: "问题类 " + m.probCount(m.peak) + " 条", dist: peakTypes, note: "售后各阶段 · 右：类型构成", accent: true },
    { icon: RiTimerLine, label: "长期使用反馈", value: m.count("使用 1 年以上"), unit: "条", delta: pct(m.count("使用 1 年以上"), m.total) + "%", spark: m.mser(["使用 1 年以上"]), sparkLabels: m.mlab, note: "使用 1 年以上" },
  ];
  return (
    <>
      {header}
      <KpiCards items={stats} />
      <div className="grid gap-5 xl:grid-cols-3">
        <StageBarsCard title="各阶段原声量（占全部比例）" stages={m.order.map((s, i) => ({ label: short(s), value: m.count(s), color: s === m.peak ? "var(--color-orange-400)" : ramp(i)[0], activeColor: s === m.peak ? "var(--color-orange-500)" : ramp(i)[1] }))} headline={m.total} delta={NaN} format={(n) => n + " 条"} />
        <div className="min-w-0 xl:col-span-2">
          <SankeyChartCard title="阶段 → 原声类型流向" nodes={m.nodes} links={m.links} headline={m.total} delta={NaN} axisLabels={["生命周期阶段", "原声类型"]} format={(n) => n + " 条"} />
        </div>
      </div>
      <AreaChartCard title="各阶段原声月度走势" variant="stacked" data={m.area} series={GROUPS.map((g, i) => ({ key: g.key, label: g.label, color: ["var(--color-orange-200)", "var(--color-orange-400)", "var(--color-slate-400)", "var(--color-slate-600)"][i], activeColor: ["var(--color-orange-300)", "var(--color-orange-500)", "var(--color-slate-500)", "var(--color-slate-700)"][i] }))} headline={m.total} delta={NaN} format={(n) => n + " 条"} tiles />
      <Panel title="阶段洞察" desc="高频问题只统计问题类原声（物流、故障、体验、售后、安全），典型原声取自同一问题标签">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {m.insights.map((x) => (
            <div key={x.s} className="flex flex-col gap-2 rounded-2xl bg-background-secondary-default p-4">
              <div className="flex items-center justify-between"><span className="text-headline-semibold text-text-primary">{x.s}</span><span className="text-body-medium text-text-secondary">{x.n} 条 · 问题类 {x.probN}</span></div>
              <div className="flex flex-wrap gap-1.5">
                {x.type && <Chip variant="caption" color="neutral">主要类型 · {x.type[0]}</Chip>}
                {x.issue ? <Chip variant="caption" color={x.s === m.peak ? "orange" : "neutral"}>高频问题 · {x.issue[0]}（{x.issue[1]}）</Chip> : <Chip variant="caption" color="neutral">以咨询/表扬为主</Chip>}
              </div>
              {x.sample && <span className="text-body-regular text-text-tertiary">“{shortText(x.sample.text, 44)}”</span>}
            </div>
          ))}
        </div>
      </Panel>
    </>
  );
}
