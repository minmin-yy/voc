import { useEffect, useMemo, useRef, useState } from "react";
import { RiPlugLine, RiDatabase2Line, RiCalendarCheckLine, RiSparkling2Line, RiAddLine, RiRefreshLine, RiSettings3Line, RiFileList3Line, RiDownload2Line, RiCheckLine, RiErrorWarningLine } from "@remixicon/react";
import { KpiCards, type Kpi } from "@/shared/KpiCards";
import { AgentProgress } from "@/components/application/agent-progress/agent-progress";
import { FileUpload } from "@/components/base/file-upload/file-upload";
import { Table, TableHeader, TableColumn, TableBody, TableRow, TableCell } from "@/components/base/table/table";
import { Button } from "@/components/base/buttons/button";
import { Chip } from "@/components/base/badges/chip";
import { Input } from "@/components/base/input/input";
import { Drawer, DrawerBody, DrawerHeader } from "@/components/base/drawer/drawer";
import { PageHeader, DemoChip, Panel, Loading, ErrorBar } from "@/shell/AppShell";
import { getJson, useApi } from "@/lib/api";
import { boardPage } from "@/lib/dataset";

// 接入方式依据见 PLAN.md「数据源调研」。演示环境未连接任何真实平台：连接状态、同步过程均为演示回放；库内条数来自演示数据集真实统计。
type Ch = { t: string; how: string };
type Src = { key: string; name: string; mark: string; method: string; db: string[]; ch: Ch[]; note?: string };
const SOURCES: Src[] = [
  { key: "taobao", name: "淘宝开放平台（淘宝/天猫）", mark: "淘", method: "店铺授权 · 淘宝开放平台", db: ["天猫", "淘宝"], ch: [{ t: "商品评价", how: "开放平台接口" }, { t: "客服会话", how: "文件导入/服务商" }, { t: "退货原因", how: "文件导入" }], note: "评价接口可取近 180 天" },
  { key: "jd", name: "京东", mark: "京", method: "店铺授权 · 京东宙斯开放平台", db: ["京东"], ch: [{ t: "商品评价", how: "开放平台（权限待核实）" }, { t: "咚咚客服", how: "文件导入/服务商" }] },
  { key: "douyin", name: "抖音电商", mark: "抖", method: "店铺授权 · 抖店开放平台", db: ["抖音"], ch: [{ t: "商品评价", how: "开放平台接口" }, { t: "飞鸽客服", how: "文件导入/服务商" }] },
  { key: "pdd", name: "拼多多", mark: "拼", method: "第三方数据服务商 / 文件导入", db: ["拼多多"], ch: [{ t: "商品评价", how: "服务商" }, { t: "客服会话", how: "文件导入" }] },
  { key: "call", name: "自有客服系统", mark: "服", method: "Webhook / 工单系统 API", db: ["企业客服电话"], ch: [{ t: "通话记录", how: "Webhook" }, { t: "工单登记", how: "工单 API" }] },
  { key: "xhs", name: "小红书", mark: "红", method: "文件导入 / 第三方服务商", db: ["小红书"], ch: [{ t: "笔记评论", how: "文件导入/服务商" }] },
];

const FIELD_MAP = [
  { src: "原声内容 / 客户原文", dst: "原声文本", rule: "清洗换行与空白，手机号/订单号脱敏" },
  { src: "原声ID", dst: "去重键", rule: "同一原声ID重复出现只保留一条" },
  { src: "原声日期", dst: "原声时间", rule: "统一为北京时间" },
  { src: "渠道 / 购买平台", dst: "购买平台", rule: "缺失时记为「未提供」" },
  { src: "商品ID / 商品标题", dst: "品类三级 + SKU", rule: "匹配商品主数据，未匹配按标题识别" },
  { src: "原声类型", dst: "触点", rule: "评价→S2 · 客服→S1 · 退货→S3 · 咨询→S4" },
];

type Data = { total: number; ck: any; byPlat: Record<string, number>; octByPlat: Record<string, number>; months: string[]; monthly: number[]; types: [string, number][] };

async function load(): Promise<Data> {
  return boardPage<Data>("sources");
}

const sum = (m: Record<string, number>, keys: string[]) => keys.reduce((a, k) => a + (m[k] ?? 0), 0);

type ImportRes = { imported: number; total: number; skipped_dup: number; pii_masked: number; catalog_matched?: number; errors?: { row: number; error: string }[]; analysis_job_id?: string | null; quality?: { category_recognized_rate?: number; deduplicated?: number; read?: number } };
type Job = { status: string; total: number; processed: number; analyzed: number; failed: number; progress_pct: number };

