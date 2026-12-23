import { useEffect, useState } from "react";
import { Chip } from "@/components/base/badges/chip";
import { Table, TableHeader, TableColumn, TableBody, TableRow, TableCell } from "@/components/base/table/table";
import { PageHeader, Panel } from "@/shell/AppShell";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { getJson } from "@/lib/api";
import { boardPage } from "@/lib/dataset";

type Check = { name: string; url: string; ok: boolean | null; ms: number | null; detail: string };

const CHECKS: { name: string; url: string; describe: (d: any) => string }[] = [
  { name: "服务健康", url: "/api/health", describe: (d) => "数据库 " + (d?.database ?? "—") },
  { name: "原声库", url: "/api/reviews?page_size=1", describe: (d) => "共 " + (d?.total ?? "—") + " 条" },
  { name: "管理驾驶舱接口", url: "/api/v1/dashboard/cockpit", describe: () => "看板汇总" },
  { name: "行动总览接口", url: "/api/v1/analysis/action-overview", describe: () => "平台、热力图与优先行动" },
  { name: "行动卡接口", url: "/api/actions", describe: (d) => (Array.isArray(d) ? d.length : d?.items?.length ?? d?.actions?.length ?? "—") + " 张行动卡" },
  { name: "AI 助手状态", url: "/api/agent/status", describe: (d) => (d?.configured ? "已配置 " + (d?.model ?? "") : "未配置") },
];

export function StatusPage() {
  const [checks, setChecks] = useState<Check[]>(CHECKS.map((c) => ({ name: c.name, url: c.url, ok: null, ms: null, detail: "" })));
  const [agent, setAgent] = useState<any>(null);
  const [ds, setDs] = useState<{ total: number; analyzed: number; types: [string, number][]; range: string } | null>(null);
  const [at, setAt] = useState("");
  useEffect(() => {
    let alive = true;
    Promise.all(CHECKS.map(async (c, i) => {
      const t0 = performance.now();
      try {
        const d = await getJson<any>(c.url);
        if (c.url === "/api/agent/status" && alive) setAgent(d);
        return { ...CHECKS[i], ok: true, ms: Math.round(performance.now() - t0), detail: c.describe(d) } as Check;
      } catch (e: any) {
        return { ...CHECKS[i], ok: false, ms: Math.round(performance.now() - t0), detail: String(e?.message ?? e) } as Check;
      }
    })).then((r) => { if (alive) { setChecks(r); setAt(new Date().toLocaleString("zh-CN", { hour12: false })); } });
    boardPage<{ total: number; analyzed: number; types: [string, number][]; range: string }>("status").then((d) => {
      if (!alive) return;
      setDs(d);
    }).catch(() => {});
    return () => { alive = false; };
  }, []);
  const done = checks.filter((c) => c.ok !== null);
  const okN = checks.filter((c) => c.ok).length;
  const avg = done.length ? Math.round(done.reduce((a, c) => a + (c.ms ?? 0), 0) / done.length) : 0;
  const kpis: Kpi[] = [
    { label: "接口可用", value: done.length ? okN + " / " + checks.length : "检测中", delta: done.length === checks.length ? (okN === checks.length ? "全部正常" : "存在异常") : undefined, lines: checks.slice(0, 3).map((c) => ({ label: c.name, value: c.ok == null ? "…" : c.ok ? "正常" : "异常" })) },
    { label: "接口平均响应", value: done.length ? avg : "—", unit: done.length ? "ms" : undefined, lines: [...done].sort((a, b) => (b.ms ?? 0) - (a.ms ?? 0)).slice(0, 3).map((c) => ({ label: c.name, value: c.ms + " ms" })), note: "浏览器实测 · 右：最慢前三" },
    { label: "原声库", value: ds?.total ?? "—", unit: ds ? "条" : undefined, delta: ds ? "已打标 " + ds.analyzed : undefined, dist: ds?.types.slice(0, 4).map(([l, v]) => ({ label: l, value: v })), note: ds?.range },
    { label: "AI 助手", value: agent ? (agent.configured ? "已配置" : "未配置") : "—", delta: agent?.model, lines: agent ? [{ label: "模式", value: agent.mode ?? "—" }, { label: "工具", value: (agent.tools?.length ?? 0) + " 个" }] : undefined, note: agent?.source },
  ];
  return (
    <>
      <PageHeader title="系统状态" desc="数据接口、原声库与 AI 助手的实时健康检查" demo={false} />
      <KpiCards items={kpis} />
      <Panel title="接口检查" desc={"由当前浏览器直接请求各接口并计时" + (at ? " · 检查时间 " + at : "")}>
        <Table aria-label="接口检查" size="sm">
          <TableHeader><TableColumn isRowHeader>检查项</TableColumn><TableColumn>接口</TableColumn><TableColumn>状态</TableColumn><TableColumn>响应时间</TableColumn><TableColumn>说明</TableColumn></TableHeader>
          <TableBody>
            {checks.map((c) => (
              <TableRow key={c.url} id={c.url}>
                <TableCell>{c.name}</TableCell>
                <TableCell><code className="text-body-regular">{c.url}</code></TableCell>
                <TableCell><Chip variant="caption" color={c.ok === false ? "orange" : "neutral"}>{c.ok == null ? "检测中" : c.ok ? "正常" : "异常"}</Chip></TableCell>
                <TableCell>{c.ms == null ? "—" : c.ms + " ms"}</TableCell>
                <TableCell>{c.detail}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Panel>
    </>
  );
}
