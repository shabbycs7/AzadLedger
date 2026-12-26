import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ChevronDown, ChevronRight, ClipboardCheck, Clock, type LucideIcon, Scale, ShieldAlert, Siren } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import { api } from "../lib/api";
import { ago, rs, words } from "../lib/format";
import type { CaseRow, Review } from "../lib/types";
import { useMe } from "../Staff";
import { useSafetyCount } from "./Safety";
import { Badge, Button, Empty, Loading, problem, Problem, Section } from "../ui/kit";

interface Stats { total: number; open: number; pending_review: number; critical: number; high: number; awaiting_verification: number; need_legal: number; with_lawyers: number; overdue_followups: number; rehabilitation: number; reviews_pending: number; start_dates_unconfirmed: number; debt: { cases_with_records: number; cases_with_differences: number; total_difference: string }; claims: Record<string, number>; by_status: Record<string, number>; by_priority: Record<string, number>; by_district: Record<string, number>; by_work: Record<string, number>; by_month: { month: string; count: number }[] }

const INK = "#3a4ba3";
const tip = { contentStyle: { border: "1px solid #d8dcea", borderRadius: 4, fontSize: 14, color: "#1c2138" }, cursor: { fill: "#eceff7" } };

function AsTable({ rows, head }: { rows: [string, number][]; head: [string, string] }) {
  return (
    <details className="mt-1 text-[14px]">
      <summary className="cursor-pointer text-indigo-700">Show as table</summary>
      <table className="mt-1 w-full"><thead><tr className="text-start text-soft"><th className="text-start font-medium">{head[0]}</th><th className="text-end font-medium">{head[1]}</th></tr></thead><tbody>{rows.map(([k, v]) => <tr key={k} className="border-t border-line"><td>{k}</td><td className="num text-end">{v}</td></tr>)}</tbody></table>
    </details>
  );
}

function Bars({ title, data, unit }: { title: string; data: [string, number][]; unit: string }) {
  if (!data.length) return <div><h3 className="font-semibold">{title}</h3><p className="text-soft">Nothing to show yet.</p></div>;
  return (
    <div>
      <h3 className="mb-1 font-semibold">{title}</h3>
      <ResponsiveContainer width="100%" height={data.length * 30 + 8}>
        <BarChart data={data.map(([name, value]) => ({ name, value }))} layout="vertical" margin={{ left: 0, right: 34, top: 0, bottom: 0 }}>
          <XAxis type="number" hide domain={[0, "dataMax"]} />
          <YAxis type="category" dataKey="name" width={148} tickLine={false} axisLine={false} tick={{ fontSize: 14, fill: "#1c2138" }} />
          <Tooltip {...tip} formatter={(v) => [v as number, unit]} />
          <Bar dataKey="value" fill={INK} barSize={14} radius={[0, 4, 4, 0]} isAnimationActive={false}><LabelList dataKey="value" position="right" fill="#1c2138" fontSize={14} /></Bar>
        </BarChart>
      </ResponsiveContainer>
      <AsTable rows={data} head={["Group", unit]} />
    </div>
  );
}

const sorted = (o: Record<string, number>, label = words): [string, number][] => Object.entries(o).sort((a, b) => b[1] - a[1]).map(([k, v]) => [label(k), v]);

