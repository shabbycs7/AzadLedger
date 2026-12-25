import * as Menu from "@radix-ui/react-dropdown-menu";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Bell as BellIcon } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { ago } from "../lib/format";
import { useMe } from "../Staff";

interface Note { id: string; kind: string; severity: string; title: string; body: string; case_id: string | null; referral_id: string | null; at: string; read: boolean }

export default function Bell({ className }: { className?: string }) {
  const { can } = useMe();
  const go = useNavigate();
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["notifications"], queryFn: () => api.get<{ items: Note[]; unread: number }>("/notifications"), refetchInterval: 30_000 });
  const n = q.data?.unread ?? 0;
  const open = (x: Note) => {
    if (x.referral_id && can(can("case.read") && !can("referral.read_all") ? "case.read" : "kb.read") && (can("referral.read_all") || can("legal.act"))) go(`/legal/referrals/${x.referral_id}`);
    else if (x.case_id && can("case.read")) go(`/ops/cases/${x.case_id}`);
  };
  return (
    <Menu.Root onOpenChange={(o) => { if (!o && n) void api.post("/notifications/read").then(() => cache.invalidateQueries({ queryKey: ["notifications"] })); }}>
      <Menu.Trigger className={clsx("relative rounded p-2", className)} aria-label={`Notifications, ${n} unread`}>
        <BellIcon size={20} />
        {n > 0 && <span className="num absolute -end-0.5 -top-0.5 min-w-[18px] rounded-full bg-madder-700 px-1 text-center text-[11px] font-semibold leading-[18px] text-white">{n > 99 ? "99+" : n}</span>}
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="end" sideOffset={6} className="z-50 max-h-[70vh] w-[min(92vw,400px)] overflow-y-auto rounded-md border border-line bg-white shadow-lg">
          {q.data?.items.length ? q.data.items.map((x) => (
            <Menu.Item key={x.id} onSelect={() => open(x)} className={clsx("cursor-pointer border-b border-s-4 border-b-line px-3 py-2 outline-none data-[highlighted]:bg-indigo-50", x.severity === "URGENT" ? "border-s-madder-700" : x.severity === "WARNING" ? "border-s-haldi-600" : "border-s-transparent")}>
              <div className={x.read ? "" : "font-semibold"}>{x.title}</div>
              <div className="text-[14px] text-soft">{x.body}</div>
              <div className="text-[13px] text-soft">{ago(x.at)}</div>
            </Menu.Item>
          )) : <p className="p-4 text-soft">No notifications yet.</p>}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}
