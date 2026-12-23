import { useEffect, useState } from "react";
import { Drawer, DrawerBody, DrawerHeader } from "@/components/base/drawer/drawer";
import { Chip } from "@/components/base/badges/chip";
import { getJson } from "@/lib/api";

export type Evidence = { id: number; text: string; platform?: string; time?: string; item_title?: string; safety_rule_terms?: string[] };

/** 原声证据抽屉：传入现成的证据列表，或传入原声 id 由 /api/reviews/{id} 拉取 */
export function EvidenceDrawer({ open, onClose, title, description, evidence, ids }: { open: boolean; onClose: () => void; title: string; description?: string; evidence?: Evidence[]; ids?: number[] }) {
  const [list, setList] = useState<Evidence[] | null>(evidence ?? null);
  useEffect(() => {
    if (!open) return;
    if (evidence) { setList(evidence); return; }
    if (!ids?.length) { setList([]); return; }
    setList(null);
    Promise.all(ids.slice(0, 20).map((id) => getJson<any>("/api/reviews/" + id).then((r) => ({ id, text: r.dataset_info?.customer_transcript ?? "", platform: r.dataset_info?.platform, time: (r.dataset_info?.complaint_time ?? "").replace("T", " ").slice(0, 16), item_title: r.dataset_info?.item_title, safety_rule_terms: r.analysis_result?.safety_rule_terms }) as Evidence).catch(() => null)))
      .then((xs) => setList(xs.filter(Boolean) as Evidence[]));
  }, [open, ids?.join(","), evidence]);
  return (
    <Drawer isOpen={open} onOpenChange={(o) => !o && onClose()} placement="end" size="lg">
      <DrawerHeader title={title} description={description} />
      <DrawerBody>
        {!list ? <p className="text-body-regular text-text-tertiary">正在加载原声…</p> : list.length === 0 ? <p className="text-body-regular text-text-tertiary">暂无原声证据</p> : (
          <ul className="flex flex-col gap-3">
            {list.map((e) => (
              <li key={e.id} className="flex flex-col gap-2 rounded-2xl bg-background-secondary-default p-4">
                <p className="text-body-regular text-text-primary">“{e.text}”</p>
                <div className="flex flex-wrap items-center gap-1.5 text-body-regular text-text-tertiary">
                  <span>原声 #{e.id}</span>{e.platform && <span>· {e.platform}</span>}{e.time && <span>· {e.time}</span>}{e.item_title && <span>· {e.item_title}</span>}
                  {(e.safety_rule_terms ?? []).map((t) => <Chip key={t} variant="caption" color="orange">命中 {t}</Chip>)}
                </div>
              </li>
            ))}
          </ul>
        )}
      </DrawerBody>
    </Drawer>
  );
}
