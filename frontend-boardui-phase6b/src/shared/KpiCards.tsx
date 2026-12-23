import type { ComponentType, ReactNode } from "react";
import { cx } from "@/utils/cx";

type Icon = ComponentType<{ className?: string }>;
export type Dist = { label: string; value: number; color?: string };

export type Kpi = {
  icon?: Icon;
  label: string;
  value: ReactNode;
  unit?: string;
  /** 右侧变化量，如 "+3.2%"、"10 月 9 条" */
  delta?: string;
  deltaTone?: "accent" | "neutral";
  /** 趋势小图（按时间顺序） */
  spark?: number[];
  sparkLabels?: string[];
  /** 构成分布条 */
  dist?: Dist[];
  /** 补充条目，如前三名 */
  lines?: { label: string; value: string }[];
  note?: string;
  accent?: boolean;
};

const PALETTE = ["var(--color-slate-600)", "var(--color-slate-400)", "var(--color-slate-300)", "var(--color-slate-200)"];

export function Sparkline({ data, labels, accent, height = 40 }: { data: number[]; labels?: string[]; accent?: boolean; height?: number }) {
  if (!data.length) return null;
  const w = 160, h = height, pad = 4;
  const max = Math.max(...data, 1), min = Math.min(...data, 0);
  const x = (i: number) => pad + (i * (w - pad * 2)) / Math.max(1, data.length - 1);
  const y = (v: number) => h - pad - ((v - min) / Math.max(1, max - min)) * (h - pad * 2);
  const pts = data.map((v, i) => x(i) + "," + y(v)).join(" ");
  const stroke = accent ? "var(--color-orange-500)" : "var(--color-slate-500)";
  const last = data.length - 1;
  return (
    <svg viewBox={"0 0 " + w + " " + h} preserveAspectRatio="none" className="h-10 w-full" role="img" aria-label={"趋势：" + data.map((v, i) => (labels?.[i] ? labels[i] + " " : "") + v).join("，")}>
      <polygon points={pad + "," + (h - pad) + " " + pts + " " + x(last) + "," + (h - pad)} fill={stroke} opacity={0.1} />
      <polyline points={pts} fill="none" stroke={stroke} strokeWidth={1.8} vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(last)} cy={y(data[last])} r={3} fill={stroke} />
    </svg>
  );
}

export function DistBar({ dist }: { dist: Dist[] }) {
  const total = dist.reduce((a, d) => a + d.value, 0) || 1;
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex h-2.5 w-full gap-0.5 overflow-hidden rounded-full">
        {dist.map((d, i) => <span key={d.label} title={d.label + " " + d.value} style={{ width: (d.value / total) * 100 + "%", background: d.color ?? PALETTE[i % PALETTE.length] }} />)}
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-body-regular text-text-tertiary">
        {dist.slice(0, 4).map((d, i) => (
          <span key={d.label} className="inline-flex items-center gap-1 whitespace-nowrap">
            <span className="size-2 rounded-full" style={{ background: d.color ?? PALETTE[i % PALETTE.length] }} />
            {d.label} {Math.round((d.value / total) * 100)}%
          </span>
        ))}
      </div>
    </div>
  );
}

/** 紧凑统计卡：左侧指标，右侧趋势/前三名；构成条放在下方整行，减少留白且不挤压 */
export function KpiCards({ items, className }: { items: Kpi[]; className?: string }) {
  return (
    <div className={cx("grid gap-4 sm:grid-cols-2", items.length >= 4 ? "xl:grid-cols-4" : items.length === 3 ? "xl:grid-cols-3" : "", className)}>
      {items.map((k) => {
        const I = k.icon;
        const hasRight = !!k.spark;
        return (
          <div key={k.label} className={cx("flex min-w-0 flex-col gap-2 rounded-2xl border bg-background-primary-default px-4 py-3", k.accent ? "border-accent-200" : "border-border-button-default")}>
            <div className="flex items-center justify-between gap-2">
              <span className="flex min-w-0 items-center gap-1.5 text-body-regular text-text-secondary">
                {I && <I className={cx("size-4 shrink-0", k.accent ? "text-accent-600" : "text-foreground-icon-secondary")} />}
                <span className="min-w-0 break-words">{k.label}</span>
              </span>
              {k.delta && <span className={cx("shrink-0 rounded-full px-2 py-0.5 text-body-medium tabular-nums", k.deltaTone === "accent" || k.accent ? "bg-accent-50 text-accent-700" : "bg-background-secondary-default text-text-secondary")}>{k.delta}</span>}
            </div>
            <div className={cx("grid items-center gap-3", hasRight ? "grid-cols-[minmax(0,auto)_minmax(72px,1fr)]" : "grid-cols-1")}>
              <div className="flex min-w-0 flex-col">
                <span className={cx("text-title-1-medium tabular-nums", typeof k.value === "string" && k.value.length > 6 && "text-title-3-medium", k.accent ? "text-accent-600" : "text-text-primary")}>{k.value}{k.unit && <span className="ms-0.5 text-body-regular text-text-tertiary">{k.unit}</span>}</span>
                {k.note && <span className="text-body-regular text-text-tertiary">{k.note}</span>}
              </div>
              {hasRight && (
                <div className="flex min-w-0 flex-col justify-center gap-1">
                  {k.spark && <Sparkline data={k.spark} labels={k.sparkLabels} accent={k.accent} />}
                </div>
              )}
            </div>
            {k.lines && (
              <ul className="flex flex-col gap-0.5 border-t border-separator-border pt-1.5">
                {k.lines.slice(0, 3).map((l, i) => (
                  <li key={l.label} className="flex items-start justify-between gap-2 text-body-regular">
                    <span className="min-w-0 break-words text-text-secondary"><span className="me-1 text-text-tertiary">{i + 1}</span>{l.label}</span>
                    <span className="shrink-0 tabular-nums text-text-primary">{l.value}</span>
                  </li>
                ))}
              </ul>
            )}
            {k.dist && <DistBar dist={k.dist} />}
          </div>
        );
      })}
    </div>
  );
}
