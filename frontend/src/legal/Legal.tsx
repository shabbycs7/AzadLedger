import "@fontsource-variable/literata/wght.css";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { AlertTriangle } from "lucide-react";
import { useState } from "react";
import { Link, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { api } from "../lib/api";
import { ago, day, words } from "../lib/format";
import type { ReferralRow } from "../lib/types";
import { useMe } from "../Staff";
import { Badge, Empty, Loading, Problem, Section } from "../ui/kit";
import TopBar from "../ui/TopBar";
import Knowledge from "./Knowledge";
import Referral from "./Referral";

export default function Legal() {
  const { can } = useMe();
  return (
    <div className="min-h-screen bg-white">
      <TopBar here="legal" />
      <nav className="mx-auto flex max-w-[1400px] gap-1 px-4 pt-4 lg:px-6" aria-label="Legal">
        {[["/legal", can("referral.read_all") ? "All legal cases" : "My cases"], ["/legal/knowledge", "Law library"]].map(([to, l]) => <NavLink key={to} to={to} end className={({ isActive }) => clsx("rounded-md px-3 py-2 text-[16px] font-medium", isActive ? "bg-madder-50 text-madder-800" : "hover:bg-mist")}>{l}</NavLink>)}
      </nav>
      <main className="mx-auto max-w-[1400px] px-4 py-5 lg:px-6">
        <Routes><Route index element={<Desk />} /><Route path="referrals/:id" element={<Referral />} /><Route path="knowledge" element={<Knowledge />} /><Route path="*" element={<Navigate to="/legal" replace />} /></Routes>
      </main>
    </div>
  );
}

interface Desk { items: ReferralRow[]; counts: Record<string, number>; overdue: number; unassigned: number; open: number; follow_ups: { id: string; referral_id: string; reference: string; due_on: string; purpose: string; late: boolean }[]; filings_waiting: number }

/** Seven small boxes: one per day of the internal follow-up target. */
export function Clock({ r }: { r: ReferralRow }) {
  if (r.closed_at || ["COURT_PROCEEDINGS", "SUBMITTED_TO_COMPETENT_AUTHORITY", "RESOLVED"].includes(r.status)) return <span className="text-soft">Tracked by follow-up dates</span>;
  const late = r.days_without_action >= r.sla_days;
  return (
    <span className="inline-flex items-center gap-2" title={`${r.days_without_action} days since the last lawyer action. Internal target: ${r.sla_days} days. Not a legal deadline.`}>
      <span className="flex gap-[3px]" aria-hidden>{Array.from({ length: r.sla_days }, (_, i) => <span key={i} className={clsx("h-4 w-2", i < r.days_without_action ? (late ? "bg-madder-700" : r.days_without_action >= 4 ? "bg-haldi-600" : "bg-indigo-600") : "bg-line")} />)}</span>
      <span className={clsx("num whitespace-nowrap", late && "font-semibold text-madder-700")}>{late ? `${r.days_without_action} days, target ${r.sla_days}` : `${r.days_without_action} of ${r.sla_days} days`}</span>
    </span>
  );
}

function Desk() {
  const { can } = useMe();
  const [show, setShow] = useState("open");
  const q = useQuery({ queryKey: ["legal"], queryFn: () => api.get<Desk>("/legal/overview") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const d = q.data;
  const views: [string, string, (r: ReferralRow) => boolean][] = [["open", "Open", (r) => !r.closed_at], ["late", "Overdue", (r) => Boolean(r.overdue_since)], ["new", "Not accepted yet", (r) => !r.acknowledged_at && !r.closed_at], ...(can("referral.assign") ? ([["free", "No lawyer", (r) => !r.lawyer && !r.closed_at]] as [string, string, (r: ReferralRow) => boolean][]) : []), ["outside", "Submitted or in court", (r) => ["COURT_PROCEEDINGS", "SUBMITTED_TO_COMPETENT_AUTHORITY"].includes(r.status)], ["closed", "Closed", (r) => Boolean(r.closed_at)]];
  const test = views.find((v) => v[0] === show)![2];
  const rows = d.items.filter(test).sort((a, b) => Number(Boolean(b.overdue_since)) - Number(Boolean(a.overdue_since)) || b.days_without_action - a.days_without_action);
  return (
    <div className="grid gap-10 xl:grid-cols-[1fr_300px]">
      <div className="min-w-0">
        <h1 className="mb-3 font-doc text-[28px] font-semibold">{can("referral.read_all") ? "All legal cases" : "My cases"}</h1>
        {d.overdue > 0 && <p className="mb-4 flex items-center gap-2 bg-madder-100 px-3 py-2 font-medium text-madder-800"><AlertTriangle size={18} aria-hidden />{d.overdue === 1 ? "1 case has" : `${d.overdue} cases have`} had no lawyer action within the internal target.</p>}
        <div className="mb-3 flex flex-wrap gap-1" role="group" aria-label="Show">{views.map(([k, l, f]) => <button key={k} type="button" aria-pressed={show === k} onClick={() => setShow(k)} className={clsx("rounded px-3 py-1.5", show === k ? "bg-indigo-900 font-semibold text-white" : "bg-mist hover:bg-indigo-100")}>{l} <span className="num">{d.items.filter(f).length}</span></button>)}</div>
        {!rows.length ? <Empty>{show === "open" ? "No open referrals. New ones appear here when the operations team refers a case." : "Nothing in this list."}</Empty> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[820px]"><thead><tr className="border-b-2 border-ink text-[14px]">{["Case", "Status", can("referral.read_all") ? "Lawyer" : "Priority", "Since last action", "Referred"].map((h) => <th key={h} className="px-2 py-2 text-start font-semibold">{h}</th>)}</tr></thead><tbody>
            {rows.map((r) => <tr key={r.id} className="border-b border-line align-top hover:bg-madder-50"><td className="px-2 py-3"><Link to={`/legal/referrals/${r.id}`} className="num font-semibold text-indigo-900 underline underline-offset-2">{r.reference}</Link><div className="text-soft">{words(r.work_type)}, {r.district}</div>{r.immediate_danger && <div className="font-semibold text-madder-700">Danger reported</div>}</td><td className="px-2 py-3"><Badge code={r.status} /></td><td className="px-2 py-3">{can("referral.read_all") ? <>{r.lawyer?.name ?? <strong className="text-madder-700">Not assigned</strong>}<div><Badge code={r.priority} /></div></> : <Badge code={r.priority} />}</td><td className="px-2 py-3"><Clock r={r} /></td><td className="px-2 py-3">{day(r.referred_at)}<div className="text-soft">{r.acknowledged_at ? `Accepted ${ago(r.acknowledged_at)}` : "Not accepted yet"}</div></td></tr>)}
          </tbody></table></div>
        )}
      </div>
      <aside>
        <Section title="Follow-up dates">{d.follow_ups.length ? <ul>{d.follow_ups.map((f) => <li key={f.id} className="border-t border-line py-2"><Link to={`/legal/referrals/${f.referral_id}`} className="block hover:underline"><span className={clsx("num font-semibold", f.late && "text-madder-700")}>{day(f.due_on)}{f.late && ", late"}</span> <span className="num text-soft">{f.reference}</span><span className="block">{f.purpose}</span></Link></li>)}</ul> : <p className="text-soft">None set. Add one inside a case.</p>}</Section>
        <Section title="By status"><dl>{Object.entries(d.counts).sort((a, b) => b[1] - a[1]).map(([k, v]) => <div key={k} className="flex justify-between gap-3 border-t border-line py-1.5"><dt>{words(k)}</dt><dd className="num font-semibold">{v}</dd></div>)}</dl></Section>
        <p className="text-[14px] text-soft">The 7-day target is an internal service standard. It is not a legal deadline.</p>
      </aside>
    </div>
  );
}
