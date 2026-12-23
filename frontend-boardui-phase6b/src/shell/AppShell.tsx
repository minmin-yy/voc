import { useEffect, useRef, useState, type ComponentType, type ReactNode } from "react";
import { RiDashboardLine, RiRobot2Line, RiDatabase2Line, RiShapesLine, RiToolsLine, RiCpuLine, RiFunctionLine, RiUserHeartLine, RiTimeLine, RiShoppingBag3Line, RiQuestionAnswerLine, RiMegaphoneLine, RiFlashlightLine, RiFileList3Line, RiPulseLine, RiMenuFoldLine, RiMenuUnfoldLine, RiLineChartLine } from "@remixicon/react";
import { Chip } from "@/components/base/badges/chip";
import { cx } from "@/utils/cx";
import { DATASET_LABEL, DATA_RANGE } from "@/lib/api";

type Item = { key: string; label: string; icon: ComponentType<{ className?: string }>; badge?: string };
export const NAV: { title?: string; items: Item[] }[] = [
  { items: [
    { key: "home", label: "管理驾驶舱", icon: RiDashboardLine },
    { key: "agent", label: "问数助手", icon: RiRobot2Line, badge: "AI" },
  ] },
  { title: "数据", items: [
    { key: "sources", label: "数据源接入", icon: RiDatabase2Line },
    { key: "reviews", label: "原声数据", icon: RiFileList3Line },
  ] },
  { title: "品质研发", items: [
    { key: "category", label: "品类分析", icon: RiShapesLine },
    { key: "production", label: "生产环节", icon: RiToolsLine },
    { key: "parts", label: "产品部件", icon: RiCpuLine },
    { key: "function", label: "功能分析", icon: RiFunctionLine },
  ] },
  { title: "客户营销", items: [
    { key: "customer", label: "客户画像", icon: RiUserHeartLine },
    { key: "lifecycle", label: "生命周期", icon: RiTimeLine },
    { key: "orders", label: "订单交易", icon: RiShoppingBag3Line },
    { key: "semantic", label: "咨询与购买阻力", icon: RiQuestionAnswerLine },
    { key: "brand", label: "渠道与营销", icon: RiMegaphoneLine },
    { key: "sales", label: "销售与活动复盘", icon: RiLineChartLine },
  ] },
  { title: "行动", items: [
    { key: "actions", label: "行动中心", icon: RiFlashlightLine },
  ] },
];
export const NAV_LABEL: Record<string, string> = Object.fromEntries(NAV.flatMap((g) => g.items.map((i) => [i.key, i.label])));

function Logo({ collapsed }: { collapsed: boolean }) {
  return (
    <a href="#/home" className="flex items-center gap-2.5 px-2 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-border-focus-ring rounded-xl">
      <img src={import.meta.env.BASE_URL + "brand/lingji-mark.svg"} alt="" className="size-9 shrink-0" />
      {!collapsed && (
        <span className="flex min-w-0 flex-col">
          <span className="text-headline-semibold text-text-primary whitespace-nowrap">凌玑 AI-VOC</span>
          <span className="text-caption-1-regular text-text-tertiary whitespace-nowrap">客户之声 · 小家电行业版</span>
        </span>
      )}
    </a>
  );
}

