import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Building2, CalendarCheck, FileSearch, HeartHandshake, type LucideIcon, MessageCircleHeart, Phone, Scale } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { day } from "../lib/format";
import { useMe } from "../Staff";
import { Words } from "../ui/English";
import { Badge, Button, Empty, Field, FormDialog, Loading, Problem } from "../ui/kit";

export interface FollowUp { id: string; from: "CASE" | "LEGAL_DATE" | "LAWYER_TARGET" | "SUPPORT_TASK" | "ORGANISATION"; kind: string; title: string; due_on: string; when: "LATE" | "TODAY" | "WEEK" | "LATER" | "DONE"; status: string; case_id: string | null; referral_id?: string; reference?: string | null; danger?: boolean; assigned_to: string | null; outcome: string | null; done_at?: string | null; done_by?: string | null; planned_by_software?: boolean; how?: string | null; organisation: { id: string; name: string; phones: string[] } | null }
const ICON: Record<string, LucideIcon> = { WORKER_CHECK_IN: MessageCircleHeart, LAWYER: Scale, ORGANISATION: Building2, DOCUMENT: FileSearch, SUPPORT: HeartHandshake, OTHER: CalendarCheck };
export const KINDS: [string, string][] = [["WORKER_CHECK_IN", "Check in with the worker"], ["LAWYER", "Lawyer"], ["DOCUMENT", "Paper to find"], ["ORGANISATION", "NGO or service"], ["SUPPORT", "Support"], ["OTHER", "Something else"]];
const GROUPS: [FollowUp["when"], string][] = [["LATE", "Late"], ["TODAY", "Today"], ["WEEK", "In the next 7 days"], ["LATER", "Later"]];
const iso = (d: number) => new Date(Date.now() + d * 864e5).toISOString().slice(0, 10);

export function FinishFollowUp({ f, reload }: { f: FollowUp; reload: () => Promise<unknown> }) {
  const send = (action: string, said: string) => async (x: FormData) => {
    await api.post(`/followups/${f.id}`, { action, note: x.get("note"), due_on: x.get("due") || null });
    toast.success(said);
    await reload();
  };
  return (
    <div className="flex flex-wrap gap-2">
      <FormDialog trigger={<Button small look="solid">Done</Button>} title={f.title} note={f.how ?? undefined} submit="Save" onSubmit={send("DONE", "Follow-up finished.")}><Field label="What happened?">{(i) => <textarea id={i} name="note" className="field" rows={3} required minLength={3} autoFocus />}</Field><Field label="Look again on" hint="Leave empty if nothing more is needed.">{(i) => <input id={i} name="due" type="date" className="field" min={iso(0)} />}</Field></FormDialog>
      <FormDialog trigger={<Button small>Move</Button>} title="Move to another day" submit="Move" onSubmit={send("MOVE", "Moved.")}><Field label="New day">{(i) => <input id={i} name="due" type="date" className="field" required min={iso(0)} defaultValue={iso(3)} />}</Field><Field label="Why">{(i) => <input id={i} name="note" type="text" className="field" required minLength={3} />}</Field></FormDialog>
      <FormDialog trigger={<Button small look="quiet">Not needed</Button>} title="Not needed any more" submit="Save" onSubmit={send("NOT_NEEDED", "Taken off the list.")}><Field label="Why">{(i) => <input id={i} name="note" type="text" className="field" required minLength={3} />}</Field></FormDialog>
    </div>
  );
}

