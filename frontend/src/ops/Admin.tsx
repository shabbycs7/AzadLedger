import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { moment, words } from "../lib/format";
import { useMe } from "../Staff";
import { Badge, Button, Field, FormDialog, Loading, Notice, problem, Problem, Section } from "../ui/kit";

const Title = ({ children, note }: { children: string; note?: string }) => <div className="mb-5"><h1 className="text-[26px] font-semibold">{children}</h1>{note && <p className="max-w-[75ch] text-soft">{note}</p>}</div>;
const Th = ({ h, end }: { h: string; end?: boolean }) => <th className={clsx("px-2 py-2 font-semibold", end ? "text-end" : "text-start")}>{h}</th>;

interface Run { id: string; case_id: string | null; reference: string | null; agent: string; name: string; mode: string; attempt: number; status: string; at: string; duration_ms: number | null; error: string | null }
export function AgentsPage() {
  const [agent, setAgent] = useState("");
  const q = useQuery({ queryKey: ["agents", agent], queryFn: () => api.get<{ items: Run[]; summary: { agent: string; name: string; runs: number; failed: number; avg_ms: number }[] }>(`/admin/agents${agent ? `?agent=${agent}` : ""}`) });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  return (
    <>
      <Title note="Every run is logged, including failed tries. Choose an agent to see only its runs.">Agent activity</Title>
      <table className="mb-8 w-full border-y-4 border-double border-indigo-900"><thead><tr className="border-b border-indigo-900 text-[14px]"><Th h="Agent" /><Th h="Runs" end /><Th h="Failed tries" end /><Th h="Average time" end /></tr></thead><tbody>
        {q.data.summary.map((s) => <tr key={s.agent} className={clsx("border-b border-line", agent === s.agent && "bg-indigo-100")}><td className="px-2 py-1"><button type="button" className="py-0.5 text-indigo-900 underline decoration-indigo-200 underline-offset-2" onClick={() => setAgent(agent === s.agent ? "" : s.agent)}>{s.name}</button></td><td className="num px-2 text-end">{s.runs}</td><td className={clsx("num px-2 text-end", s.failed > 0 && "font-semibold text-madder-700")}>{s.failed}</td><td className="num px-2 text-end">{s.avg_ms} ms</td></tr>)}
      </tbody></table>
      <Section title="Latest runs"><ul>{q.data.items.map((r) => <li key={r.id} className="flex flex-wrap items-baseline justify-between gap-2 border-t border-line py-1.5"><span>{r.name}{r.attempt > 1 && `, try ${r.attempt}`} {r.case_id && <Link to={`/ops/cases/${r.case_id}?tab=activity`} className="num text-indigo-700 underline">{r.reference}</Link>} <span className="text-soft">{r.error ?? r.mode}</span></span><span className="num text-[14px] text-soft">{moment(r.at)} <Badge code={r.status}>{r.status === "SUCCEEDED" ? "Done" : words(r.status)}</Badge></span></li>)}</ul></Section>
    </>
  );
}

export function AuditPage() {
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const q = useQuery({ queryKey: ["audit", page, action], queryFn: () => api.get<{ items: { id: number; at: string; actor: string; action: string; entity: string | null; case_id: string | null; details: Record<string, unknown> }[]; total: number; chain: { intact: boolean; checked: number; first_problem_id?: number } }>(`/admin/audit?page=${page}&action=${encodeURIComponent(action)}`) });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const c = q.data.chain;
  return (
    <>
      <Title note="Who did what, and when. Entries cannot be edited or deleted, and each one is linked to the one before it.">Audit history</Title>
      {c.intact ? <Notice>All {c.checked} linked entries checked. Nothing has been changed.</Notice> : <Notice tone="bad">Entry {c.first_problem_id} does not match its link. Someone may have changed the database directly. Tell your administrator now.</Notice>}
      <input className="field mb-3 max-w-xs" placeholder="Filter by action, such as consent" aria-label="Filter by action" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} />
      <div className="overflow-x-auto"><table className="w-full min-w-[720px] border-y border-indigo-900"><thead><tr className="border-b border-indigo-900 text-[14px]"><Th h="When" /><Th h="Who" /><Th h="Action" /><Th h="Details" /></tr></thead><tbody>{q.data.items.map((a) => <tr key={a.id} className="border-b border-line align-top"><td className="num whitespace-nowrap px-2 py-1.5">{moment(a.at)}</td><td className="px-2 py-1.5">{a.actor}</td><td className="px-2 py-1.5">{a.case_id ? <Link className="text-indigo-700 underline" to={`/ops/cases/${a.case_id}`}>{a.action}</Link> : a.action}</td><td className="max-w-[420px] break-words px-2 py-1.5 text-[13px] text-soft">{Object.entries(a.details).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(", ")}</td></tr>)}</tbody></table></div>
      <div className="mt-3 flex items-center justify-end gap-3"><Button disabled={page === 1} onClick={() => setPage(page - 1)}>Newer</Button><span className="num">Page {page} of {Math.max(1, Math.ceil(q.data.total / 50))}</span><Button disabled={page * 50 >= q.data.total} onClick={() => setPage(page + 1)}>Older</Button></div>
    </>
  );
}