/** 侧边栏：沿用 BoardUI 悬浮侧栏的视觉（圆角面板、选中填充、语义 token），列表区可内部滚动，低分辨率不丢入口 */
function Sidebar({ selected }: { selected: string }) {
  const [collapsed, setCollapsed] = useState(false);
  return (
    <aside className={cx("no-print sticky top-0 h-screen shrink-0 p-3 transition-[width] duration-300", collapsed ? "w-[84px]" : "w-[252px]")}>
      <div className="flex h-full flex-col rounded-3xl border border-border-button-default bg-background-primary-default shadow-xs">
        <div className="flex items-center justify-between gap-1 p-3 pb-2 [@media(max-height:800px)]:p-2">
          <Logo collapsed={collapsed} />
        </div>
        <nav className="min-h-0 flex-1 overflow-y-auto px-3 pb-3" aria-label="主导航">
          {NAV.map((g, gi) => (
            <div key={gi} className={cx("flex flex-col gap-0.5", gi > 0 && "pt-3 [@media(max-height:800px)]:pt-1.5")}>
              {g.title && !collapsed && <p className="px-2.5 pb-1 text-caption-1-medium text-text-tertiary [@media(max-height:800px)]:pb-0.5">{g.title}</p>}
              {g.title && collapsed && <div className="mx-2 my-1 h-px bg-separator-border" />}
              {g.items.map((it) => {
                const on = it.key === selected;
                const Icon = it.icon;
                return (
                  <a key={it.key} href={"#/" + it.key} title={it.label} aria-current={on ? "page" : undefined}
                    className={cx("flex items-center gap-2.5 rounded-xl px-2.5 py-2 [@media(max-height:800px)]:py-1 text-body-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-border-focus-ring",
                      on ? "bg-accent-50 text-accent-700" : "text-text-secondary hover:bg-background-secondary-default hover:text-text-primary", collapsed && "justify-center")}>
                    <Icon className={cx("size-[18px] shrink-0", on ? "text-accent-600" : "text-foreground-icon-secondary")} />
                    {!collapsed && <span className="min-w-0 flex-1 truncate">{it.label}</span>}
                    {!collapsed && it.badge && <span className="rounded-md bg-background-tertiary-default px-1.5 text-caption-1-medium text-text-secondary">{it.badge}</span>}
                  </a>
                );
              })}
            </div>
          ))}
        </nav>
        <div className={cx("flex items-center gap-1 border-t border-separator-border p-2", collapsed && "flex-col")}>
          {!collapsed && (
            <a href="#/status" className={cx("flex flex-1 items-center gap-2.5 rounded-xl px-2.5 py-2 text-body-medium transition-colors", selected === "status" ? "bg-accent-50 text-accent-700" : "text-text-secondary hover:bg-background-secondary-default")}>
              <RiPulseLine className="size-[18px] text-foreground-icon-secondary" /><span className="flex-1">系统状态</span>
            </a>
          )}
          <button type="button" onClick={() => setCollapsed((c) => !c)} aria-label={collapsed ? "展开侧栏" : "收起侧栏"} title={collapsed ? "展开侧栏" : "收起侧栏"}
            className="grid size-9 shrink-0 place-items-center rounded-xl text-text-tertiary transition-colors hover:bg-background-secondary-default">
            {collapsed ? <RiMenuUnfoldLine className="size-[18px]" /> : <RiMenuFoldLine className="size-[18px]" />}
          </button>
        </div>
      </div>
    </aside>
  );
}

export function AppShell({ selected, children }: { selected: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen bg-background-full">
      <Sidebar selected={selected} />
      <main className="flex min-w-0 flex-1 flex-col gap-5 py-5 pe-5 ps-2">{children}</main>
    </div>
  );
}

export function DataTag() {
  return <span className="text-caption-1-regular text-text-tertiary">{DATA_RANGE}</span>;
}

export function PageHeader({ title, desc, right, demo = true }: { title: string; desc: ReactNode; right?: ReactNode; demo?: boolean }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div className="flex min-w-0 flex-col gap-1">
        <div className="flex items-center gap-2 text-caption-1-regular text-text-tertiary"><span>凌玑 AI-VOC</span><span>/</span><span>{title}</span></div>
        <h1 className="text-title-1-medium text-text-primary">{title}</h1>
        <p className="text-body-regular text-text-secondary">{desc}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {demo && <><span className="text-caption-1-regular text-text-tertiary">{DATA_RANGE}</span><Chip variant="caption" color="orange">{DATASET_LABEL}</Chip></>}
        {right}
      </div>
    </header>
  );
}

export function DemoChip({ children = "演示" }: { children?: ReactNode }) {
  return <Chip variant="caption" color="orange">{children}</Chip>;
}

