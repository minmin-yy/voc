import { useMemo } from "react";
import { RiMoneyCnyCircleLine, RiShoppingCart2Line, RiChat3Line, RiAlarmWarningLine, RiExternalLinkLine } from "@remixicon/react";
import { StatCards, type Stat } from "@/components/application/dashboard/stat-cards";
import { ComboChartCard } from "@/components/application/charts/combo-chart-card";
import { BarListCard } from "@/components/application/charts/bar-list-card";
import { Chip } from "@/components/base/badges/chip";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { getJson, useApi } from "@/lib/api";

type Win = { total: number; problem: number; problem_rate: number; negative: number; safety: number; leak: number; presale: number; aftersale: number; daily_avg: number; start: string; end: string };
type Day = { date: string; label: string; phase: string; gmv: number; gmv_wan: number; orders: number; voc: number | null; voc_problem: number | null; voc_safety: number | null };
type Cat = { category: string; gmv: number; gmv_wan: number; orders: number; share: number; voc_before: number; voc_during: number; problem_during: number; safety_during: number; safety_before: number };
type Plat = { platform: string; sales_platform: boolean; gmv: number | null; gmv_wan: number | null; orders: number | null; share: number | null; voc_before: number; voc_during: number; problem_rate_during: number };
type Src = { year: string; text: string; metric: string; date: string; source: string; url: string };
type Review = {
  available: boolean; reason?: string;
  campaign: { name: string; start: string; end: string; sale_start: string; voc_end: string };
  kpi: { gmv: number; orders: number; avg_order_value: number | null; sale_period_gmv: number; peak_day: string; peak_day_gmv: number; days: number };
  daily: Day[]; categories: Cat[]; platforms: Plat[];
  voc: { span_days: number; before: Win; during: Win; change: { total_pct: number | null; problem_pct: number | null }; issues: { issue: string; before: number; during: number }[]; total_rows: number };
  kettle: { leak_total: number; leak_before: number; leak_during: number; first_date: string | null; voc_total: number; gmv: number; evidence: { id: number; date: string; platform: string; text: string }[] };
  method: string[]; anchor: { text: string; source: string; url: string } | null; public_sources: Src[];
};

const yi = (n: number) => (n / 1e8).toFixed(2) + " 亿元";
const wan = (n: number) => (n / 1e4).toFixed(1) + " 万";
const md = (s: string) => s.slice(5).replace("-", "/");
const signed = (n: number | null) => (n === null ? "—" : (n > 0 ? "+" : "") + n + "%");
const SLATE = "var(--color-slate-400)";

function DemoTag() { return <Chip variant="caption" color="orange">演示数据</Chip>; }
function RealTag() { return <Chip variant="caption" color="neutral">原声实测</Chip>; }
function PublicTag() { return <Chip variant="caption" color="neutral">公开数据</Chip>; }