export function FollowUpRow({ f, reload, plain }: { f: FollowUp; reload: () => Promise<unknown>; plain?: boolean }) {
  const { can } = useMe();
  const Icon = ICON[f.kind] ?? CalendarCheck;
  const open = f.status === "OPEN";
  const to: [string, string] | null = f.from === "SUPPORT_TASK" ? [`/ops/cases/${f.case_id}?tab=support`, "Open the plan"] : f.from === "ORGANISATION" ? [`/ops/help?q=${encodeURIComponent(f.organisation!.name)}`, "Open the entry"] : f.from !== "CASE" ? (can("referral.read_all") ? [`/legal/referrals/${f.referral_id}?tab=follow`, "Open the legal case"] : [`/ops/cases/${f.case_id}?tab=legal`, "Open the case"]) : null;
  return (
    <li className={clsx("grid gap-x-4 gap-y-2 border-t border-line py-3 md:grid-cols-[110px_1fr_auto]", !open && "text-soft")}>
      <span className={clsx("num font-semibold", f.when === "LATE" && "text-madder-700")}>{day(f.due_on)}</span>
      <span>
        <span className="flex items-start gap-2 text-[16px] font-medium"><Icon size={19} aria-hidden className="mt-0.5 shrink-0 text-indigo-700" /><span>{f.title}{f.danger && <> <Badge tone="bad">Danger reported</Badge></>}</span></span>
        <span className="block text-soft">{!plain && f.reference && <><Link to={`/ops/cases/${f.case_id}`} className="num text-indigo-700 underline">{f.reference}</Link>. </>}{f.assigned_to ?? "Nobody assigned"}.{f.planned_by_software && " Planned by the app."}{f.how && <span className="block font-medium text-haldi-800">{f.how}</span>}</span>
        {f.organisation && f.organisation.phones.length > 0 && <span className="flex flex-wrap items-center gap-3">{f.organisation.phones.slice(0, 2).map((p) => <a key={p} href={`tel:${p.replace(/[^\d+]/g, "")}`} className="num inline-flex items-center gap-1 text-indigo-700 underline"><Phone size={14} aria-hidden />{p}</a>)}</span>}
        {f.outcome && <span className="mt-1 block whitespace-pre-wrap border-s-4 border-neem-600 ps-2 text-ink"><Words>{f.outcome}</Words>{f.done_by && <span className="text-soft"> {f.done_by}, {day(f.done_at)}</span>}</span>}
      </span>
      <span>{!open ? <Badge tone="good">{f.status === "DONE" ? "Done" : "Not needed"}</Badge> : f.from === "CASE" ? can("case.write") && <FinishFollowUp f={f} reload={reload} /> : to && <Link to={to[0]} className="font-medium text-indigo-700 underline">{to[1]}</Link>}</span>
    </li>
  );
}

export function AddFollowUp({ base, trigger }: { base: string; trigger: ReactNode }) {
  const cache = useQueryClient();
  return (
    <FormDialog trigger={trigger} title="Add a follow-up" submit="Add" onSubmit={async (f) => { await api.post(`${base}/followups`, { kind: f.get("kind"), title: f.get("title"), due_on: f.get("due") }); toast.success("Follow-up added."); await cache.invalidateQueries(); }}>
      <Field label="About">{(i) => <select id={i} name="kind" className="field">{KINDS.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>}</Field><Field label="What must happen">{(i) => <input id={i} name="title" type="text" className="field" required minLength={3} />}</Field><Field label="Day">{(i) => <input id={i} name="due" type="date" className="field" required defaultValue={iso(3)} />}</Field>
    </FormDialog>
  );
}

export default function FollowUps() {
  const cache = useQueryClient();
  const [show, setShow] = useState("ALL");
  const q = useQuery({ queryKey: ["followups"], queryFn: () => api.get<{ items: FollowUp[]; done: FollowUp[]; counts: Record<string, number> }>("/followups") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const reload = () => cache.invalidateQueries();
  const items = q.data.items.filter((f) => show === "ALL" || f.kind === show);
  return (
    <>
      <h1 className="text-[26px] font-semibold">Follow-ups</h1>
      <p className="mb-4 max-w-[80ch] text-soft">Everything that must happen next, in one list: checking in with workers, lawyers, papers, NGOs and support tasks. The app plans the first check-ins when a case is approved. A person makes every call.</p>
      <div className="mb-5 flex flex-wrap gap-1" role="group" aria-label="Show">{[["ALL", "All"], ...KINDS].map(([k, n]) => { const c = k === "ALL" ? q.data.items.length : q.data.items.filter((f) => f.kind === k).length; return c || k === "ALL" ? <button key={k} type="button" aria-pressed={show === k} onClick={() => setShow(k)} className={clsx("rounded px-3 py-1.5", show === k ? "bg-indigo-900 font-semibold text-white" : "bg-mist hover:bg-indigo-100")}>{n} <span className="num">{c}</span></button> : null; })}</div>
      {!items.length && <Empty>Nothing to follow up. New dates appear when a case is approved or someone adds one.</Empty>}
      {GROUPS.map(([g, title]) => { const list = items.filter((f) => f.when === g); return list.length ? <section key={g} className="mb-7"><h2 className={clsx("mb-1 text-[18px] font-semibold", g === "LATE" && "text-madder-700")}>{title} <span className="num font-normal text-soft">{list.length}</span></h2><ul>{list.map((f) => <FollowUpRow key={`${f.from}${f.id}`} f={f} reload={reload} />)}</ul></section> : null; })}
      {q.data.done.length > 0 && <details><summary className="cursor-pointer font-semibold text-indigo-700">Finished ({q.data.done.length})</summary><ul>{q.data.done.map((f) => <FollowUpRow key={f.id} f={f} reload={reload} />)}</ul></details>}
    </>
  );
}
