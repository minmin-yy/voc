import { useState } from "react";
import { RiChatVoiceLine, RiEmotionUnhappyLine, RiShieldFlashLine, RiCheckboxCircleLine, RiPrinterLine, RiArrowRightLine, RiAlarmWarningLine, RiSearchEyeLine, RiMapPin2Line, RiTaskLine, RiLineChartLine } from "@remixicon/react";
import { AreaChartCard } from "@/components/application/charts/area-chart-card";
import { HeatmapChartCard } from "@/components/application/charts/heatmap-chart-card";
import { RadarChartCard } from "@/components/application/charts/radar-chart-card";
import { BarListCard } from "@/components/application/charts/bar-list-card";
import { Table, TableHeader, TableColumn, TableBody, TableRow, TableCell } from "@/components/base/table/table";
import { Button } from "@/components/base/buttons/button";
import { Chip } from "@/components/base/badges/chip";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { KpiCards, DistBar, type Kpi } from "@/shared/KpiCards";
import { EvidenceDrawer } from "@/shared/EvidenceDrawer";
import { useApi, VOC, VOC_COLOR, VOC_ORDER, pct } from "@/lib/api";
import { boardPage, monthLabel } from "@/lib/dataset";

type CockpitData = {
  ck: any; ao: any; ac: { items: Card[] }; n: number; months: string[]; types: string[];
  monthly: any[]; weekly: any[]; monthTotals: number[]; monthSafe: number[];
  radar: { label: string; count: number }[]; heat: { label: string; values: number[] }[];
  evals: [string, number][]; emotions: [string, number][]; plats: [string, number][]; tags: [string, number][]; probN: number;
};

type Card = { id: number; title: string; priority: string; status: string; owner_dept: string; issue_key: string; baseline_count: number; risk_score: number; suggestions: string[] | string };
const sugList = (s: string[] | string) => { if (Array.isArray(s)) return s; try { return JSON.parse(s) as string[]; } catch { return []; } };
const EVAL_COLOR: Record<string, string> = { 差评: "var(--color-slate-600)", 疑问: "var(--color-orange-200)", 好评: "var(--color-orange-400)", 中评: "var(--color-slate-300)" };