export default function Overview() {
  const { me, can } = useMe();
  const cache = useQueryClient();
  const s = useQuery({ queryKey: ["stats"], queryFn: () => api.get<Stats>("/stats") });
  const rev = useQuery({ queryKey: ["reviews", "PENDING"], queryFn: () => api.get<Review[]>("/reviews") });
  const top = useQuery({ queryKey: ["cases", "top"], queryFn: () => api.get<{ items: CaseRow[] }>("/cases?sort=priority&size=6") });
  const safety = useSafetyCount();
  const [days, setDays] = useState(0);
  const [busy, setBusy] = useState(false);
  if (s.isLoading) return <Loading />;
  if (s.error || !s.data) return <Problem error={s.error} />;
  const d = s.data;
  const run = async () => {
    setBusy(true);
    try {
      const r = await api.post("/monitoring/run", { simulate_days_ahead: days });
      toast.success(r.referrals_with_action.length ? `Follow-up check done. ${r.referrals_with_action.length} referral(s) needed attention.` : "Follow-up check done. Nothing new is late.");
      await cache.invalidateQueries();
    } catch (e) {
      problem(e);
    }
    setBusy(false);
  };
  // The register reads like an account book: a line for each count, and every line opens the matching list.
  const register: { label: string; value: number | string; to?: string; note?: string }[][] = [
    [
      { label: "All cases", value: d.total, to: "/ops/cases" }, { label: "Open cases", value: d.open }, { label: "Waiting for human review", value: d.pending_review, to: "/ops/reviews" }, { label: "Critical priority", value: d.critical, to: "/ops/cases?priority=CRITICAL" },
      { label: "High priority", value: d.high, to: "/ops/cases?priority=HIGH" }, { label: "Facts not yet checked by a person", value: d.awaiting_verification, note: "cases" }, { label: "Start of work not confirmed", value: d.start_dates_unconfirmed, note: "cases" },
    ],
    [
      { label: "Ready for legal referral", value: d.need_legal, to: "/ops/cases?status=APPROVED_FOR_LEGAL_REFERRAL" }, { label: "With lawyers", value: d.with_lawyers, to: "/ops/cases?status=REFERRED_TO_LEGAL" }, { label: "Lawyer follow-ups overdue", value: d.overdue_followups, to: can("referral.read_all") ? "/legal" : undefined },
      { label: "Receiving rehabilitation support", value: d.rehabilitation }, { label: "Cases with money records", value: d.debt.cases_with_records }, { label: "Cases with debt differences", value: d.debt.cases_with_differences }, { label: "Claimed debt minus recorded entries", value: rs(d.debt.total_difference) },
    ],
  ];
  const tiles: { n: number; title: string; text: string; to: string; icon: LucideIcon; hot?: boolean }[] = [
    { n: d.critical, title: "Urgent", text: "People who may be in danger", to: "/ops/cases?priority=CRITICAL", icon: Siren, hot: true },
    { n: d.reviews_pending, title: "To decide", text: "A person must say yes or no", to: "/ops/reviews", icon: ClipboardCheck },
    { n: d.need_legal, title: "Ready for a lawyer", text: "Checked. Choose a lawyer", to: "/ops/cases?status=APPROVED_FOR_LEGAL_REFERRAL", icon: Scale },
    { n: d.overdue_followups, title: "Lawyer is late", text: "No action within 7 days", to: can("referral.read_all") ? "/legal" : "/ops/cases?status=REFERRED_TO_LEGAL", icon: Clock },
  ];
  return (
    <>
      <h1 className="text-[28px] font-semibold leading-tight">Today</h1>
      <p className="mb-5 text-[16px] text-soft">{d.open} open {d.open === 1 ? "case" : "cases"}. Start with what is at the top.</p>
      {Boolean(safety.data?.new) && <Link to="/ops/safety" className="mb-4 flex items-center gap-3 rounded-xl bg-madder-700 px-4 py-3.5 text-white hover:bg-madder-800"><ShieldAlert size={30} aria-hidden className="shrink-0" /><span><span className="block text-[19px] font-semibold">{safety.data!.new === 1 ? "A family says it is being threatened" : `${safety.data!.new} families say they are being threatened`}</span><span className="block">Open Family safety and take responsibility now.</span></span></Link>}
      <div className="mb-8 grid grid-cols-2 gap-3 xl:grid-cols-4">
        {tiles.map((x) => (
          <Link key={x.title} to={x.to} className={clsx("rounded-xl border-2 p-4", x.n && x.hot ? "border-madder-700 bg-madder-50 hover:bg-madder-100" : x.n ? "border-indigo-900 hover:bg-indigo-50" : "border-line text-soft hover:bg-mist")}>
            <div className="flex items-center justify-between"><span className={clsx("num text-[40px] font-semibold leading-none", x.n && (x.hot ? "text-madder-700" : "text-indigo-900"))}>{x.n}</span><x.icon size={28} aria-hidden className={x.n ? (x.hot ? "text-madder-700" : "text-indigo-700") : ""} /></div>
            <div className="mt-2 text-[18px] font-semibold text-ink">{x.title}</div><div className="leading-snug text-soft">{x.text}</div>
          </Link>
        ))}
      </div>
      <Section title="Do these next" action={<Link to="/ops/reviews" className="text-indigo-700 underline">See all</Link>}>
        {rev.data?.length ? (
          <ul className="grid gap-2">
            {rev.data.slice(0, 6).map((r) => (
              <li key={r.id}>
                <Link to={r.type === "EXTERNAL_SUBMISSION" && can("referral.read_all") ? `/legal/referrals/${r.context.referral_id}` : `/ops/cases/${r.case_id}`} className={clsx("flex items-center justify-between gap-3 rounded-lg border-2 px-4 py-3", r.type === "URGENT_SAFETY" ? "border-madder-700 bg-madder-50 hover:bg-madder-100" : "border-line hover:border-indigo-600 hover:bg-indigo-50")}>
                  <span><span className="block text-[17px] font-semibold leading-snug">{r.title}</span><span className="text-soft"><span className="num">{r.reference}</span>, {ago(r.created_at)}</span></span>
                  <span className="flex shrink-0 items-center gap-1 font-semibold text-indigo-700">Open<ChevronRight size={18} aria-hidden /></span>
                </Link>
              </li>
            ))}
          </ul>
        ) : <Empty>Nothing is waiting for you.</Empty>}
      </Section>
      <Section title="Cases that need attention first" action={<Link to="/ops/cases?sort=priority" className="text-indigo-700 underline">All cases</Link>}>
        <ul className="grid gap-2 md:grid-cols-2">
          {top.data?.items.map((c) => <li key={c.id}><Link to={`/ops/cases/${c.id}`} className="flex items-center justify-between gap-2 rounded-lg border-2 border-line px-4 py-3 hover:border-indigo-600 hover:bg-indigo-50"><span><span className="block text-[17px] font-semibold">{c.worker.display_name}</span><span className="text-soft"><span className="num">{c.reference}</span>, {words(c.work_type).toLowerCase()} in {c.district ?? "unknown district"}</span></span><Badge code={c.priority} /></Link></li>)}
        </ul>
      </Section>
      <details className="group border-t-2 border-indigo-900 pt-3">
        <summary className="flex cursor-pointer list-none items-center gap-2 text-[18px] font-semibold">Numbers and charts<ChevronDown size={20} aria-hidden className="group-open:rotate-180" /></summary>
        <div className="mt-4">
          <div className="mb-8 grid gap-x-8 border-y-4 border-double border-indigo-900 py-1 sm:grid-cols-2">
            {register.map((col, i) => (
              <dl key={i}>
                {col.map((r) => {
                  const row = <><dt>{r.label}</dt><dd className="num shrink-0 text-end text-[19px] font-semibold">{r.value}{r.note && <span className="ms-1 text-[13px] font-normal text-soft">{r.note}</span>}</dd></>;
                  return r.to ? <Link key={r.label} to={r.to} className="flex items-baseline justify-between gap-3 border-b border-line px-1 py-1.5 last:border-0 hover:bg-indigo-50">{row}</Link> : <div key={r.label} className="flex items-baseline justify-between gap-3 border-b border-line px-1 py-1.5 last:border-0">{row}</div>;
                })}
              </dl>
            ))}
          </div>
      <Section title="Patterns" note="Counts of reported cases. They show where reports come from, not how common bonded labour is.">
            <div className="grid gap-8 md:grid-cols-2 xl:grid-cols-4">
              <Bars title="Where cases are now" data={sorted(d.by_status)} unit="cases" />
              <Bars title="Facts by status" data={sorted(d.claims)} unit="facts" />
              <Bars title="Reports by district" data={sorted(d.by_district, (k) => k ?? "").slice(0, 8)} unit="cases" />
              <div>
                <h3 className="mb-1 font-semibold">Reports by month</h3>
                <ResponsiveContainer width="100%" height={210}>
                  <BarChart data={d.by_month} margin={{ left: -22, right: 4, top: 18, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#e4e7f1" />
                    <XAxis dataKey="month" tickLine={false} axisLine={{ stroke: "#d8dcea" }} tick={{ fontSize: 13, fill: "#565d78" }} tickFormatter={(m: string) => new Date(`${m}-01`).toLocaleDateString("en-GB", { month: "short" })} />
                    <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 13, fill: "#565d78" }} />
                    <Tooltip {...tip} formatter={(v) => [v as number, "reports"]} />
                    <Bar dataKey="count" barSize={22} radius={[4, 4, 0, 0]} isAnimationActive={false}>{d.by_month.map((m) => <Cell key={m.month} fill={INK} />)}</Bar>
                  </BarChart>
                </ResponsiveContainer>
                <AsTable rows={d.by_month.map((m) => [m.month, m.count])} head={["Month", "Reports"]} />
              </div>
            </div>
          </Section>
    
          {can("monitoring.run") && (
            <Section title="Check for late lawyers now" note="This also runs by itself every 30 minutes.">
              <div className="flex flex-wrap items-center gap-2">
                {me.demo_mode && <label className="text-[14px] text-soft">Pretend it is <select className="rounded border border-line px-1 py-1 text-ink" value={days} onChange={(e) => setDays(Number(e.target.value))}>{[0, 4, 7, 10].map((n) => <option key={n} value={n}>{n ? `${n} days later` : "today"}</option>)}</select></label>}
                <Button onClick={run} busy={busy}>Check now</Button>
              </div>
            </Section>
          )}
        </div>
      </details>
    </>
  );
}
