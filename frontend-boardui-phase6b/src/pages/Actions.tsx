import { useEffect, useMemo, useState, type ReactNode } from "react";
import { RiAlarmWarningLine, RiSearchEyeLine, RiLightbulbLine, RiTeamLine, RiLineChartLine, RiTaskLine, RiCheckboxCircleLine, RiTimeLine, RiArrowRightSLine } from "@remixicon/react";
import { Table, TableHeader, TableColumn, TableBody, TableRow, TableCell } from "@/components/base/table/table";
import { Drawer, DrawerBody, DrawerHeader } from "@/components/base/drawer/drawer";
import { Button } from "@/components/base/buttons/button";
import { Chip } from "@/components/base/badges/chip";
import { PageHeader, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { getJson, useApi, shortText } from "@/lib/api";

type Monthly = { month: string; label: string; count: number };
type Ver = { split: string; before_label: string; after_label: string; before_count: number; after_count: number; before_monthly_avg: number; after_monthly_avg: number; change_pct: number | null; p_value: number | null; significant: boolean; verdict: string };
type Card = {
  id: number; title: string; priority: string; status: string; owner_dept: string; issue_key: string; baseline_count: number; risk_score: number;
  root_cause_hypothesis: string; suggestions: string[]; source: "stored" | "generated"; source_label: string; match_desc: string;
  negative_count: number; safety_count: number; monthly: Monthly[]; top_categories: { label: string; value: number }[]; top_platforms: { label: string; value: number }[];
  sla_days: number | null; owner_role: string; due_date: string | null; days_remaining: number | null; overdue: boolean; due_label: string;
  closed_date: string | null; handle_days: number | null; verification: Ver; status_is_demo: boolean;
};
type Detail = Card & { weeks: { label: string; count: number }[]; samples: { id: number; text: string; platform: string; category_l3: string; time: string | null; same_text_count: number; safety_rule_terms: string[] }[]; log: { date: string; text: string }[] };
type Center = {
  as_of: string; split: string; data_total: number;
  kpis: { total: number; stored: number; generated: number; by_status: Record<string, number>; closed_rate: number; verified_or_closed: number; avg_handle_days: number | null; closed_count: number; overdue: number; due_today: number; baseline_total: number; p0_open: number };
  funnel: { status: string; current: number; reached: number; rate: number }[];
  dept_dist: { dept: string; count: number; baseline: number; closed: number; by_status: Record<string, number> }[];
  priority_dist: { priority: string; count: number; baseline: number }[];
  items: Card[]; risk_formula: string; notes: { real: string; demo: string };
};

const FLOW = ["待确认", "处理中", "待验证", "已关闭"];
const STATUS_COLOR: Record<string, string> = { 待确认: "var(--color-orange-400)", 处理中: "var(--color-orange-200)", 待验证: "var(--color-slate-400)", 已关闭: "var(--color-slate-600)" };
const PRIO_COLOR: Record<string, string> = { P0: "var(--color-orange-500)", P1: "var(--color-orange-300)", P2: "var(--color-slate-400)" };

function PrioChip({ p }: { p: string }) {
  return <Chip variant="bold" color={p === "P0" ? "orange" : "neutral"}>{p}</Chip>;
}
function StatusChip({ s }: { s: string }) {
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-body-regular text-text-secondary"><i className="inline-block size-2.5 rounded-full" style={{ background: STATUS_COLOR[s] }} />{s}</span>;
}
function DemoNote({ children }: { children: ReactNode }) {
  return <span className="inline-flex items-center rounded-md bg-background-secondary-default px-1.5 py-0.5 text-body-regular text-text-tertiary">{children}</span>;
}

function MonthlyBars({ data, height = 120 }: { data: Monthly[]; height?: number }) {
  const max = Math.max(...data.map((d) => d.count), 1);
  return (
    <div className="flex items-end gap-2" style={{ height: height + 44 }}>
      {data.map((d) => {
        const after = d.month >= "2026-08";
        return (
          <div key={d.month} className="flex flex-1 flex-col items-center justify-end gap-1">
            <span className="text-body-regular tabular-nums text-text-secondary">{d.count}</span>
            <div className="w-full max-w-10 rounded-t-md" style={{ height: Math.max(3, (d.count / max) * height) + "px", background: after ? "var(--color-orange-400)" : "var(--color-slate-300)" }} />
            <span className="text-body-regular text-text-tertiary">{d.label}</span>
          </div>
        );
      })}
    </div>
  );
}

function VerifyBlock({ v, compact }: { v: Ver; compact?: boolean }) {
  const up = (v.change_pct ?? 0) > 0;
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-3 gap-2">
        <div className="flex flex-col rounded-2xl bg-background-secondary-default px-3 py-2"><span className="text-body-regular text-text-tertiary">前段 {v.before_label}</span><span className="text-title-3-semibold tabular-nums text-text-primary">{v.before_count} <span className="text-body-regular text-text-tertiary">条</span></span><span className="text-body-regular text-text-tertiary">月均 {v.before_monthly_avg}</span></div>
        <div className="flex flex-col rounded-2xl bg-accent-50 px-3 py-2"><span className="text-body-regular text-text-tertiary">后段 {v.after_label}</span><span className="text-title-3-semibold tabular-nums text-accent-700">{v.after_count} <span className="text-body-regular text-text-tertiary">条</span></span><span className="text-body-regular text-text-tertiary">月均 {v.after_monthly_avg}</span></div>
        <div className="flex flex-col rounded-2xl bg-background-secondary-default px-3 py-2"><span className="text-body-regular text-text-tertiary">月均变化</span><span className={"text-title-3-semibold tabular-nums " + (up ? "text-accent-700" : "text-text-primary")}>{v.change_pct == null ? "—" : (up ? "+" : "") + v.change_pct + "%"}</span><span className="text-body-regular text-text-tertiary">{v.p_value == null ? "" : "p=" + v.p_value + (v.significant ? " 显著" : " 不显著")}</span></div>
      </div>
      {!compact && <span className="text-body-regular text-text-secondary">{v.verdict}</span>}
    </div>
  );
}

function ActionDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  const [d, setD] = useState<Detail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { if (id == null) return; setD(null); setErr(null); getJson<Detail>("/api/actions/center/" + id).then(setD).catch((e) => setErr(String(e.message ?? e))); }, [id]);
  const steps = d ? [
    { i: RiAlarmWarningLine, t: "预警", c: "统计口径：" + d.match_desc + "。基线 " + d.baseline_count + " 条，其中负向 " + d.negative_count + " 条" + (d.safety_count ? "，安全相关 " + d.safety_count + " 条" : "") + "，风险分 " + d.risk_score },
    { i: RiSearchEyeLine, t: "根因假设", c: d.root_cause_hypothesis },
    { i: RiLightbulbLine, t: "改动建议", c: d.suggestions.length ? d.suggestions.join("；") : "暂无" },
    { i: RiTeamLine, t: "责任与时限", c: d.owner_dept + " · " + d.owner_role + "（演示）· " + d.priority + " · SLA " + (d.sla_days ?? "—") + " 天 · 截止 " + (d.due_date ?? "未设置") + "（演示）· " + d.due_label },
  ] : [];
  return (
    <Drawer isOpen={id != null} onOpenChange={(o) => !o && onClose()} placement="end" size="lg">
      <DrawerHeader title={d ? "行动卡 #" + d.id + " · " + d.title : "行动卡"} description="预警 → 根因 → 改动建议 → 责任部门 → 同类原声走势 → 效果验证" />
      <DrawerBody>
        {err ? <p className="text-body-regular text-text-error-primary">加载失败：{err}</p> : !d ? <p className="text-body-regular text-text-tertiary">正在加载…</p> : (
          <div className="flex flex-col gap-5">
            <div className="flex flex-wrap items-center gap-2">
              <PrioChip p={d.priority} />
              {FLOW.map((f, k) => <span key={f} className={"rounded-full px-3 py-1 text-body-medium " + (f === d.status ? "bg-accent-500 text-text-white" : FLOW.indexOf(d.status) > k ? "bg-background-tertiary-default text-text-primary" : "bg-background-secondary-default text-text-tertiary")}>{f}</span>)}
              <DemoNote>{d.source_label}{d.status_is_demo ? " · 状态为演示设定" : ""}</DemoNote>
            </div>
            <ol className="flex flex-col gap-3">
              {steps.map((s, k) => { const I = s.i; return (
                <li key={s.t} className="flex items-start gap-3">
                  <span className={"grid size-8 shrink-0 place-items-center rounded-full " + (k === 0 ? "bg-accent-500 text-text-white" : "bg-background-tertiary-default text-text-secondary")}><I className="size-4" /></span>
                  <div className="flex flex-col"><span className="text-body-medium text-text-primary">{s.t}</span><span className="text-body-regular text-text-secondary">{s.c}</span></div>
                </li>); })}
            </ol>
            {d.suggestions.length > 0 && (
              <ul className="flex flex-col gap-1.5 rounded-2xl bg-background-secondary-default p-3">
                {d.suggestions.map((s, i) => <li key={s} className="flex gap-2 text-body-regular text-text-secondary"><span className="text-accent-600">{i + 1}</span>{s}</li>)}
              </ul>
            )}
            <div className="flex flex-col gap-2">
              <div className="flex items-center gap-2"><RiLineChartLine className="size-4 text-text-secondary" /><span className="text-body-medium text-text-primary">同类原声月度走势</span></div>
              <MonthlyBars data={d.monthly} height={100} />
              <div className="flex flex-wrap gap-3 text-body-regular text-text-tertiary"><span className="flex items-center gap-1.5"><i className="inline-block size-3 rounded-sm" style={{ background: "var(--color-slate-300)" }} />前段 5–7 月</span><span className="flex items-center gap-1.5"><i className="inline-block size-3 rounded-sm" style={{ background: "var(--color-orange-400)" }} />后段 8–10 月</span></div>
            </div>
            <div className="flex flex-col gap-2">
              <span className="text-body-medium text-text-primary">效果验证（前后对比）</span>
              <VerifyBlock v={d.verification} />
              <span className="text-body-regular text-text-tertiary">按 2026-08-01 切分同类原声的真实发生量。演示数据截至 10-31，切分点不是真实整改上线日，结论用于观察趋势，接入整改后的新数据后才能判定整改效果。</span>
            </div>
            <div className="flex flex-col gap-2">
              <span className="text-body-medium text-text-primary">代表性原声（{d.samples.length} 条）</span>
              <ul className="flex flex-col gap-2">
                {d.samples.map((e) => (
                  <li key={e.id} className="flex flex-col gap-1 rounded-2xl bg-background-secondary-default p-3">
                    <span className="text-body-regular text-text-primary">“{e.text}”</span>
                    <span className="flex flex-wrap items-center gap-1.5 text-body-regular text-text-tertiary">原声 #{e.id} · {e.category_l3} · {e.platform} · {e.time}{e.same_text_count > 1 ? " · 相同表述 " + e.same_text_count + " 条" : ""}{(e.safety_rule_terms ?? []).map((t) => <Chip key={t} variant="bold" color="orange">命中 {t}</Chip>)}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="flex flex-col gap-2">
              <div className="flex items-center gap-2"><span className="text-body-medium text-text-primary">处理记录</span><DemoNote>演示数据</DemoNote></div>
              <ol className="flex flex-col gap-1.5">
                {d.log.map((l, i) => <li key={i} className="flex gap-3 text-body-regular"><span className="shrink-0 tabular-nums text-text-tertiary">{l.date}</span><span className="text-text-secondary">{l.text}</span></li>)}
              </ol>
            </div>
            <div className="grid grid-cols-2 gap-2 text-body-regular">
              <div className="rounded-2xl bg-background-secondary-default p-3"><div className="text-text-tertiary">涉及品类</div>{d.top_categories.map((c) => <div key={c.label} className="flex justify-between text-text-secondary"><span>{c.label}</span><span className="tabular-nums">{c.value} 条</span></div>)}</div>
              <div className="rounded-2xl bg-background-secondary-default p-3"><div className="text-text-tertiary">来源平台</div>{d.top_platforms.map((c) => <div key={c.label} className="flex justify-between text-text-secondary"><span>{c.label}</span><span className="tabular-nums">{c.value} 条</span></div>)}</div>
            </div>
          </div>
        )}
      </DrawerBody>
    </Drawer>
  );
}

function Seg({ label, value, on, onClick }: { label: string; value: string; on: boolean; onClick: () => void }) {
  return <button type="button" onClick={onClick} aria-pressed={on} className={"rounded-full border px-3 py-1 text-body-medium transition " + (on ? "border-accent-300 bg-accent-50 text-accent-700" : "border-border-button-default bg-background-primary-default text-text-secondary hover:bg-background-secondary-default")}>{label}{value ? "" : ""}</button>;
}

export function ActionsPage() {
  const { data, error } = useApi("actions-center", () => getJson<Center>("/api/actions/center"));
  const [open, setOpen] = useState<number | null>(null);
  const [fp, setFp] = useState("全部");
  const [fd, setFd] = useState("全部");
  const [fs, setFs] = useState("全部");
  useEffect(() => { const q = new URLSearchParams(location.hash.split("?")[1] ?? ""); const id = Number(q.get("id")); if (id) setOpen(id); }, []);
  const items = data?.items ?? [];
  const shown = useMemo(() => items.filter((c) => (fp === "全部" || c.priority === fp) && (fd === "全部" || c.owner_dept === fd) && (fs === "全部" || c.status === fs)), [items, fp, fd, fs]);
  const header = <PageHeader title="行动中心" desc="风险自动生成行动卡，转成改动建议，派发到责任部门并跟踪到关闭" />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!data) return <>{header}<Loading /></>;
  const k = data.kpis;
  const p0 = items.find((c) => c.priority === "P0");
  const depts = data.dept_dist.map((d) => d.dept);
  const kpis: Kpi[] = [
    { icon: RiTaskLine, label: "行动卡总数", value: k.total, unit: "张", note: "库内 " + k.stored + " 张 · 按标签生成 " + k.generated + " 张", dist: FLOW.map((f) => ({ label: f, value: k.by_status[f] ?? 0, color: STATUS_COLOR[f] })) },
    { icon: RiAlarmWarningLine, label: "待确认", value: k.by_status["待确认"] ?? 0, unit: "张", accent: true, note: "处理中 " + (k.by_status["处理中"] ?? 0) + " · 待验证 " + (k.by_status["待验证"] ?? 0), lines: [{ label: "未关闭 P0", value: k.p0_open + " 张" }, { label: "覆盖基线原声", value: k.baseline_total + " 条" }] },
    { icon: RiCheckboxCircleLine, label: "闭环率", value: k.closed_rate, unit: "%", note: "已关闭 " + k.closed_count + " / " + k.total + " 张", lines: [{ label: "已进入验证或关闭", value: k.verified_or_closed + " 张" }, { label: "已关闭", value: k.closed_count + " 张" }] },
    { icon: RiTimeLine, label: "平均处理时长", value: k.avg_handle_days ?? "—", unit: "天", note: "已关闭卡：生成到关闭（演示日期）", lines: [{ label: "超期未关闭", value: k.overdue + " 张" }, { label: "今日到期", value: k.due_today + " 张" }] },
  ];
  const verifyCards = items.filter((c) => c.status === "待验证" || c.status === "已关闭");
  const maxDept = Math.max(...data.dept_dist.map((d) => d.count), 1);
  return (
    <>
      {header}
      <KpiCards items={kpis} />
      {p0 && (
        <section className="relative overflow-hidden rounded-3xl border border-accent-200 bg-accent-50 p-5">
          <div className="absolute inset-y-0 start-0 w-1.5 bg-accent-500" />
          <div className="flex flex-wrap items-center justify-between gap-3 ps-2">
            <div className="flex min-w-0 flex-col gap-1"><span className="text-headline-semibold text-accent-700">P0 · {p0.status}</span><span className="text-title-3-semibold text-text-primary">{p0.title}</span><span className="text-body-regular text-text-secondary">{shortText(p0.root_cause_hypothesis, 80)}</span></div>
            <Button variant="primary" size="small" onClick={() => setOpen(p0.id)}>查看处理过程</Button>
          </div>
        </section>
      )}

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel title="状态流转" desc="到达各阶段的行动卡数（含已进入后续阶段）" className="xl:col-span-1">
          <ol className="flex flex-col gap-3">
            {data.funnel.map((f, i) => (
              <li key={f.status} className="flex flex-col gap-1">
                <div className="flex items-center justify-between text-body-regular"><span className="flex items-center gap-1 text-text-secondary">{f.status}{i < 3 && <RiArrowRightSLine className="size-4 text-text-tertiary" />}</span><span className="tabular-nums text-text-primary">当前 {f.current} 张 · 到达 {f.reached} 张（{f.rate}%）</span></div>
                <div className="h-3 w-full overflow-hidden rounded-full bg-background-secondary-default"><div className="h-full rounded-full" style={{ width: Math.max(2, f.rate) + "%", background: STATUS_COLOR[f.status] }} /></div>
              </li>
            ))}
          </ol>
          <div className="mt-auto grid grid-cols-2 gap-2 text-body-regular">
            <div className="rounded-2xl bg-background-secondary-default px-3 py-2"><div className="text-text-tertiary">超期未关闭</div><div className="text-title-3-semibold tabular-nums text-accent-700">{k.overdue} 张</div></div>
            <div className="rounded-2xl bg-background-secondary-default px-3 py-2"><div className="text-text-tertiary">演示统计日</div><div className="text-title-3-semibold tabular-nums text-text-primary">{data.as_of.slice(5).replace("-", "/")}</div></div>
          </div>
        </Panel>
        <Panel title="按责任部门分布" desc="各部门行动卡数，按状态拆分；右侧为覆盖的基线原声数">
          <ul className="flex flex-col gap-3">
            {data.dept_dist.map((d) => (
              <li key={d.dept} className="flex flex-col gap-1">
                <div className="flex items-center justify-between text-body-regular"><span className="text-text-secondary">{d.dept}</span><span className="tabular-nums text-text-primary">{d.count} 张 · 基线 {d.baseline} 条</span></div>
                <div className="flex h-3 gap-0.5 overflow-hidden rounded-full bg-background-secondary-default" style={{ width: (d.count / maxDept) * 100 + "%" }}>
                  {FLOW.map((s) => d.by_status[s] ? <span key={s} title={s + " " + d.by_status[s]} style={{ flex: d.by_status[s], background: STATUS_COLOR[s] }} /> : null)}
                </div>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-x-3 gap-y-1 text-body-regular text-text-tertiary">{FLOW.map((s) => <span key={s} className="flex items-center gap-1.5"><i className="inline-block size-2.5 rounded-full" style={{ background: STATUS_COLOR[s] }} />{s}</span>)}</div>
        </Panel>
        <Panel title="按优先级分布" desc="行动卡数与覆盖的基线原声数">
          <ul className="flex flex-col gap-3">
            {data.priority_dist.map((p) => (
              <li key={p.priority} className="flex items-center gap-3">
                <span className="w-8"><PrioChip p={p.priority} /></span>
                <div className="h-3 flex-1 overflow-hidden rounded-full bg-background-secondary-default"><div className="h-full rounded-full" style={{ width: (p.count / Math.max(1, k.total)) * 100 + "%", background: PRIO_COLOR[p.priority] }} /></div>
                <span className="w-32 shrink-0 text-end text-body-regular tabular-nums text-text-secondary">{p.count} 张 · {p.baseline} 条</span>
              </li>
            ))}
          </ul>
          <div className="mt-auto flex flex-col gap-1 rounded-2xl bg-background-secondary-default p-3 text-body-regular text-text-secondary">
            <span className="text-body-medium text-text-primary">口径说明</span>
            <span>{data.risk_formula}。</span>
            <span>{data.notes.real}</span>
            <span>{data.notes.demo}</span>
          </div>
        </Panel>
      </div>

      <Panel title="效果验证" desc="待验证 / 已关闭行动卡：同类原声前段（5–7 月）与后段（8–10 月）对比，按真实原声时间切分计算">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {verifyCards.map((c) => (
            <button key={c.id} type="button" onClick={() => setOpen(c.id)} className="flex flex-col gap-2 rounded-2xl border border-border-button-default bg-background-primary-default p-3 text-start hover:bg-background-secondary-default">
              <div className="flex items-center justify-between gap-2"><span className="flex items-center gap-1.5"><PrioChip p={c.priority} /><StatusChip s={c.status} /></span><span className="text-body-regular text-text-tertiary">#{c.id}</span></div>
              <span className="text-body-medium text-text-primary">{c.title}</span>
              <VerifyBlock v={c.verification} compact />
              <span className="text-body-regular text-text-secondary">{c.verification.verdict}</span>
            </button>
          ))}
        </div>
      </Panel>

      <Panel title="行动卡列表" desc="点击任意一行查看预警 → 根因 → 改动建议 → 责任部门 → 同类原声走势与代表性原声" right={<span className="text-body-regular text-text-tertiary">显示 {shown.length} / {items.length} 张</span>}>
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2"><span className="w-14 text-body-regular text-text-tertiary">优先级</span>{["全部", "P0", "P1", "P2"].map((x) => <Seg key={x} label={x} value="" on={fp === x} onClick={() => setFp(x)} />)}</div>
          <div className="flex flex-wrap items-center gap-2"><span className="w-14 text-body-regular text-text-tertiary">部门</span>{["全部", ...depts].map((x) => <Seg key={x} label={x} value="" on={fd === x} onClick={() => setFd(x)} />)}</div>
          <div className="flex flex-wrap items-center gap-2"><span className="w-14 text-body-regular text-text-tertiary">状态</span>{["全部", ...FLOW].map((x) => <Seg key={x} label={x} value="" on={fs === x} onClick={() => setFs(x)} />)}</div>
        </div>
        <Table aria-label="行动卡" size="sm" onRowAction={(key) => setOpen(Number(key))}>
          <TableHeader><TableColumn isRowHeader>行动卡</TableColumn><TableColumn>优先级</TableColumn><TableColumn>基线原声</TableColumn><TableColumn>风险分</TableColumn><TableColumn>责任部门 / 负责人</TableColumn><TableColumn>截止 / SLA</TableColumn><TableColumn>状态</TableColumn></TableHeader>
          <TableBody>
            {shown.map((c) => (
              <TableRow key={c.id} id={c.id}>
                <TableCell><span className="flex flex-col"><span className="text-body-medium text-text-primary">#{c.id} {c.title}</span><span className="text-body-regular text-text-tertiary">{c.issue_key.split("|").join(" · ")} · {c.source_label}</span></span></TableCell>
                <TableCell><PrioChip p={c.priority} /></TableCell>
                <TableCell><span className="tabular-nums">{c.baseline_count}</span></TableCell>
                <TableCell><span className="tabular-nums">{c.risk_score}</span></TableCell>
                <TableCell><span className="flex flex-col"><span>{c.owner_dept}</span><span className="text-body-regular text-text-tertiary">{c.owner_role}（演示）</span></span></TableCell>
                <TableCell><span className="flex flex-col"><span className="tabular-nums">{c.due_date ? c.due_date.slice(5).replace("-", "/") : "—"} · SLA {c.sla_days ?? "—"} 天</span><span className={"text-body-regular " + (c.overdue ? "text-accent-700" : "text-text-tertiary")}>{c.due_label}</span></span></TableCell>
                <TableCell><StatusChip s={c.status} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {shown.length === 0 && <p className="py-6 text-center text-body-regular text-text-tertiary">没有符合筛选条件的行动卡</p>}
      </Panel>
      <ActionDrawer id={open} onClose={() => setOpen(null)} />
    </>
  );
}
