import { lazy, Suspense, useEffect, useState, type ComponentType } from "react";
import { AppShell, Loading, NAV_LABEL, Placeholder } from "@/shell/AppShell";

// 首屏路由的页面组件：由 main.tsx 在首次渲染前加载并登记，直接同步渲染，不经过 lazy/Suspense
export const eagerPages: Record<string, ComponentType> = {};
const P = (f: () => Promise<Record<string, ComponentType>>, name: string) => {
  let loaded: { default: ComponentType } | null = null;
  let pending: Promise<unknown> | null = null;
  const load = () => (pending ??= f().then((m) => { loaded = { default: m[name] }; }));
  // 已预加载完成时用同步 thenable，避免 lazy 首次渲染挂起、触发 Suspense 约 300ms 的显示节流
  return lazy(() => {
    if (loaded) { const v = loaded; return { then: (res: (x: { default: ComponentType }) => void) => res(v) } as unknown as Promise<{ default: ComponentType }>; }
    return load().then(() => loaded!);
  });
};
export const preloadPage = (f: () => Promise<unknown>) => f();
const Cockpit = P(() => import("@/pages/Cockpit"), "CockpitPage");
const Sources = P(() => import("@/pages/DataSources"), "DataSourcesPage");
const Customer = P(() => import("@/pages/Customer"), "CustomerPage");
const Lifecycle = P(() => import("@/pages/Lifecycle"), "LifecyclePage");
const Orders = P(() => import("@/pages/Orders"), "OrdersPage");
const Semantic = P(() => import("@/pages/Semantic"), "SemanticPage");
const Brand = P(() => import("@/pages/Brand"), "BrandPage");
const Actions = P(() => import("@/pages/Actions"), "ActionsPage");
const Agent = P(() => import("@/pages/Agent"), "AgentPage");
const SalesReview = P(() => import("@/pages/SalesReview"), "SalesReviewPage");
const Category = P(() => import("@/pages/Quality"), "CategoryPage");
const Production = P(() => import("@/pages/Quality"), "ProductionPage");
const Parts = P(() => import("@/pages/Quality"), "PartsPage");
const FunctionA = P(() => import("@/pages/Quality"), "FunctionPage");
const Reviews = P(() => import("@/pages/Reviews"), "ReviewsPage");
const Status = P(() => import("@/pages/Status"), "StatusPage");


function Page({ k }: { k: string }) {
  const E = eagerPages[k];
  if (E) return <E />;
  switch (k) {
    case "home": return <Cockpit />;
    case "sources": return <Sources />;
    case "customer": return <Customer />;
    case "lifecycle": return <Lifecycle />;
    case "orders": return <Orders />;
    case "semantic": return <Semantic />;
    case "brand": return <Brand />;
    case "sales": return <SalesReview />;
    case "actions": return <Actions />;
    case "agent": return <Agent />;
    case "reviews": return <Reviews />;
    case "status": return <Status />;
  }
  if (k === "category") return <Category />;
  if (k === "production") return <Production />;
  if (k === "parts") return <Parts />;
  if (k === "function") return <FunctionA />;
  return <Placeholder title="页面未找到" />;
}

const KNOWN = new Set([...Object.keys(NAV_LABEL), "status"]);
const parse = () => (location.hash.replace(/^#\/?/, "").split(/[?/]/)[0] || "home");

export default function App() {
  const [k, setK] = useState(parse);
  useEffect(() => { const h = () => { setK(parse()); window.scrollTo(0, 0); }; addEventListener("hashchange", h); return () => removeEventListener("hashchange", h); }, []);
  useEffect(() => { document.title = (NAV_LABEL[k] ?? (k === "status" ? "系统状态" : "凌玑")) + " · 凌玑 AI-VOC"; }, [k]);
  return (
    <AppShell selected={KNOWN.has(k) ? k : ""}>
      <Suspense fallback={<Loading text="正在加载页面…" />}><Page k={k} /></Suspense>
    </AppShell>
  );
}