export function SalesReviewPage() {
  const { data, error } = useApi("sales-review", () => getJson<Review>("/api/metrics/sales-review"));
  const m = useMemo(() => {
    if (!data || !data.available) return null;
    const d = data;
    const overlap = d.daily.filter((x) => x.voc !== null);
    const cats = [...d.categories].sort((a, b) => (b.voc_during - b.voc_before) - (a.voc_during - a.voc_before));
    const riser = cats[0];
    const kettle = d.categories.find((c) => c.category === "电热水壶");
    return { d, overlap, riser, kettle };
  }, [data]);
  const header = <PageHeader title="销售与活动复盘" desc="2026 双11 大促：销售额走势、平台与品类结构，以及活动期间的原声变化" />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!data) return <>{header}<Loading /></>;
  if (!m) return <>{header}<Panel title="暂无销售数据"><p className="text-body-regular text-text-secondary">{data.reason ?? "销售演示数据尚未生成。"}</p></Panel></>;
  const { d, overlap, riser, kettle } = m;
  const b = d.voc.before, du = d.voc.during;
  const k = d.kettle;

  const stats: Stat[] = [
    { icon: RiMoneyCnyCircleLine, tone: "neutral", label: "活动期销售额（演示）", value: yi(d.kpi.gmv), delta: "演示数据", deltaColor: "neutral", caption: md(d.campaign.start) + "–" + md(d.campaign.end) + " · 演示" },
    { icon: RiShoppingCart2Line, tone: "neutral", label: "活动期订单量（演示）", value: wan(d.kpi.orders) + " 单", delta: "客单 " + (d.kpi.avg_order_value ?? "—") + " 元", deltaColor: "neutral", caption: "演示" },
    { icon: RiChat3Line, tone: "neutral", label: "开售后原声", value: du.total + " 条", delta: signed(d.voc.change.total_pct), deltaColor: "neutral", caption: "开售前 " + b.total + " 条" },
    { icon: RiAlarmWarningLine, tone: "orange", label: "电热水壶漏电原声", value: k.leak_total + " 条", delta: "安全风险", deltaColor: "neutral", caption: "窗口内 " + k.leak_before + " → " + k.leak_during + " 条" },
  ];

  return (
    <>
      {header}
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-border-button-default bg-background-primary-default px-4 py-3 text-body-regular text-text-secondary">
        <DemoTag />
        <span>销售额、订单量、分平台 / 分品类 / 分天明细均为<span className="text-text-primary">演示数据</span>，以小熊电器 2020 年官方双11 战报「全网销售额突破 3.18 亿元」为量级锚点，按演示数据集原声的品类与平台占比拆分；原声相关数字由库内 1000 条实时计算。</span>
      </div>
      <StatCards stats={stats} variant="footer" />

      <div className="grid gap-5 xl:grid-cols-5">
        <div className="min-w-0 xl:col-span-3">
          <ComboChartCard title="分天销售额（演示）与原声量"
            data={overlap.map((x) => ({ label: x.label, gmv: x.gmv_wan, voc: x.voc ?? 0, phase: x.phase }))}
            bar={{ key: "gmv", label: "销售额（演示，万元）", color: "var(--color-slate-300)", activeColor: "var(--color-slate-400)", format: (n) => n + " 万" }}
            line={{ key: "voc", label: "原声量（条）", color: "var(--color-orange-500)", activeColor: "var(--color-orange-600)", format: (n) => n + " 条" }}
            caption={(row) => (row ? String(row.phase) + " · 原声 " + row.voc + " 条" : md(d.campaign.start) + "–" + md(d.campaign.voc_end) + " · 万元")}
            headline={Math.round(overlap.reduce((a, x) => a + x.gmv_wan, 0) * 10) / 10} delta={NaN} />
        </div>
        <Panel className="xl:col-span-2" title={<span className="flex items-center gap-2">公开数据 <PublicTag /></span>} desc="小熊电器双11 公开可查的信息，逐条注明出处；2025、2026 年未检索到公开销售额">
          <ul className="flex flex-col gap-2.5">
            {d.public_sources.map((s) => (
              <li key={s.url + s.year} className="rounded-2xl bg-background-secondary-default px-4 py-3">
                <div className="flex items-center justify-between gap-2 text-body-medium text-text-primary"><span>{s.year} · {s.metric}</span><span className="shrink-0 whitespace-nowrap text-text-tertiary">{s.date}</span></div>
                <p className="mt-1 text-body-regular text-text-secondary">{s.text}</p>
                <a href={s.url} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 text-body-regular text-accent-600 hover:underline">{s.source}<RiExternalLinkLine className="size-4" /></a>
              </li>
            ))}
          </ul>
        </Panel>
      </div>

      <Panel title={<span className="flex items-center gap-2">活动全程分天销售额 <DemoTag /></span>} desc={md(d.campaign.start) + "–" + md(d.campaign.end) + " 共 " + d.kpi.days + " 天；原声数据截至 " + md(d.campaign.voc_end) + "，之后只展示演示销售额。峰值 " + md(d.kpi.peak_day) + "，" + wan(d.kpi.peak_day_gmv) + " 元"}>
        <div className="flex h-[180px] items-end gap-1.5">
          {d.daily.map((x) => {
            const max = Math.max(...d.daily.map((y) => y.gmv));
            const hot = x.date === d.kpi.peak_day || x.phase === "开售高峰";
            return (
              <div key={x.date} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1" title={x.label + " " + x.phase + " · " + x.gmv_wan + " 万元 · " + x.orders + " 单" + (x.voc !== null ? " · 原声 " + x.voc + " 条" : "")}>
                <div className="w-full rounded-t-md" style={{ height: (x.gmv / max) * 140 + "px", background: hot ? "var(--color-orange-400)" : "var(--color-slate-300)" }} />
                <span className="text-caption-1-regular text-text-tertiary">{["07", "11", "15", "20", "25", "31"].includes(x.label.slice(3)) || x.label === "11/11" || x.label === "11/05" ? x.label : ""}</span>
              </div>
            );
          })}
        </div>
        <div className="flex flex-wrap gap-4 text-body-regular text-text-secondary">
          <span className="flex items-center gap-1.5"><i className="inline-block size-3 rounded-sm" style={{ background: "var(--color-orange-400)" }} />开售高峰与双11 当天</span>
          <span className="flex items-center gap-1.5"><i className="inline-block size-3 rounded-sm" style={{ background: "var(--color-slate-300)" }} />其他日期</span>
          <span>节奏为示意：10/20 天猫正式开售、11/09 巅峰价、11/11 收官（公开节点），权重见下方生成逻辑</span>
        </div>
      </Panel>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title={<span className="flex items-center gap-2">分品类：演示销售额与原声变化</span>} desc={"原声为开售前 " + md(b.start) + "–" + md(b.end) + " 与开售后 " + md(du.start) + "–" + md(du.end) + " 的条数"}>
          <table className="w-full text-body-regular">
            <thead><tr className="text-left text-text-tertiary"><th className="py-2 font-medium">品类</th><th className="py-2 text-right font-medium">销售额（演示）</th><th className="py-2 text-right font-medium">占比</th><th className="py-2 text-right font-medium">原声 前 → 后</th><th className="py-2 text-right font-medium">安全 前 / 后</th></tr></thead>
            <tbody>
              {d.categories.map((c) => {
                const up = c.voc_during - c.voc_before;
                return (
                  <tr key={c.category} className="border-t border-separator-border text-text-primary">
                    <td className="py-2">{c.category}</td>
                    <td className="py-2 text-right">{c.gmv_wan.toFixed(1)} 万</td>
                    <td className="py-2 text-right text-text-secondary">{c.share}%</td>
                    <td className={"py-2 text-right " + (up >= 5 ? "text-accent-600 font-medium" : "")}>{c.voc_before} → {c.voc_during}</td>
                    <td className="py-2 text-right text-text-secondary">{c.safety_before + c.safety_during > 0 ? c.safety_before + " / " + c.safety_during : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Panel>
        <div className="flex min-w-0 flex-col gap-5">
          <BarListCard title="分平台演示销售额" items={d.platforms.filter((p) => p.sales_platform).map((p) => ({ label: p.platform + "（" + p.share + "%）", value: p.gmv_wan ?? 0 }))} metricLabel="万元" metric="value" format={(n) => n.toFixed(1) + " 万"} limit={6} color={SLATE} />
          <Panel title={<span className="flex items-center gap-2">分平台原声 <RealTag /></span>}>
            <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
              {d.platforms.map((p) => (
                <div key={p.platform} className="rounded-2xl bg-background-secondary-default px-3 py-2">
                  <div className="text-body-medium text-text-primary">{p.platform}</div>
                  <div className="text-body-regular text-text-secondary">原声 {p.voc_before} → {p.voc_during}</div>
                </div>
              ))}
            </div>
          </Panel>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-5">
        <Panel className="xl:col-span-3" title={<span className="flex items-center gap-2">活动期间原声与问题变化 <RealTag /></span>} desc={"开售前 " + d.voc.span_days + " 天与开售后至数据截止的 " + d.voc.span_days + " 天对比"}>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[
              ["原声总量", b.total, du.total],
              ["问题类原声", b.problem, du.problem],
              ["售前咨询", b.presale, du.presale],
              ["安全风险", b.safety, du.safety],
            ].map(([lab, x, y]) => (
              <div key={String(lab)} className="rounded-2xl bg-background-secondary-default p-4">
                <div className="text-body-regular text-text-tertiary">{lab}</div>
                <div className="mt-1 text-title-2-medium text-text-primary">{x} → {y}</div>
                <div className="text-body-regular text-text-secondary">条</div>
              </div>
            ))}
          </div>
          <table className="w-full text-body-regular">
            <thead><tr className="text-left text-text-tertiary"><th className="py-2 font-medium">开售后高频问题</th><th className="py-2 text-right font-medium">开售前</th><th className="py-2 text-right font-medium">开售后</th></tr></thead>
            <tbody>{d.voc.issues.slice(0, 6).map((i) => (
              <tr key={i.issue} className="border-t border-separator-border text-text-primary"><td className="py-2">{i.issue}</td><td className="py-2 text-right text-text-secondary">{i.before}</td><td className="py-2 text-right">{i.during}</td></tr>
            ))}</tbody>
          </table>
        </Panel>
        <Panel className="xl:col-span-2" title="复盘结论与行动建议" desc="由上方数据直接计算">
          <ul className="flex flex-col gap-3 text-body-regular text-text-primary">
            <li className="rounded-2xl bg-background-secondary-default p-4">开售后 {d.voc.span_days} 天原声 {du.total} 条，较开售前 {b.total} 条变化 {signed(d.voc.change.total_pct)}，总量基本持平；问题类原声占比 {b.problem_rate}% → {du.problem_rate}%。</li>
            {riser && <li className="rounded-2xl bg-background-secondary-default p-4">原声上升最多的品类是 <b className="text-accent-600">{riser.category}</b>（{riser.voc_before} → {riser.voc_during} 条），建议大促前优先检查该品类的详情页说明与售后响应。</li>}
            <li className="rounded-2xl bg-background-secondary-default p-4">电热水壶漏电类安全原声累计 <b className="text-accent-600">{k.leak_total} 条</b>{k.first_date ? "，最早出现在 " + md(k.first_date) : ""}；对比窗口内开售前 {k.leak_before} 条、开售后 {k.leak_during} 条。{kettle ? "电热水壶演示销售额 " + kettle.gmv_wan.toFixed(1) + " 万元。" : ""}公开资料无法验证安全问题对销售的影响，建议在大促前完成批次复核，并向来访用户统一安全口径。</li>
            <li className="rounded-2xl bg-background-secondary-default p-4">销售额为演示数据，接入店铺真实销售后，可计算每千单客诉率，并把品类原声变化与销量变化对应起来。</li>
          </ul>
        </Panel>
      </div>

      <Panel title={<span className="flex items-center gap-2">演示数据生成逻辑 <DemoTag /></span>}>
        <ol className="flex list-decimal flex-col gap-1.5 pl-5 text-body-regular text-text-secondary">
          {d.method.map((t) => <li key={t}>{t}</li>)}
        </ol>
      </Panel>
    </>
  );
}
