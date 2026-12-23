import { useEffect, useRef, useState } from "react";
import { marked } from "marked";
import DOMPurify from "dompurify";
import { RiSparkling2Line, RiToolsLine, RiUser3Line } from "@remixicon/react";
import { Composer } from "@/components/application/ai-chat/ai-chat-composer";
import { AgentProgress } from "@/components/application/agent-progress/agent-progress";
import { PageHeader } from "@/shell/AppShell";

type Tool = { name: string; status?: string; duration_ms?: number };
type Msg = { role: "user" | "assistant"; content: string; tools?: Tool[]; error?: boolean };
const PRESETS = ["本月安全类客诉有多少条？主要是什么问题？", "电饭煲涂层问题对各部门意味着什么？", "空气炸锅的售前咨询主要卡在哪些问题？", "电热水壶漏电相关的原声有几条？"];
const STEPS = ["理解问题", "选择数据工具", "查询原声库", "汇总统计与证据", "生成回答"];
const TOOL_LABEL: Record<string, string> = {};
let saved: Msg[] = [];

export function AgentPage() {
  const [msgs, setMsgs] = useState<Msg[]>(saved);
  const [busy, setBusy] = useState(false);
  const [value, setValue] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { saved = msgs; end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs, busy]);
  const ask = async (q: string) => {
    q = q.trim(); if (!q || busy) return;
    const history = msgs.filter((m) => !m.error).map((m) => ({ role: m.role, content: m.content }));
    setMsgs((x) => [...x, { role: "user", content: q }]); setValue(""); setBusy(true);
    try {
      const r = await fetch("/api/agent/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: q, history }) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.answer) throw new Error(j.error || "问数助手暂时不可用（HTTP " + r.status + "）");
      setMsgs((x) => [...x, { role: "assistant", content: j.answer, tools: j.tool_calls ?? [] }]);
    } catch (e) {
      setMsgs((x) => [...x, { role: "assistant", content: String((e as Error).message ?? e), error: true }]);
    } finally { setBusy(false); }
  };
  return (
    <>
      <PageHeader title="问数助手" desc="用自然语言向原声库提问，回答附带调用的数据工具" />
      <div className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-4">
        {msgs.length === 0 && (
          <div className="flex flex-col items-center gap-4 py-8 text-center">
            <span className="grid size-12 place-items-center rounded-2xl bg-accent-500 text-text-white"><RiSparkling2Line className="size-6" /></span>
            <p className="text-title-3-semibold text-text-primary">想了解客户声音里的什么？</p>
            <p className="text-body-regular text-text-secondary">助手会调用原声库查询工具，基于演示数据集作答</p>
          </div>
        )}
        <div className="flex flex-col gap-4">
          {msgs.map((m, i) => m.role === "user" ? (
            <div key={i} className="flex items-start justify-end gap-2"><div className="max-w-[80%] rounded-3xl bg-background-tertiary-default px-4 py-2.5 text-body-regular text-text-primary">{m.content}</div><span className="grid size-8 shrink-0 place-items-center rounded-full bg-background-secondary-default"><RiUser3Line className="size-4 text-text-secondary" /></span></div>
          ) : (
            <div key={i} className="flex items-start gap-2">
              <span className="grid size-8 shrink-0 place-items-center rounded-full bg-accent-500 text-text-white"><RiSparkling2Line className="size-4" /></span>
              <div className="flex min-w-0 flex-1 flex-col gap-2 rounded-3xl border border-border-button-default bg-background-primary-default p-4">
                {!!m.tools?.length && <div className="flex flex-wrap gap-1.5">{m.tools.map((t, k) => <span key={k} className="inline-flex items-center gap-1 rounded-full bg-background-secondary-default px-2.5 py-1 text-caption-1-medium text-text-secondary"><RiToolsLine className="size-3.5" />{TOOL_LABEL[t.name] ?? t.name}{t.duration_ms != null ? " · " + (t.duration_ms / 1000).toFixed(1) + "s" : ""}</span>)}</div>}
                {m.error ? <p className="text-body-regular text-text-secondary">{m.content}</p> : <div className="md-answer text-body-regular text-text-primary" dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(marked.parse(m.content, { async: false }) as string) }} />}
              </div>
            </div>
          ))}
          {busy && <div className="flex items-start gap-2"><span className="grid size-8 shrink-0 place-items-center rounded-full bg-accent-500 text-text-white"><RiSparkling2Line className="size-4" /></span><div className="flex-1 rounded-3xl border border-border-button-default bg-background-primary-default p-4"><AgentProgress steps={STEPS} stepDuration={1300} /></div></div>}
          <div ref={end} />
        </div>
        <div className="sticky bottom-4 mt-auto flex flex-col gap-2 rounded-3xl bg-background-full pt-2">
          <div className="flex flex-wrap gap-2">{PRESETS.map((p) => <button key={p} disabled={busy} onClick={() => ask(p)} className="rounded-full border border-border-button-default bg-background-primary-default px-3 py-1.5 text-body-regular text-text-secondary transition hover:text-text-primary disabled:opacity-50">{p}</button>)}</div>
          <Composer value={value} onValueChange={setValue} onSubmit={ask} disabled={busy} />
        </div>
      </div>
    </>
  );
}