export function Panel({ title, desc, right, children, className }: { title: ReactNode; desc?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("flex min-w-0 flex-col gap-4 rounded-3xl border border-border-button-default bg-background-primary-default p-5", className)}>
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-0.5">
          <h2 className="text-title-3-semibold text-text-primary">{title}</h2>
          {desc && <p className="text-body-regular text-text-tertiary">{desc}</p>}
        </div>
        {right}
      </div>
      {children}
    </section>
  );
}

export function Loading({ text = "正在加载数据…" }: { text?: string }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="h-[132px] animate-pulse rounded-3xl bg-background-secondary-default" />)}</div>
      <div className="grid gap-4 xl:grid-cols-3"><div className="h-[340px] animate-pulse rounded-3xl bg-background-secondary-default xl:col-span-2" /><div className="h-[340px] animate-pulse rounded-3xl bg-background-secondary-default" /></div>
      <p className="text-center text-body-regular text-text-tertiary">{text}</p>
    </div>
  );
}
export function ErrorBar({ error }: { error: string }) {
  return <div className="rounded-2xl border border-border-error-default bg-background-primary-default p-4 text-body-regular text-text-error-primary">数据加载失败：{error}。请检查网络后刷新页面。</div>;
}

export function Placeholder({ title }: { title: string }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-3 rounded-3xl border border-dashed border-border-button-default bg-background-primary-default p-16 text-center">
      <h1 className="text-title-2-medium text-text-primary">{title}</h1>
      <p className="text-body-regular text-text-secondary">这个页面不存在或尚未开放。</p>
      <a href="#/home" className="rounded-full bg-accent-500 px-4 py-2 text-body-medium text-text-white">返回管理驾驶舱</a>
    </div>
  );
}

/** 旧页嵌入：同源 iframe，注入样式隐藏旧页自带的侧栏和顶栏，保证所有入口都在新外壳里打开 */
const LEGACY_CSS = "header.fixed,#sidebar,#sidebarOverlay{display:none!important}main.lg\\:ml-64{margin-left:0!important;padding-top:0!important}body{background:transparent!important}";
const VUE_CSS = ".navigation,.mobile-menu,.sidebar-backdrop{display:none!important}.shell{display:block!important;grid-template-columns:1fr!important}.main-area{margin:0!important;width:100%!important;max-width:none!important}";
export function LegacyFrame({ src, module, kind }: { src: string; module?: string; kind: "legacy" | "vue" }) {
  const ref = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  const [height, setHeight] = useState(900);
  useEffect(() => { setReady(false); }, [src, module]);
  const onLoad = () => {
    const win = ref.current?.contentWindow as (Window & { __navigateModule?: (m: string) => void }) | null;
    const doc = ref.current?.contentDocument;
    if (!win || !doc) return;
    const st = doc.createElement("style"); st.textContent = kind === "legacy" ? LEGACY_CSS : VUE_CSS; doc.head.appendChild(st);
    let tries = 0;
    const go = () => {
      if (kind === "legacy" && module) {
        if (typeof win.__navigateModule === "function") { win.__navigateModule(module); win.scrollTo(0, 0); setReady(true); }
        else if (tries++ < 80) { setTimeout(go, 150); return; } else setReady(true);
      } else setReady(true);
    };
    go();
    const timer = setInterval(() => { const h = doc.documentElement.scrollHeight; if (h && Math.abs(h - height) > 8) setHeight(Math.max(700, h)); }, 500);
    win.addEventListener("unload", () => clearInterval(timer));
  };
  return (
    <div className="relative min-h-[700px] overflow-hidden rounded-3xl border border-border-button-default bg-background-primary-default">
      {!ready && <div className="absolute inset-0 z-10 flex items-center justify-center bg-background-primary-default text-body-regular text-text-tertiary">正在加载…</div>}
      <iframe ref={ref} src={src} onLoad={onLoad} title="嵌入页面" className="block w-full border-0" style={{ height }} />
    </div>
  );
}
