// 全量逐条记录：把各维度的 complaints 树按原声 id 合并，供驾驶舱、客户画像、品质研发页交叉统计。
// 所有数字都由这些接口返回的记录计算，不引入外部数据。
import { v1, cached, getJson, PROBLEM_TYPES, VOC, type Complaint } from "@/lib/api";

export type FullRec = Complaint & {
  attribution_basis?: string | null;
  attribution_confidence?: string | null;
  profile?: string | null;
  insights?: { voc_type: string; owner_dept: string; function_tag_l2: string[]; part_name: string[] }[];
  // 品类
  category_l1?: string; category_l2?: string; category_l3?: string;
  // 客户
  大区?: string; 省份?: string; 城市线级?: string; 性别?: string; 年龄?: string; 使用场景?: string; 用户类型?: string; 会员等级?: string;
  // 订单
  购买价格带?: string; 购买平台?: string; 促销类型?: string; 在保状态?: string; 是否赠品?: string; 购买到投诉时长?: string;
  // 语义
  评价等级?: string; 情绪维度?: string; 问题性质?: string; 诉求意图?: string;
  // 品牌
  触点渠道?: string;
  // 生命周期
  生命周期?: string;
  // 品质研发
  生产环节?: string; 生产子环节?: string; 部件大类?: string; 部件?: string; 功能大类?: string; 功能标签?: string;
  [k: string]: any;
};

type Node = { label: string; complaints?: Complaint[]; children?: Node[] };

function assign(recs: Map<number, FullRec>, nodes: Node[], keys: string[], depth = 0) {
  for (const n of nodes) {
    if (n.complaints) {
      for (const c of n.complaints) {
        const r = recs.get(c.id) ?? ({ ...c } as FullRec);
        r[keys[depth]] = n.label;
        recs.set(c.id, r);
      }
    }
    if (n.children) {
      // 分组节点本身也可能没有 complaints，路径标签记在子节点上
      for (const c of n.children) {
        if (c.complaints) {
          for (const x of c.complaints) {
            const r = recs.get(x.id) ?? ({ ...x } as FullRec);
            r[keys[depth]] = n.label;
            recs.set(x.id, r);
          }
        }
      }
      assign(recs, n.children, keys, depth + 1);
    }
  }
}

export type Dataset = { rows: FullRec[]; byId: Map<number, FullRec> };

export type DimName = "category" | "customer" | "orders" | "semantic" | "brand" | "lifecycle" | "production" | "parts" | "function";
const DIM_KEYS: Record<DimName, string[]> = {
  category: ["category_l1", "category_l2", "category_l3"],
  customer: ["__section", "客户"],
  orders: ["__section", "订单"],
  semantic: ["__section", "语义"],
  brand: ["__section", "品牌"],
  lifecycle: ["生命周期"],
  production: ["生产环节", "生产子环节"],
  parts: ["部件大类", "部件"],
  function: ["功能大类", "功能标签"],
};
const ALL_DIMS = Object.keys(DIM_KEYS) as DimName[];

/** 只拉取页面需要的维度树再按原声 id 合并，避免每次加载全部 9 棵树（订单、客户两棵最大） */
async function loadDims(dims: DimName[]): Promise<Dataset> {
  const trees = await Promise.all(dims.map((d) => cached("tree-" + d, () => v1<{ tree: Node[] }>("analysis/" + d + "/complaints").then((x) => x.tree))));
  const recs = new Map<number, FullRec>();
  dims.forEach((d, i) => {
    const keys = DIM_KEYS[d];
    const tree = trees[i];
    if (keys[0] === "__section") {
      for (const s of tree) assign(recs, s.children ?? [], [s.label]);
    } else assign(recs, tree, keys);
  });
  return { rows: [...recs.values()], byId: recs };
}

export const loadDatasetDims = (dims: readonly DimName[]) => {
  const sorted = ALL_DIMS.filter((d) => dims.includes(d));
  return cached("dataset-" + sorted.join(","), () => loadDims(sorted));
};

export const loadDataset = () => loadDatasetDims(ALL_DIMS);

export const isProblemRec = (r: { voc_type: string | null }) => PROBLEM_TYPES.has(r.voc_type ?? "");
export const monthOf = (r: { time: string | null }) => (r.time ? r.time.slice(0, 7) : "");
export const vocLabel = (t: string | null | undefined) => (t ? VOC[t] ?? t : "未分类");

/** 周一为一周起点，返回 MM/DD */
export function weekOf(time: string | null): string | null {
  if (!time) return null;
  const d = new Date(time.replace(" ", "T"));
  if (isNaN(d.getTime())) return null;
  const day = (d.getDay() + 6) % 7;
  d.setDate(d.getDate() - day);
  return String(d.getMonth() + 1).padStart(2, "0") + "/" + String(d.getDate()).padStart(2, "0");
}
export function weekKey(time: string | null): string | null {
  if (!time) return null;
  const d = new Date(time.replace(" ", "T"));
  if (isNaN(d.getTime())) return null;
  const day = (d.getDay() + 6) % 7;
  d.setDate(d.getDate() - day);
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}

export function countBy<T>(arr: T[], key: (t: T) => string | undefined | null): [string, number][] {
  const m = new Map<string, number>();
  arr.forEach((t) => { const k = key(t); if (k) m.set(k, (m.get(k) ?? 0) + 1); });
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}
export function tagCounts(rows: { function_tag_l2?: string[] }[]): [string, number][] {
  const m = new Map<string, number>();
  rows.forEach((r) => (r.function_tag_l2 ?? []).forEach((t) => m.set(t, (m.get(t) ?? 0) + 1)));
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}
export const monthsOf = (rows: { time: string | null }[]) => [...new Set(rows.map(monthOf).filter(Boolean))].sort();
export const monthLabel = (m: string) => Number(m.slice(5)) + " 月";

/** 页面聚合接口：服务端直接返回页面所需汇总 */
export const boardPage = <T,>(page: string): Promise<T> => cached("board-" + page, () => {
  const w = window as unknown as { __boardPreload?: { page: string; promise: Promise<{ data: T }> } };
  const pre = w.__boardPreload;
  if (pre && pre.page === page) {
    w.__boardPreload = undefined; // 只用一次，之后的请求走正常接口
    const wp = window as unknown as { __pre?: Record<string, unknown> };
    if (wp.__pre) delete wp.__pre["/api/v1/board/page/" + page];
    return pre.promise.then((x) => x.data, () => getJson<{ data: T }>("/api/v1/board/page/" + page).then((x) => x.data));
  }
  return getJson<{ data: T }>("/api/v1/board/page/" + page).then((x) => x.data);
});