interface U { id: string; name: string; email: string; role: string; role_name: string; active: boolean; last_login: string | null }
const ROLES = ["CASEWORKER", "INVESTIGATOR", "NGO_SUPERVISOR", "LEGAL_COORDINATOR", "ADMIN"]; // lawyers join only through their application
export function UsersPage() {
  const { me } = useMe();
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["users"], queryFn: () => api.get<U[]>("/admin/users") });
  const patch = async (id: string, body: unknown) => { try { await api.patch(`/admin/users/${id}`, body); toast.success("Access updated."); await cache.invalidateQueries({ queryKey: ["users"] }); } catch (e) { problem(e); } };
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  return (
    <>
      <div className="flex items-start justify-between"><Title note="Changing a role or switching off an account signs that person out at once.">Staff accounts</Title>
        <FormDialog trigger={<Button look="solid">Add a person</Button>} title="Add a person" submit="Create account" onSubmit={async (f) => { await api.post("/admin/users", { email: f.get("email"), full_name: f.get("name"), role: f.get("role"), password: f.get("password") }); toast.success("Account created."); await cache.invalidateQueries({ queryKey: ["users"] }); }}><Field label="Full name">{(i) => <input id={i} name="name" className="field" required minLength={2} />}</Field><Field label="Email">{(i) => <input id={i} name="email" type="email" className="field" required />}</Field><Field label="Role">{(i) => <select id={i} name="role" className="field">{ROLES.map((r) => <option key={r} value={r}>{words(r)}</option>)}</select>}</Field><Field label="First password" hint="At least 12 characters. Give it to them in person.">{(i) => <input id={i} name="password" type="password" minLength={12} className="field" required autoComplete="new-password" />}</Field></FormDialog></div>
      <div className="overflow-x-auto"><table className="w-full min-w-[720px] border-y-4 border-double border-indigo-900"><thead><tr className="border-b border-indigo-900 text-[14px]"><Th h="Name" /><Th h="Email" /><Th h="Role" /><Th h="Last sign-in" /><Th h="Access" /></tr></thead><tbody>{q.data.map((u) => <tr key={u.id} className={clsx("border-b border-line", !u.active && "text-soft")}><td className="px-2 py-2 font-medium">{u.name}</td><td className="px-2 py-2">{u.email}</td><td className="px-2 py-2">{u.id === me.id || u.role === "LAWYER" ? u.role_name : <select aria-label={`Role of ${u.name}`} className="field w-auto py-1" value={u.role} onChange={(e) => patch(u.id, { role: e.target.value })}>{ROLES.map((r) => <option key={r} value={r}>{words(r)}</option>)}</select>}</td><td className="num px-2 py-2">{u.last_login ? moment(u.last_login) : "Never"}</td><td className="px-2 py-2">{u.id === me.id ? "You" : <Button small onClick={() => patch(u.id, { active: !u.active })}>{u.active ? "Switch off" : "Switch on"}</Button>}</td></tr>)}</tbody></table></div>
    </>
  );
}

const LABEL: Record<string, string> = { priority_weights: "Priority weights", lawyer_followup: "Lawyer follow-up targets", retention: "Keeping closed cases", safety: "Immediate safety risk", duration: "How long it has gone on", vulnerability: "Vulnerability", severity: "Severity of exploitation", debt: "Reported debt (25 at most)", intervention: "Need for quick action", sla_days: "Days until a referral is overdue", reminder_day: "Day the lawyer is reminded", second_level_days: "Extra days until the second escalation", review_after_months: "Months until a deletion review" };
export function SystemPage() {
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["system"], queryFn: () => api.get<{ settings: { key: string; value: Record<string, number>; description: string }[]; services: Record<string, string | boolean> }>("/admin/system") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const s = q.data.services;
  return (
    <>
      <Title>Settings</Title>
      <Section title="Services in use" note="Changed in the file backend/.env, then restart the backend."><dl className="grid max-w-xl grid-cols-[180px_1fr] border-y border-line py-2">{([["Language model", s.language_model], ["Reading papers", s.reading_papers], ["Voice to text", s.voice_to_text], ["Dashboards", s.dashboards], ["Demo mode", s.demo_mode ? "On" : "Off"]] as const).map(([k, v]) => <div key={k} className="contents"><dt className="text-soft">{k}</dt><dd>{String(v)}</dd></div>)}</dl></Section>
      <div className="grid gap-8 md:grid-cols-2">
        {q.data.settings.map((x) => (
          <Section key={x.key} title={LABEL[x.key]} note={x.description}>
            <form onSubmit={async (e) => { e.preventDefault(); const f = new FormData(e.currentTarget); const value = Object.fromEntries(Object.keys(x.value).map((k) => { return [k, Number(f.get(k))]; })); try { await api.put(`/admin/settings/${x.key}`, { value }); toast.success("Settings saved."); await cache.invalidateQueries({ queryKey: ["system"] }); } catch (err) { problem(err); } }}>
              {Object.entries(x.value).map(([k, v]) => <label key={k} className="flex items-center justify-between gap-4 border-t border-line py-1.5"><span>{LABEL[k]}</span><input name={k} defaultValue={v} type="number" min={0} required className="field num w-24 text-end" /></label>)}
              <Button type="submit" className="mt-2">Save</Button>
            </form>
          </Section>
        ))}
      </div>
    </>
  );
}