export function CockpitPage() {
  const { data: m, error } = useApi<CockpitData>("board-cockpit", () => boardPage<CockpitData>("cockpit"));
  const [ev, setEv] = useState(false);
  const [gran, setGran] = useState<"month" | "week">("month");
  const header = (right?: React.ReactNode) => <PageHeader title="管理驾驶舱" desc="客诉总体态势 → 问题定位 → 改动建议与行动" right={right} />;
  if (error) return <>{header()}<ErrorBar error={error} /></>;
  if (!m) return <>{header()}<Loading /></>;
  const { ck, ao, ac } = m;
  const rows = { length: m.n };
  const alert = ck.alerts[0];
  const risk = ck.topRisks.find((r: any) => r.category_l3 === alert.category_l3 && r.issue === alert.issue && r.part === alert.part) ?? ck.topRisks[0];
  const card = ac.items.find((c) => c.issue_key === [alert.category_l3, alert.part, alert.issue].join("|")) ?? ac.items.find((c) => c.priority === "P0");
  const closed = ac.items.filter((c) => c.status === "已关闭").length;
  const cards = [...ac.items].sort((a, b) => a.priority.localeCompare(b.priority));
  const cardKeys = new Set(cards.map((c) => c.issue_key.split("|")[0] + "|" + c.issue_key.split("|").slice(-1)[0]));
  const extra = (ao.priorityActions as any[]).filter((p) => !cardKeys.has(p.category_l3 + "|" + p.title.split("·").slice(-1)[0].trim())).slice(0, 3);
  const mm = { ...m, ac, cards, extra };

  const k = ck.kpis;
  const ml = m.months.map(monthLabel);
  const kpis: Kpi[] = [
    { icon: RiChatVoiceLine, label: "10 月原声量", value: k.monthVolume, unit: "条", delta: (k.monthVolumeMom > 0 ? "+" : "") + k.monthVolumeMom + "% 环比", spark: m.monthTotals, sparkLabels: ml, note: "近 6 个月 " + rows.length + " 条" },
    { icon: RiEmotionUnhappyLine, label: "10 月负向占比", value: k.negativeShare, unit: "%", delta: "问题类 " + pct(m.probN, rows.length) + "%", dist: m.evals.map(([l, v]) => ({ label: l, value: v, color: EVAL_COLOR[l] })), note: "右：全部原声评价构成" },
    { icon: RiShieldFlashLine, label: "安全事件（近 6 个月）", value: k.safetyCountAll, unit: "条", delta: "10 月 " + k.safetyCount + " 条", spark: m.monthSafe, sparkLabels: ml, note: "规则词表判定", accent: true },
    { icon: RiCheckboxCircleLine, label: "行动卡闭环", value: closed + " / " + mm.ac.items.length, delta: k.actionCloseRate + "%", lines: mm.ac.items.map((c: Card) => ({ label: c.priority + " " + c.title.replace(/^小熊/, ""), value: c.status })), note: "已关闭 / 全部" },
  ];
  const steps = [
    { icon: RiSearchEyeLine, t: "发现", d: "安全规则命中「" + alert.issue + "」" + alert.count + " 条，环比 " + (risk?.mom ?? "—") },
    { icon: RiMapPin2Line, t: "定位", d: alert.category_l3 + " · " + alert.part + "，风险分 " + (risk?.risk_score ?? "—") + "，责任部门 " + (risk?.owner_dept ?? "—") },
    { icon: RiTaskLine, t: "行动", d: card ? "行动卡 #" + card.id + " · " + card.priority + " · " + card.status : "待生成行动卡" },
    { icon: RiLineChartLine, t: "验证", d: "跟踪同类原声周度变化；示例数据截至 10-31，整改后效果需新数据验证" },
  ];
  const series = m.types.map((t) => ({ key: t, label: VOC[t], color: VOC_COLOR[t][0], activeColor: VOC_COLOR[t][1] }));
  return (
    <>
      {header(<Button variant="secondary" size="small" leadingIcon={RiPrinterLine} onClick={() => window.print()}>导出报告</Button>)}
      <section className="relative overflow-hidden rounded-3xl border border-accent-200 bg-accent-50 p-4">
        <div className="absolute inset-y-0 start-0 w-1.5 bg-accent-500" />
        <div className="flex flex-wrap items-start justify-between gap-4 ps-2">
          <div className="flex min-w-0 flex-col gap-1">
            <div className="flex items-center gap-2"><RiAlarmWarningLine className="size-5 text-accent-600" /><span className="text-headline-semibold text-accent-700">P0 安全预警</span><Chip variant="caption" color="orange">{risk?.owner_dept ?? "品质部"}</Chip></div>
            <p className="text-title-3-semibold text-text-primary">{alert.category_l3} · {alert.part} · {alert.issue} {alert.count} 条（近 6 个月），环比 {risk?.mom}</p>
            <p className="text-body-regular text-text-secondary">典型原声：“{alert.sample}”</p>
          </div>
          <div className="flex shrink-0 gap-2">
            <Button variant="secondary" size="small" onClick={() => setEv(true)}>查看原声证据</Button>
            <Button variant="primary" size="small" trailingIcon={RiArrowRightLine} onClick={() => { location.hash = "#/actions"; }}>查看行动卡</Button>
          </div>
        </div>
        <ol className="mt-3 grid gap-3 ps-2 md:grid-cols-2 xl:grid-cols-4">
          {steps.map((s, i) => { const I = s.icon; return (
            <li key={s.t} className="flex items-start gap-3 rounded-2xl bg-background-primary-default p-3">
              <span className={"grid size-7 shrink-0 place-items-center rounded-full " + (i === 0 ? "bg-accent-500 text-text-white" : "bg-background-tertiary-default text-text-secondary")}><I className="size-4" /></span>
              <div className="flex min-w-0 flex-col"><span className="text-body-medium text-text-primary">{i + 1}. {s.t}</span><span className="text-body-regular text-text-secondary">{s.d}</span></div>
            </li>); })}
        </ol>
      </section>
      <KpiCards items={kpis} />
      <div className="grid gap-5 xl:grid-cols-3">
        <div className="relative min-w-0 xl:col-span-2">
          <div className="absolute end-4 top-4 z-10 flex rounded-full bg-background-secondary-default p-0.5">{(["month", "week"] as const).map((g) => <button key={g} onClick={() => setGran(g)} className={"rounded-full px-3 py-1 text-body-medium " + (gran === g ? "bg-background-primary-default text-text-primary shadow-xs" : "text-text-secondary")}>{g === "month" ? "月度" : "周度"}</button>)}</div>
          <AreaChartCard title={(gran === "month" ? "月度" : "周度") + "客诉趋势（按问题类型堆叠）"} variant="stacked" data={gran === "month" ? m.monthly : m.weekly} series={series} headline={rows.length} delta={NaN} format={(n) => n + " 条"}
/>
        </div>
        <RadarChartCard title="问题类型分布（T1–T7）" data={m.radar} series={[{ key: "count", label: "原声量", color: "var(--color-slate-500)", activeColor: "var(--color-slate-600)" }]} headline={rows.length} delta={NaN} format={(n) => n + " 条"} />
      </div>
      <div className="grid gap-5 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <HeatmapChartCard title="品类 × 问题类型" rows={m.heat} columns={VOC_ORDER.map((t) => VOC[t])} headline={rows.length} delta={NaN} format={(n) => n + " 条"} />
        </div>
        <Panel title="情绪与评价构成" desc="按 AI 打标的评价等级与情绪维度">
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-2"><span className="text-body-medium text-text-primary">评价等级</span><DistBar dist={m.evals.map(([l, v]) => ({ label: l + " " + v, value: v, color: EVAL_COLOR[l] }))} /></div>
            <ul className="flex flex-col gap-2">
              {m.emotions.map(([e, n], i) => (
                <li key={e} className="flex items-center gap-3 text-body-regular">
                  <span className="w-12 shrink-0 text-text-secondary">{e}</span>
                  <span className="h-2.5 flex-1 overflow-hidden rounded-full bg-background-secondary-default"><span className="block h-full rounded-full" style={{ width: pct(n, rows.length) + "%", background: e === "恐惧" ? "var(--color-orange-500)" : "var(--color-slate-" + [600, 500, 400, 300, 300][Math.min(i, 4)] + ")" }} /></span>
                  <span className="w-24 shrink-0 text-end tabular-nums text-text-primary">{n} 条 · {pct(n, rows.length)}%</span>
                </li>
              ))}
            </ul>
          </div>
        </Panel>
      </div>
      <div className="grid gap-5 xl:grid-cols-3">
        <BarListCard title="平台分布" items={m.plats.map(([p, n]) => ({ label: p, value: n }))} metricLabel="原声条数" metric="value" format={(n) => n + " 条"} limit={7} />
        <BarListCard title="TOP 问题标签（问题类原声）" items={m.tags.map(([t, n]) => ({ label: t, value: n }))} metricLabel="出现次数" metric="value" format={(n) => n + " 次"} limit={8} />
        <Panel title="风险问题 TOP5" desc="风险分 = 数量 × 严重度 × (1 + 增速)，安全类置顶">
          <ul className="flex flex-col gap-2">
            {ck.topRisks.map((r: any, i: number) => (
              <li key={i} className="flex items-center justify-between gap-2 rounded-xl bg-background-secondary-default px-3 py-2 text-body-regular">
                <span className="min-w-0 break-words text-text-primary">{r.category_l3} · {r.part} · {r.issue}</span>
                <span className="flex shrink-0 items-center gap-2 text-text-secondary"><span className="tabular-nums">{r.count} 条 · {r.mom}</span><Chip variant="caption" color={r.is_safety ? "orange" : "neutral"}>{r.is_safety ? "P0" : "关注"}</Chip></span>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
      <Panel title="改动建议" desc={"按优先级排列：行动卡给出具体改动建议；其余为系统研判的优先行动。判断依据：" + ao.judgement.summary}>
        <Table aria-label="改动建议" size="sm">
          <TableHeader><TableColumn isRowHeader>优先级</TableColumn><TableColumn>问题</TableColumn><TableColumn>改动建议</TableColumn><TableColumn>证据</TableColumn><TableColumn>责任部门</TableColumn><TableColumn>状态</TableColumn><TableColumn> </TableColumn></TableHeader>
          <TableBody>
            {mm.cards.map((c) => (
              <TableRow key={"c" + c.id} id={"c" + c.id}>
                <TableCell><Chip variant="caption" color={c.priority === "P0" ? "orange" : "neutral"}>{c.priority}</Chip></TableCell>
                <TableCell>{c.title}</TableCell>
                <TableCell><span className="text-body-regular">{sugList(c.suggestions).join("；") || "—"}</span></TableCell>
                <TableCell>{c.baseline_count} 条</TableCell>
                <TableCell>{c.owner_dept}</TableCell>
                <TableCell>{c.status}</TableCell>
                <TableCell><a href={"#/actions?id=" + c.id} className="text-body-medium text-text-secondary hover:text-text-primary">行动卡 →</a></TableCell>
              </TableRow>
            ))}
            {mm.extra.map((p: any, i: number) => (
              <TableRow key={"p" + i} id={"p" + i}>
                <TableCell><Chip variant="caption" color={p.priority === "P0" ? "orange" : "neutral"}>{p.priority}</Chip></TableCell>
                <TableCell>{p.title}</TableCell>
                <TableCell><span className="text-body-regular text-text-secondary">待建立行动卡并明确改动方案</span></TableCell>
                <TableCell>{p.summary}</TableCell>
                <TableCell>{p.owner}</TableCell>
                <TableCell>待确认</TableCell>
                <TableCell><a href="#/actions" className="text-body-medium text-text-secondary hover:text-text-primary">行动中心 →</a></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Panel>
      <EvidenceDrawer open={ev} onClose={() => setEv(false)} title={alert.category_l3 + " · " + alert.part + " · " + alert.issue} description={"安全规则命中的原声（共 " + alert.count + " 条）"} ids={alert.evidence_ids} />
    </>
  );
}
