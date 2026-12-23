import { useMemo } from "react";
import { RiStore2Line, RiEmotionUnhappyLine, RiLiveLine, RiChat3Line } from "@remixicon/react";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { RadialChartCard } from "@/components/application/charts/radial-chart-card";
import { HeatmapChartCard } from "@/components/application/charts/heatmap-chart-card";
import { BarListCard } from "@/components/application/charts/bar-list-card";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { useApi, pct } from "@/lib/api";
import { boardPage } from "@/lib/dataset";

type Cnt = { label: string; n: number; prob: number };
type BD = { total: number; platforms: Plat[]; promos: string[]; heat: { label: string; values: number[] }[]; platRate: Cnt[]; promoRate: Cnt[]; months: string[]; monthLive: number[] };

const SL: [string, string][] = [["var(--color-slate-700)", "var(--color-slate-800)"], ["var(--color-slate-600)", "var(--color-slate-700)"], ["var(--color-slate-500)", "var(--color-slate-600)"], ["var(--color-slate-400)", "var(--color-slate-500)"], ["var(--color-slate-300)", "var(--color-slate-400)"], ["var(--color-slate-200)", "var(--color-slate-300)"]];
type Plat = { platform: string; negative: number; share: number; total: number };

export function BrandPage() {
  const { data, error } = useApi<BD>("board-brand", () => boardPage<BD>("brand"));
  const m = useMemo(() => {
    if (!data) return null;
    const rate = (x: Cnt) => pct(x.prob, x.n);
    const plats = [...data.platforms].sort((a, b) => b.share - a.share);
    const promos = data.promos;
    const heat = data.heat;
    const platRate = data.platRate.map((s) => ({ label: s.label, n: s.n, rate: rate(s) }));
    const promoRate = data.promoRate.map((s) => ({ label: s.label, n: s.n, rate: rate(s) }));
    const live = promoRate.find((p) => p.label === "直播间专享");
    const daily = promoRate.find((p) => p.label === "日常价");
    const worstPromo = [...promoRate].sort((a, b) => b.rate - a.rate)[0];
    let cell = { p: "", pr: "", n: 0 };
    heat.forEach((r) => r.values.forEach((v, j) => { if (v > cell.n) cell = { p: r.label, pr: promos[j], n: v }; }));
    return { months: data.months, monthLive: data.monthLive, total: data.total, plats, promos, heat, platRate, promoRate, live, daily, worstPromo, cell };
  }, [data]);
  const header = <PageHeader title="渠道与营销" desc="不同平台、促销方式和触点上的客户反馈差异" />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!m) return <>{header}<Loading /></>;
  const top = m.plats[0];
  const months = m.months;
  const mlab = months.map((mo) => Number(mo.slice(5)) + " 月");
  const stats: Kpi[] = [
    { icon: RiStore2Line, label: "覆盖渠道", value: m.plats.length, unit: "个", delta: m.total + " 条原声", lines: [...m.platRate].sort((a, b) => b.n - a.n).slice(0, 3).map((p) => ({ label: p.label, value: p.n + " 条" })), note: "电商平台 + 自有客服 · 右：前三" },
    { icon: RiEmotionUnhappyLine, label: "负向占比最高", value: top.platform, delta: top.share + "%", dist: m.plats.slice(0, 4).map((p) => ({ label: p.platform, value: p.negative })), note: "负向 " + top.negative + " / " + top.total + " 条", accent: true },
    { icon: RiLiveLine, label: "直播间专享问题率", value: m.live?.rate ?? 0, unit: "%", delta: "日常价 " + (m.daily?.rate ?? 0) + "%", spark: m.monthLive, sparkLabels: mlab, note: (m.live?.n ?? 0) + " 条原声 · 右：月度" },
    { icon: RiChat3Line, label: "问题率最高促销", value: m.worstPromo.label, delta: m.worstPromo.rate + "%", lines: [...m.promoRate].sort((a, b) => b.rate - a.rate).slice(0, 3).map((p) => ({ label: p.label, value: p.rate + "%" })), note: m.worstPromo.n + " 条原声 · 右：问题率前三" },
  ];
  return (
    <>
      {header}
      <KpiCards items={stats} />
      <div className="grid gap-5 xl:grid-cols-5">
        <div className="min-w-0 xl:col-span-2">
          <RadialChartCard title="各平台负向占比" data={m.plats.map((p, i) => ({ label: p.platform, value: p.share, color: i === 0 ? "var(--color-orange-400)" : SL[Math.min(i - 1, SL.length - 1)][0], activeColor: i === 0 ? "var(--color-orange-500)" : SL[Math.min(i - 1, SL.length - 1)][1] }))} max={100} tiles headline={top.share} delta={NaN} format={(n) => n + "%"} centerCaption={"最高 · " + top.platform} />
        </div>
        <div className="min-w-0 xl:col-span-3">
          <HeatmapChartCard title="平台 × 促销类型（问题类原声）" rows={m.heat} columns={m.promos} headline={m.heat.reduce((a, r) => a + r.values.reduce((x, y) => x + y, 0), 0)} delta={NaN} format={(n) => n + " 条"} />
        </div>
      </div>
      <div className="grid gap-5 xl:grid-cols-5">
        <div className="min-w-0 xl:col-span-2">
          <BarListCard title="促销与平台问题率" tabs={[{ id: "promo", label: "促销问题率", items: m.promoRate.map((t) => ({ label: t.label + "（" + t.n + " 条）", value: t.rate })).sort((a, b) => b.value - a.value) }, { id: "plat", label: "平台问题率", items: m.platRate.map((t) => ({ label: t.label + "（" + t.n + " 条）", value: t.rate })).sort((a, b) => b.value - a.value) }]} metricLabel="问题率" metric="value" format={(n) => n + "%"} limit={6} />
        </div>
        <Panel className="xl:col-span-3" title="渠道洞察" desc={<>由上方数据直接计算；销售额、活动复盘等经营数据见 <a href="#/sales" className="text-accent-600 underline underline-offset-2">销售与活动复盘</a> 页</>}>
          <ul className="flex flex-col gap-3 text-body-regular text-text-primary">
            <li className="rounded-2xl bg-background-secondary-default p-4"><b className="text-accent-600">{top.platform}</b> 负向占比 {top.share}%，在 {m.plats.length} 个渠道中最高，最低为 {m.plats[m.plats.length - 1].platform}（{m.plats[m.plats.length - 1].share}%）。</li>
            <li className="rounded-2xl bg-background-secondary-default p-4">直播间专享订单问题率 {m.live?.rate ?? 0}%，日常价 {m.daily?.rate ?? 0}%，直播话术与详情页承诺需要一致。</li>
            <li className="rounded-2xl bg-background-secondary-default p-4">问题类原声最集中的组合是 {m.cell.p} × {m.cell.pr}（{m.cell.n} 条），适合作为优先排查入口。</li>
          </ul>
        </Panel>
      </div>
    </>
  );
}
