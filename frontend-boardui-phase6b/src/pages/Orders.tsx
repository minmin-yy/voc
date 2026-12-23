import { useMemo } from "react";
import { RiShoppingBag3Line, RiPriceTag3Line, RiShieldCheckLine, RiGiftLine } from "@remixicon/react";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { ComboChartCard } from "@/components/application/charts/combo-chart-card";
import { RadialChartCard } from "@/components/application/charts/radial-chart-card";
import { BarListCard } from "@/components/application/charts/bar-list-card";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { useApi, RAMP, pct } from "@/lib/api";
import { boardPage } from "@/lib/dataset";

type Cnt = { label: string; n: number; prob: number };
type OD = { total: number; prob: number; months: string[]; promo: Cnt[]; warranty: Cnt[]; gift: Cnt[]; priceBand: Cnt[]; tabs: Record<string, Cnt[]>; monthProb: number[]; monthPromo: number[] };

const DUR = ["未购买", "0-7天", "7–30 天", "1–3 个月", "3–12 个月", "1 年以上"];

export function OrdersPage() {
  const { data, error } = useApi<OD>("board-orders", () => boardPage<OD>("orders"));
  const m = useMemo(() => {
    if (!data) return null;
    const total = data.total;
    const rate = (x: Cnt) => pct(x.prob, x.n);
    const promo = data.promo.map((s) => ({ label: s.label, volume: s.n, rate: rate(s) }));
    const daily = promo.find((p) => p.label === "日常价");
    const worst = [...promo].sort((a, b) => b.rate - a.rate)[0];
    const warranty = data.warranty.map((w) => ({ label: w.label, ids: { length: w.n } }));
    const giftC = data.gift.find((s) => s.label === "是");
    const gift = giftC ? { ids: { length: giftC.n } } : undefined;
    const tab = (label: string, order?: string[]) => ({ id: label, label, items: (data.tabs[label] ?? []).map((s) => ({ label: s.label, value: s.n })).sort((a, b) => order ? order.indexOf(a.label) - order.indexOf(b.label) : b.value - a.value) });
    const months = data.months;
    const mlab = months.map((mo) => Number(mo.slice(5)) + " 月");
    return { mlab, total, prob: data.prob, promo, daily, worst, warranty, gift, giftRate: giftC ? rate(giftC) : 0, promoShare: pct(total - (daily?.volume ?? 0), total), tabs: [tab("购买价格带"), tab("购买平台"), tab("购买到投诉时长", DUR), tab("投诉季节")], monthProb: data.monthProb, monthPromo: data.monthPromo, priceBand: data.priceBand };
  }, [data]);
  const header = <PageHeader title="订单交易" desc="价格、促销、保修与购买时长如何影响客户反馈" />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!m) return <>{header}<Loading /></>;
  const inW = m.warranty.find((w) => w.label === "在保")?.ids.length ?? 0;
  const stats: Kpi[] = [
    { icon: RiShoppingBag3Line, label: "问题类原声", value: m.prob, unit: "条", delta: pct(m.prob, m.total) + "%", spark: m.monthProb, sparkLabels: m.mlab, note: "占全部 " + m.total + " 条" },
    { icon: RiPriceTag3Line, label: "促销期原声占比", value: m.promoShare, unit: "%", delta: "非日常价", spark: m.monthPromo, sparkLabels: m.mlab, note: "促销订单 · 右：月度走势" },
    { icon: RiShieldCheckLine, label: "在保期原声", value: inW, unit: "条", delta: pct(inW, m.total) + "%", dist: m.warranty.map((w) => ({ label: w.label, value: w.ids.length })), note: "可走保修流程 · 右：保修状态" },
    { icon: RiGiftLine, label: "赠品相关原声", value: m.gift?.ids.length ?? 0, unit: "条", delta: "问题率 " + m.giftRate + "%", lines: m.priceBand.map((s) => ({ label: s.label + " 元", value: s.n + " 条" })).sort((a, b) => parseInt(b.value) - parseInt(a.value)).slice(0, 3), note: "是否赠品 = 是 · 右：价格带" },
  ];
  return (
    <>
      {header}
      <KpiCards items={stats} />
      <div className="grid gap-5 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <ComboChartCard title="促销类型：原声量与问题率" data={m.promo}
            bar={{ key: "volume", label: "原声量", color: "var(--color-slate-300)", activeColor: "var(--color-slate-400)", format: (n) => n + " 条" }}
            line={{ key: "rate", label: "问题率", color: "var(--color-orange-500)", activeColor: "var(--color-orange-600)", format: (n) => n + "%", axisFormat: (n) => n + "%" }}
            headlineFrom="bar" caption={(row) => (row ? row.label + " · 问题率 " + row.rate + "%" : "全部促销类型 · 原声量")} headline={m.total} delta={NaN} />
        </div>
        <RadialChartCard title="保修状态分布" data={m.warranty.map((w, i) => ({ label: w.label, value: w.ids.length, color: RAMP[Math.min(i * 2, RAMP.length - 1)][0], activeColor: RAMP[Math.min(i * 2, RAMP.length - 1)][1] }))} headline={m.total} delta={NaN} format={(n) => n + " 条"} centerCaption="全部原声" tiles />
      </div>
      <div className="grid gap-5 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <BarListCard title="交易维度分布" tabs={m.tabs} metricLabel="原声条数" metric="value" format={(n) => n + " 条"} limit={6} />
        </div>
        <Panel title="交易洞察" desc="由上方数据直接计算">
          <ul className="flex flex-col gap-3 text-body-regular text-text-primary">
            <li className="rounded-2xl bg-background-secondary-default p-4">问题率最高的促销类型是 <b className="text-accent-600">{m.worst.label}</b>（{m.worst.rate}%），日常价为 {m.daily?.rate ?? "—"}%。</li>
            <li className="rounded-2xl bg-background-secondary-default p-4">{m.promoShare}% 的原声发生在促销订单上，促销页的承诺与实际体验需要对齐。</li>
            <li className="rounded-2xl bg-background-secondary-default p-4">赠品相关原声 {m.gift?.ids.length ?? 0} 条，问题率 {m.giftRate}%。</li>
          </ul>
        </Panel>
      </div>
    </>
  );
}
