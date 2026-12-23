import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App, { eagerPages } from './App.tsx'

// 先加载当前路由的页面分包并登记，再首次渲染：不经过 lazy/Suspense，避免 React 对 Suspense 内容约 300ms 的显示节流
type Mod = Record<string, React.ComponentType>
const loaders: Record<string, [() => Promise<Mod>, string]> = {
  home: [() => import('@/pages/Cockpit') as Promise<Mod>, 'CockpitPage'],
  sources: [() => import('@/pages/DataSources') as Promise<Mod>, 'DataSourcesPage'],
  customer: [() => import('@/pages/Customer') as Promise<Mod>, 'CustomerPage'],
  lifecycle: [() => import('@/pages/Lifecycle') as Promise<Mod>, 'LifecyclePage'],
  orders: [() => import('@/pages/Orders') as Promise<Mod>, 'OrdersPage'],
  semantic: [() => import('@/pages/Semantic') as Promise<Mod>, 'SemanticPage'],
  brand: [() => import('@/pages/Brand') as Promise<Mod>, 'BrandPage'],
  sales: [() => import('@/pages/SalesReview') as Promise<Mod>, 'SalesReviewPage'],
  actions: [() => import('@/pages/Actions') as Promise<Mod>, 'ActionsPage'],
  agent: [() => import('@/pages/Agent') as Promise<Mod>, 'AgentPage'],
  reviews: [() => import('@/pages/Reviews') as Promise<Mod>, 'ReviewsPage'],
  status: [() => import('@/pages/Status') as Promise<Mod>, 'StatusPage'],
  category: [() => import('@/pages/Quality') as Promise<Mod>, 'CategoryPage'],
  production: [() => import('@/pages/Quality') as Promise<Mod>, 'ProductionPage'],
  parts: [() => import('@/pages/Quality') as Promise<Mod>, 'PartsPage'],
  function: [() => import('@/pages/Quality') as Promise<Mod>, 'FunctionPage'],
}
const key = location.hash.replace(/^#\/?/, '').split(/[?\/]/)[0] || 'home'
const start = () => createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
const entry = loaders[key]
if (entry) entry[0]().then((m) => { if (m[entry[1]]) eagerPages[key] = m[entry[1]]; start() }, start)
else start()
