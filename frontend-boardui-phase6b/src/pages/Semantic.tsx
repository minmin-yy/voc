import { useMemo } from "react";
import { RiQuestionAnswerLine, RiCalendarCheckLine, RiFocus3Line, RiAlertLine } from "@remixicon/react";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { RadarChartCard } from "@/components/application/charts/radar-chart-card";
import { AreaChartCard } from "@/components/application/charts/area-chart-card";
import { BarListCard } from "@/components/application/charts/bar-list-card";
import { Accordion, AccordionItem } from "@/components/base/accordion/accordion";
import { Chip } from "@/components/base/badges/chip";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { v1, useApi, shortText } from "@/lib/api";

type Theme = { theme: string; count: number; share_in_category: number; faq: string; script: string; samples: { id: number; text: string; platform: string }[] };
type Cat = { category_l3: string; count: number; share: number; top_theme: string; themes: Theme[] };
type PS = { consult_count: number; consult_share: number; month: string; month_consult: number; month_mom: number; top3_share: number; top3_themes: { theme: string; count: number }[]; top_barrier: { category_l3: string; theme: string; count: number; share_in_category: number }; top_themes: { theme: string; count: number; share: number }[]; theme_trend: Record<string, number[]>; trend_months: string[]; categories: Cat[] };
const TREND_COLORS: [string, string][] = [["var(--color-orange-400)", "var(--color-orange-500)"], ["var(--color-slate-400)", "var(--color-slate-500)"], ["var(--color-slate-600)", "var(--color-slate-700)"]];

export function SemanticPage() {
  const { data: d, error } = useApi("presales", () => v1<PS>("analysis/presales"));
  const m = useMemo(() => {
    if (!d) return null;
    const radar = d.top_themes.filter((t) => t.theme !== "其他咨询").slice(0, 8).map((t) => ({ label: t.theme, count: t.count }));
    const keys = Object.keys(d.theme_trend).sort((a, b) => d.theme_trend[b].reduce((x, y) => x + y, 0) - d.theme_trend[a].reduce((x, y) => x + y, 0));
    const area = d.trend_months.map((mo, i) => ({ label: Number(mo.slice(5)) + " 月", ...Object.fromEntries(keys.map((k) => [k, d.theme_trend[k][i] ?? 0])) }));
    const tabs = d.categories.slice(0, 5).map((c) => ({ id: c.category_l3, label: c.category_l3, items: c.themes.map((t) => ({ label: t.theme, value: t.count })) }));
    const faqs = d.categories.slice(0, 5).map((c) => ({ c, t: c.themes[0] })).filter((x) => x.t);
    return { radar, keys, area, tabs, faqs };
  }, [d]);
  const header = <PageHeader title="咨询与购买阻力" desc="售前咨询在问什么、卡在哪里，以及详情页与客服可以怎么接" />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!d || !m) return <>{header}<Loading /></>;
  const b = d.top_barrier;
  const trend = d.trend_months.map((_, i) => m.keys.reduce((a, k) => a + (d.theme_trend[k][i] ?? 0), 0));
  const tlab = d.trend_months.map((mo) => Number(mo.slice(5)) + " 月");
  const stats: Kpi[] = [
    { icon: RiQuestionAnswerLine, label: "售前咨询原声", value: d.consult_count, unit: "条", delta: d.consult_share + "%", lines: d.categories.slice(0, 3).map((c) => ({ label: c.category_l3, value: c.count + " 条" })), note: "占全部原声 · 右：咨询品类前三" },
    { icon: RiCalendarCheckLine, label: Number(d.month.slice(5)) + " 月咨询", value: d.month_consult, unit: "条", delta: "较上月 " + (d.month_mom > 0 ? "+" : "") + d.month_mom + "%", spark: trend, sparkLabels: tlab, note: "右：TOP 主题合计走势" },
    { icon: RiFocus3Line, label: "TOP3 主题集中度", value: d.top3_share, unit: "%", delta: "占咨询", lines: d.top3_themes.map((t) => ({ label: t.theme, value: t.count + " 条" })), note: "右：TOP3 主题" },
    { icon: RiAlertLine, label: "最大购买阻力", value: <span className="text-title-3-medium">{b.category_l3} · {b.theme}</span>, delta: b.count + " 条", dist: (d.categories.find((c) => c.category_l3 === b.category_l3)?.themes ?? []).slice(0, 4).map((t) => ({ label: t.theme, value: t.count })), note: "占该品类咨询 " + b.share_in_category + "%", accent: true },
  ];
  return (
    <>
      {header}
      <KpiCards items={stats} />
      <div className="grid gap-5 xl:grid-cols-5">
        <div className="min-w-0 xl:col-span-2">
          <RadarChartCard title="咨询主题分布" data={m.radar} series={[{ key: "count", label: "咨询量", color: "var(--color-orange-400)", activeColor: "var(--color-orange-500)" }]} headline={d.consult_count} delta={NaN} format={(n) => n + " 条"} />
        </div>
        <div className="min-w-0 xl:col-span-3">
          <AreaChartCard title="TOP3 主题月度走势" variant="overlap" data={m.area} series={m.keys.map((k, i) => ({ key: k, label: k, color: TREND_COLORS[i % 3][0], activeColor: TREND_COLORS[i % 3][1] }))} headline={m.keys.reduce((a, k) => a + d.theme_trend[k].reduce((x, y) => x + y, 0), 0)} delta={NaN} format={(n) => n + " 条"} />
        </div>
      </div>
      <div className="grid gap-5 xl:grid-cols-5">
        <div className="min-w-0 xl:col-span-2">
          <BarListCard title="各品类咨询主题" tabs={m.tabs} metricLabel="咨询条数" metric="value" format={(n) => n + " 条"} limit={6} />
        </div>
        <Panel className="xl:col-span-3" title="详情页与客服话术建议" desc="每个品类最高频的咨询主题，FAQ 与话术由系统根据原声生成">
          <Accordion defaultExpandedKeys={m.faqs.length ? [m.faqs[0].c.category_l3] : []}>
            {m.faqs.map(({ c, t }) => (
              <AccordionItem key={c.category_l3} id={c.category_l3} title={c.category_l3 + " · " + t.theme} description={t.count + " 条咨询 · 占该品类 " + t.share_in_category + "%"}>
                <div className="flex flex-col gap-3 text-body-regular">
                  <p className="text-text-primary"><Chip variant="caption" color="neutral">详情页</Chip> {t.faq}</p>
                  <p className="text-text-primary"><Chip variant="caption" color="neutral">客服话术</Chip> {t.script}</p>
                  {t.samples?.[0] && <p className="text-text-tertiary">典型原声（{t.samples[0].platform}）：“{shortText(t.samples[0].text, 60)}”</p>}
                </div>
              </AccordionItem>
            ))}
          </Accordion>
        </Panel>
      </div>
    </>
  );
}