function ImportPanel() {
  const [phase, setPhase] = useState<"idle" | "up" | "done" | "err">("idle");
  const [fname, setFname] = useState("");
  const [res, setRes] = useState<ImportRes | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [err, setErr] = useState("");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => clearInterval(timer.current), []);
  const upload = async (file: File) => {
    setFname(file.name); setPhase("up"); setRes(null); setJob(null); setErr("");
    const fd = new FormData();
    fd.append("file", file); fd.append("mask_pii", "true"); fd.append("auto_analyze", "true");
    try {
      const r = await fetch("/api/dataset/import", { method: "POST", body: fd });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || "导入失败（HTTP " + r.status + "）");
      setRes(j); setPhase("done");
      if (j.analysis_job_id) {
        const poll = async () => {
          try {
            const s = await getJson<Job>("/api/analysis/jobs/" + j.analysis_job_id);
            setJob(s);
            if (s.status === "completed" || s.status === "failed") clearInterval(timer.current);
          } catch { clearInterval(timer.current); }
        };
        poll(); timer.current = window.setInterval(poll, 1500);
      }
    } catch (e) { setErr(String((e as Error).message ?? e)); setPhase("err"); }
  };
  const tile = (label: string, value: string, hl = false) => (
    <div className="flex flex-col gap-0.5 rounded-xl bg-background-secondary-default p-3">
      <span className="text-caption-1-regular text-text-tertiary">{label}</span>
      <span className={"text-title-3-semibold " + (hl ? "text-accent-600" : "text-text-primary")}>{value}</span>
    </div>
  );
  return (
    <div className="flex flex-col gap-4">
      <FileUpload allowedExtensions={["xlsx", "xls", "csv"]} maxBytes={20 * 1024 * 1024} onUploadComplete={upload} />
      <div className="flex flex-wrap items-center gap-2">
        <Chip variant="caption" color="neutral">按原声ID去重</Chip>
        <Chip variant="caption" color="neutral">手机号/订单号脱敏</Chip>
        <Chip variant="caption" color="neutral">导入后自动 AI 打标</Chip>
        <a href="/app/demo-import.csv" download className="ms-auto inline-flex items-center gap-1 text-body-medium text-text-secondary hover:text-text-primary"><RiDownload2Line className="size-4" />下载示例文件</a>
      </div>
      {phase === "up" && <p className="text-body-regular text-text-secondary">正在上传并清洗「{fname}」…</p>}
      {phase === "err" && <p className="flex items-center gap-1.5 text-body-regular text-text-primary"><RiErrorWarningLine className="size-4 text-accent-600" />{err}</p>}
      {res && (
        <div className="flex flex-col gap-3 rounded-2xl border border-border-button-default p-4">
          <div className="flex items-center justify-between gap-2"><span className="text-headline-semibold text-text-primary">「{fname}」导入结果</span><Chip variant="caption" color="neutral">已写入演示数据库</Chip></div>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            {tile("读取行数", String(res.quality?.read ?? res.total))}
            {tile("成功导入", String(res.imported), true)}
            {tile("重复跳过", String(res.skipped_dup))}
            {tile("脱敏处理", String(res.pii_masked))}
          </div>
          {!!res.errors?.length && <ul className="flex flex-col gap-1 text-body-regular text-text-secondary">{res.errors.slice(0, 5).map((e) => <li key={e.row}>第 {e.row} 行：{e.error}</li>)}</ul>}
          {job && (
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between text-body-regular"><span className="text-text-secondary">AI 自动打标</span><span className="text-text-primary">{job.status === "completed" ? <span className="inline-flex items-center gap-1"><RiCheckLine className="size-4 text-accent-600" />完成 {job.analyzed}/{job.total}</span> : job.status === "failed" ? "失败" : job.processed + "/" + job.total}</span></div>
              <div className="h-2 overflow-hidden rounded-full bg-background-tertiary-default"><div className="h-full rounded-full bg-accent-500 transition-all" style={{ width: (job.status === "completed" ? 100 : job.progress_pct) + "%" }} /></div>
              {job.status === "completed" && <a href="#/reviews" className="text-body-medium text-text-secondary underline-offset-2 hover:underline">去「原声列表」查看新导入的原声 →</a>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function SyncDrawer({ src, n, month, onClose }: { src: Src | null; n: number; month: string; onClose: () => void }) {
  const [done, setDone] = useState(false);
  const [run, setRun] = useState(0);
  useEffect(() => { setDone(false); setRun((x) => x + 1); }, [src?.key]);
  const steps = src ? ["校验店铺授权（演示）", "按同步游标拉取增量：" + Number(month.slice(5)) + " 月 " + n + " 条（演示数据回放）", "清洗：去空白、去默认好评、按原声ID去重", "脱敏：手机号 / 订单号", "写入原声库", "AI 打标与安全风险识别（演示数据预置结果）"] : [];
  return (
    <Drawer isOpen={!!src} onOpenChange={(o) => !o && onClose()} placement="end" size="md">
      <DrawerHeader title={(src?.name ?? "") + " · 立即同步"} description="演示回放：未连接真实平台，不会写入新数据" />
      <DrawerBody>
        <div className="flex flex-col gap-4">
          <div className="flex"><DemoChip>演示回放</DemoChip></div>
          {src && <AgentProgress key={src.key + run} steps={steps} stepDuration={1100} onFinished={() => setDone(true)} />}
          {done && <p className="rounded-2xl bg-background-secondary-default p-4 text-body-regular text-text-secondary">回放完成。接入真实店铺后，这一流程会按设定频率自动执行，新原声入库后进入同一条 AI 分析流水线。</p>}
          <Button variant="secondary" size="small" leadingIcon={RiRefreshLine} onClick={() => { setDone(false); setRun((x) => x + 1); }}>再回放一次</Button>
        </div>
      </DrawerBody>
    </Drawer>
  );
}

function SetupDrawer({ src, onClose }: { src: Src | null; onClose: () => void }) {
  const [mode, setMode] = useState<"oauth" | "key">("oauth");
  const [freq, setFreq] = useState("2");
  const [saved, setSaved] = useState(false);
  useEffect(() => { setSaved(false); }, [src?.key]);
  const pill = (on: boolean) => "rounded-full border px-3 py-1.5 text-body-medium transition " + (on ? "border-accent-500 bg-accent-50 text-accent-700" : "border-border-button-default text-text-secondary hover:text-text-primary");
  return (
    <Drawer isOpen={!!src} onOpenChange={(o) => !o && onClose()} placement="end" size="md">
      <DrawerHeader title={(src?.name ?? "") + " · 店铺与设置"} description="示意界面：演示环境不会真实授权，也不保存任何凭据" />
      <DrawerBody>
        {src && (
          <div className="flex flex-col gap-5">
            <div className="flex"><DemoChip>示意</DemoChip></div>
            <div className="flex flex-col gap-2"><span className="text-body-medium text-text-primary">1. 接入方式</span>
              <div className="flex flex-wrap gap-2"><button className={pill(mode === "oauth")} onClick={() => setMode("oauth")}>平台店铺授权（OAuth）</button><button className={pill(mode === "key")} onClick={() => setMode("key")}>第三方服务商 API Key</button></div>
              <span className="text-body-regular text-text-tertiary">{mode === "oauth" ? "跳转平台授权页，商家登录后回调获取访问令牌（" + src.method + "）" : "填写已采购的评论/客服数据服务商凭据"}</span>
            </div>
            <Input label="店铺名称" placeholder="例如：小熊电器官方旗舰店" />
            {mode === "key" && <Input label="服务商 API Key" placeholder="演示环境请勿填写真实凭据" />}
            <div className="flex flex-col gap-2"><span className="text-body-medium text-text-primary">2. 数据类型</span>
              <div className="flex flex-wrap gap-2">{src.ch.map((c) => <Chip key={c.t} variant="caption" color="neutral">{c.t} · {c.how}</Chip>)}</div>
              {src.note && <span className="text-body-regular text-text-tertiary">{src.note}</span>}
            </div>
            <div className="flex flex-col gap-2"><span className="text-body-medium text-text-primary">3. 增量同步频率</span>
              <div className="flex flex-wrap gap-2">{["1", "2", "6", "24"].map((f) => <button key={f} className={pill(freq === f)} onClick={() => setFreq(f)}>每 {f} 小时</button>)}</div>
            </div>
            <Button variant="primary" size="small" onClick={() => setSaved(true)}>保存（演示）</Button>
            {saved && <p className="rounded-2xl bg-background-secondary-default p-4 text-body-regular text-text-secondary">演示环境不会真实授权或保存。正式接入时，授权完成后先回补历史数据，再按「每 {freq} 小时」增量同步。</p>}
          </div>
        )}
      </DrawerBody>
    </Drawer>
  );
}

export function DataSourcesPage() {
  const { data: d, error } = useApi("sources", load);
  const [sync, setSync] = useState<Src | null>(null);
  const [setup, setSetup] = useState<Src | null>(null);
  const importRef = useRef<HTMLDivElement>(null);
  const m = useMemo(() => {
    if (!d) return null;
    const dbAll = SOURCES.flatMap((s) => s.db);
    return { dbAll, sumAll: sum(d.byPlat, dbAll), sumOct: sum(d.octByPlat, dbAll) };
  }, [d]);
  const header = <PageHeader title="数据源接入中心" desc="店铺授权或服务商 API 接入、批量文件导入，清洗脱敏后进入 AI 分析" right={<Button variant="secondary" size="small" leadingIcon={RiAddLine} disabled title="演示环境暂未开放新增数据源">新增数据源</Button>} />;
  if (error) return <>{header}<ErrorBar error={error} /></>;
  if (!d || !m) return <>{header}<Loading /></>;
  const k = d.ck.kpis;
  const VOCN: Record<string, string> = { T1: "售前咨询", T2: "物流与交付", T3: "产品故障", T4: "使用体验", T5: "售后服务", T6: "安全风险", T7: "表扬与建议" };
  const platTop = Object.entries(d.byPlat).sort((a, b) => b[1] - a[1]);
  const ml = d.months.map((mo) => Number(mo.slice(5)) + " 月");
  const stats: Kpi[] = [
    { icon: RiPlugLine, label: "接入渠道", value: SOURCES.length + 1, unit: "个", delta: "演示接入", dist: platTop.slice(0, 4).map(([p, n]) => ({ label: p, value: n })), note: "未连接真实平台 · 右：库内渠道构成" },
    { icon: RiDatabase2Line, label: "原声库总量", value: d.total.toLocaleString(), unit: "条", delta: "演示数据集", spark: d.monthly, sparkLabels: ml, note: "数据截至 10-31 · 右：月度入库" },
    { icon: RiCalendarCheckLine, label: Number(d.ck.month.slice(5)) + " 月原声", value: k.monthVolume, unit: "条", delta: "较上月 " + (k.monthVolumeMom > 0 ? "+" : "") + k.monthVolumeMom + "%", spark: d.monthly, sparkLabels: ml, note: "右：近 6 个月走势" },
    { icon: RiSparkling2Line, label: "已打标", value: d.ck.totals.analyzed + " / " + d.ck.totals.all, delta: "预置结果", lines: d.types.slice(0, 3).map(([t, n]) => ({ label: VOCN[t] ?? t, value: n + " 条" })), note: "新导入实时打标 · 右：类型前三" },
  ];
  return (
    <>
      {header}
      <KpiCards items={stats} />
      <Panel title="平台数据源" desc={"库内原声为演示数据集真实统计，6 个平台渠道合计 " + m.sumAll + " 条；连接状态为演示"}>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {SOURCES.map((s) => {
            const n = sum(d.byPlat, s.db);
            return (
              <div key={s.key} className="flex flex-col gap-3 rounded-2xl border border-border-button-default bg-background-primary-default p-4">
                <div className="flex items-start gap-3">
                  <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-background-tertiary-default text-title-3-semibold text-text-primary">{s.mark}</span>
                  <div className="flex min-w-0 flex-1 flex-col">
                    <span className="text-headline-semibold text-text-primary">{s.name}</span>
                    <span className="text-caption-1-regular text-text-tertiary">{s.method}</span>
                  </div>
                </div>
                <ul className="flex flex-col gap-1">
                  {s.ch.map((c) => <li key={c.t} className="flex items-center justify-between gap-2 text-body-regular"><span className="text-text-primary">{c.t}</span><span className="text-text-tertiary">{c.how}</span></li>)}
                </ul>
                <div className="grid grid-cols-2 gap-2 rounded-xl bg-background-secondary-default p-3">
                  <div className="flex flex-col"><span className="text-caption-1-regular text-text-tertiary">库内原声</span><span className="text-headline-semibold text-text-primary">{n} 条</span></div>
                  <div className="flex flex-col"><span className="text-caption-1-regular text-text-tertiary">数据截至</span><span className="text-headline-semibold text-text-primary">10-31</span></div>
                </div>
                {s.db.length > 1 && <span className="text-caption-1-regular text-text-tertiary">{s.db.map((x) => x + " " + (d.byPlat[x] ?? 0)).join(" · ")} · {s.note}</span>}
                <div className="mt-auto flex gap-2">
                  <Button variant="secondary" size="xs" leadingIcon={RiRefreshLine} onClick={() => setSync(s)}>立即同步</Button>
                  <Button variant="ghost" size="xs" leadingIcon={RiSettings3Line} onClick={() => setSetup(s)}>店铺与设置</Button>
                </div>
              </div>
            );
          })}
          <div className="flex flex-col gap-3 rounded-2xl border border-border-button-default bg-background-primary-default p-4">
            <div className="flex items-start gap-3">
              <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-accent-500 text-title-3-semibold text-text-white">表</span>
              <div className="flex min-w-0 flex-1 flex-col"><span className="text-headline-semibold text-text-primary">批量文件导入</span><span className="text-caption-1-regular text-text-tertiary">Excel / CSV · 任意平台导出报表</span></div>
            </div>
            <p className="text-body-regular text-text-secondary">平台后台导出的评价、客服会话、退货原因，上传后自动识别表头、去重、脱敏并 AI 打标。</p>
            <div className="mt-auto"><Button variant="primary" size="xs" leadingIcon={RiFileList3Line} onClick={() => importRef.current?.scrollIntoView({ behavior: "smooth", block: "center" })}>上传文件</Button></div>
          </div>
          <div className="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-border-button-default p-4 text-center">
            <RiAddLine className="size-6 text-text-tertiary" />
            <span className="text-body-medium text-text-secondary">更多渠道</span>
            <span className="text-caption-1-regular text-text-tertiary">演示环境暂未开放</span>
          </div>
        </div>
      </Panel>
      <div className="grid gap-5 xl:grid-cols-5" ref={importRef}>
        <Panel className="xl:col-span-3" title="批量文件导入" desc="上传后写入演示数据库并自动 AI 打标；可先下载示例文件（含重复行与手机号）">
          <ImportPanel />
        </Panel>
        <Panel className="xl:col-span-2" title="表头识别规则" desc="导入时按以下列名自动映射">
          <Table aria-label="字段映射" size="sm">
            <TableHeader><TableColumn isRowHeader>文件列名</TableColumn><TableColumn>系统字段</TableColumn><TableColumn>处理</TableColumn></TableHeader>
            <TableBody>
              {FIELD_MAP.map((f) => <TableRow key={f.src} id={f.src}><TableCell>{f.src}</TableCell><TableCell>{f.dst}</TableCell><TableCell>{f.rule}</TableCell></TableRow>)}
            </TableBody>
          </Table>
        </Panel>
      </div>
      <Panel title="同步任务记录" desc={"演示回放：按 " + Number(d.ck.month.slice(5)) + " 月各平台原声条数生成，合计 " + m.sumOct + " 条（与 " + Number(d.ck.month.slice(5)) + " 月原声量一致）"} right={<DemoChip>演示回放</DemoChip>}>
        <Table aria-label="同步任务" size="sm">
          <TableHeader><TableColumn isRowHeader>任务</TableColumn><TableColumn>平台</TableColumn><TableColumn>方式</TableColumn><TableColumn>数据区间</TableColumn><TableColumn>原声条数</TableColumn><TableColumn>状态</TableColumn></TableHeader>
          <TableBody>
            {SOURCES.flatMap((s) => s.db.map((p) => ({ s, p }))).map(({ s, p }, i) => (
              <TableRow key={p} id={p}>
                <TableCell>{"SYNC-" + d.ck.month.replace("-", "") + "-" + String(i + 1).padStart(2, "0")}</TableCell>
                <TableCell>{p}</TableCell>
                <TableCell>{s.method.split(" · ").pop()}</TableCell>
                <TableCell>{d.ck.month.replace("-", ".") + ".01 – " + d.ck.month.replace("-", ".") + ".31"}</TableCell>
                <TableCell>{d.octByPlat[p] ?? 0}</TableCell>
                <TableCell><Chip variant="caption" color="neutral">已完成 · 已打标</Chip></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Panel>
      <SyncDrawer src={sync} n={sync ? sum(d.octByPlat, sync.db) : 0} month={d.ck.month} onClose={() => setSync(null)} />
      <SetupDrawer src={setup} onClose={() => setSetup(null)} />
    </>
  );
}
