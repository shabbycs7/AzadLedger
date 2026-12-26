import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { BadgeCheck, Banknote, Briefcase, Check, FileText, HeartPulse, IdCard, Lock, type LucideIcon, School, ShieldPlus } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { day } from "../lib/format";
import { useMe } from "../Staff";
import { type Entry, Reach, Source } from "../ui/Directory";
import { Words } from "../ui/English";
import { Badge, Button, Empty, Field, FormDialog, Loading, Notice, problem, Problem } from "../ui/kit";

interface Step { code: string; title: string; what: string; office: string; status: string; note: string | null; due_on: string | null; waits_for: string | null }
interface Family { id: string; reference: string; district: string | null; status: string; danger: boolean; work: string | null; how: string | null; steps: Step[]; done: number; check_ins: boolean }
interface Data { items: Family[]; totals: { code: string; title: string; done: number }[] }
type Rec = Entry & { why: string[]; take_care: string[] };
interface Recs { groups: { need: string; title: string; items: Rec[] }[]; work_ideas: string[]; work_rule: string }

const ICON: Record<string, LucideIcon> = { HEALTH: HeartPulse, BIRTH: FileText, CNIC: IdCard, BISP: Banknote, JOB: Briefcase, SESSI: ShieldPlus, SCHOOL: School };
const SAY: Record<string, [string, "good" | "warn" | "bad" | undefined]> = { NOT_STARTED: ["Not started", undefined], IN_PROGRESS: ["Started", "warn"], WAITING_ON_SERVICE: ["Waiting for the office", "warn"], DONE: ["Done", "good"], NOT_POSSIBLE: ["Not possible now", "bad"] };
const CHECKS = ["No advance and no loan comes with the job.", "The employer does not keep the CNIC or any other paper.", "The wage and the pay day are written down.", "The money goes to the worker, not to a middleman.", "The worker can leave the job and the place at any time.", "No child has to work.", "The employer registers workers with SESSI."];

export default function Rehab() {
  const [pick, setPick] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["rehab"], queryFn: () => api.get<Data>("/rehab") });
  const first = q.data?.items[0]?.id;
  useEffect(() => { if (first) setPick((x) => x ?? first); }, [first]); // the chosen family stays chosen when the list changes
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const d = q.data;
  const f = d.items.find((x) => x.id === pick) ?? d.items[0];
  return (
    <>
      <h1 className="text-[28px] font-semibold leading-tight">Rehab support</h1>
      <p className="mb-4 max-w-[80ch] text-[16px] text-soft">What a family needs after it is free: papers, cash support, a safe job, social security and school. Choose a family and go down the list.</p>
      <dl className="mb-5 flex flex-wrap gap-x-7 gap-y-2 border-y border-line py-3">{d.totals.map((t) => <div key={t.code} className="flex items-baseline gap-2"><dd className="num text-[22px] font-semibold text-indigo-900">{t.done}</dd><dt className="text-soft">{t.title}</dt></div>)}</dl>
      {!f ? <Empty>No family has a support plan yet. A plan is made when a case is added.</Empty> : (
        <div className="grid gap-x-8 gap-y-5 xl:grid-cols-[270px_1fr]">
          <div>
            <label className="mb-1 block font-semibold xl:hidden" htmlFor="family">Family</label>
            <select id="family" className="field xl:hidden" value={f.id} onChange={(e) => setPick(e.target.value)}>{d.items.map((x) => <option key={x.id} value={x.id}>{x.reference}, {x.district ?? "district not given"} ({x.done} of {x.steps.length})</option>)}</select>
            <ul className="hidden max-h-[76vh] overflow-y-auto xl:block" aria-label="Families">{d.items.map((x) => <li key={x.id}><button type="button" aria-pressed={x.id === f.id} onClick={() => setPick(x.id)} className={clsx("mb-1 w-full rounded-md px-3 py-2 text-start", x.id === f.id ? "bg-indigo-900 text-white" : "hover:bg-mist")}><span className="num block font-semibold">{x.reference}</span><span className={clsx("block text-[14px]", x.id !== f.id && "text-soft")}>{[x.district, x.work].filter(Boolean).join(", ")}</span><span className="mt-1.5 flex gap-1" role="img" aria-label={`${x.done} of ${x.steps.length} steps done`}>{x.steps.map((s) => <span key={s.code} className={clsx("h-1.5 flex-1 rounded-full", s.status === "DONE" ? "bg-neem-600" : x.id === f.id ? "bg-white/35" : "bg-line")} />)}</span></button></li>)}</ul>
          </div>
          <FamilyPlan key={f.id} f={f} />
        </div>
      )}
    </>
  );
}

function FamilyPlan({ f }: { f: Family }) {
  const { can } = useMe();
  const cache = useQueryClient();
  const set = async (s: Step, status: string, note = "", due?: string) => { await api.post(`/rehab/${f.id}/steps/${s.code}`, { status, note, due_on: due || null }); await cache.invalidateQueries(); toast.success(`${s.title}: ${SAY[status][0].toLowerCase()}.`); };
  return (
    <div className="min-w-0">
      <div className="mb-2 flex flex-wrap items-center gap-3"><h2 className="text-[21px] font-semibold"><Link to={`/ops/cases/${f.id}?tab=support`} className="num text-indigo-700 underline">{f.reference}</Link> <span className="text-[16px] font-normal text-soft">{[f.district, f.work].filter(Boolean).join(", ")}</span></h2>{f.danger && <Badge tone="bad">Danger reported</Badge>}<span className="ms-auto font-medium">{f.done} of {f.steps.length} done</span></div>
      {f.how && <p className="mb-3 rounded-md bg-haldi-100/60 px-3 py-2 font-medium">{f.how}</p>}
      <h3 className="text-[18px] font-semibold">After-rescue checklist</h3>
      <ol className="mb-7">{f.steps.map((s) => {
        const Icon = ICON[s.code] ?? BadgeCheck;
        const ok = s.status === "DONE";
        return (
          <li key={s.code} className="grid grid-cols-[40px_1fr] gap-x-3 border-t border-line py-3.5 md:grid-cols-[40px_1fr_auto]">
            <span className={clsx("grid h-9 w-9 place-items-center rounded-full", ok ? "bg-neem-600 text-white" : s.waits_for ? "bg-mist text-soft" : "bg-indigo-100 text-indigo-900")}>{ok ? <Check size={20} aria-hidden /> : s.waits_for ? <Lock size={17} aria-hidden /> : <Icon size={19} aria-hidden />}</span>
            <div><p className="flex flex-wrap items-center gap-2 text-[17px] font-semibold">{s.title}<span className="text-[15px] font-normal text-soft">{s.office}</span><Badge tone={SAY[s.status]?.[1]}>{SAY[s.status]?.[0]}</Badge></p>
              {!ok && <p className="max-w-[72ch]">{s.what}</p>}
              {s.waits_for && !ok && <p className="font-medium text-haldi-800">First finish: {s.waits_for}.</p>}
              {s.note && <p className="mt-0.5 border-s-4 border-neem-600 ps-2"><Words>{s.note}</Words></p>}
              {s.due_on && <p className="text-soft">By {day(s.due_on)}</p>}
            </div>
            {can("rehab.write") && !s.waits_for && <div className="col-start-2 mt-2 flex flex-wrap items-start gap-2 md:col-start-3 md:mt-0">
              {s.status === "NOT_STARTED" && <Button small onClick={() => void set(s, "IN_PROGRESS").catch(problem)}>Start</Button>}
              {!ok && <FormDialog trigger={<Button small look="solid">Done</Button>} title={`${s.title}: done`} submit="Save" onSubmit={(x) => set(s, "DONE", String(x.get("note")))}><Field label="What happened?">{(i) => <textarea id={i} name="note" className="field" rows={2} required minLength={3} maxLength={1000} />}</Field></FormDialog>}
              <FormDialog trigger={<Button small look="quiet">Change</Button>} title={s.title} submit="Save" onSubmit={(x) => set(s, String(x.get("status")), String(x.get("note") ?? ""), String(x.get("due") ?? ""))}><Field label="Where is it now?">{(i) => <select id={i} name="status" className="field" defaultValue={s.status}>{Object.entries(SAY).map(([k, v]) => <option key={k} value={k}>{v[0]}</option>)}</select>}</Field><Field label="Note">{(i) => <textarea id={i} name="note" className="field" rows={2} maxLength={1000} />}</Field><Field label="Do it by">{(i) => <input id={i} name="due" type="date" className="field" defaultValue={s.due_on ?? ""} />}</Field></FormDialog>
            </div>}
          </li>);
      })}</ol>
      <Jobs f={f} />
      <JobCheck />
      <section className="mb-6"><h3 className="text-[18px] font-semibold">Stay in touch</h3><p className="mb-2 max-w-[72ch] text-soft">Ask after one, three and six months if the family is safe, paid and free of a new debt.</p>{f.check_ins ? <p><Badge tone="good">Planned</Badge> <Link to="/ops/followups" className="text-indigo-700 underline">See the follow-ups</Link></p> : can("rehab.write") && <Button look="solid" onClick={() => void api.post(`/rehab/${f.id}/check-ins`).then(() => cache.invalidateQueries()).then(() => toast.success("Three check-ins are in the follow-ups.")).catch(problem)}>Plan three check-ins</Button>}</section>
    </div>
  );
}

function Jobs({ f }: { f: Family }) {
  const { can } = useMe();
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["rehab-jobs", f.id], queryFn: () => api.get<Recs>(`/cases/${f.id}/recommendations`) });
  const [added, setAdded] = useState<string[]>([]);
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const jobs = q.data.groups.find((g) => g.need === "EMPLOYMENT")?.items ?? [];
  return (
    <section className="mb-7"><h3 className="text-[18px] font-semibold">Recommended jobs and training{f.district && ` near ${f.district}`}</h3>
      <Notice tone="warn"><strong>{q.data.work_rule}</strong></Notice>
      {q.data.work_ideas.length > 0 && <><p className="font-medium">Work that fits what they know</p><ul className="mb-3 list-disc ps-5">{q.data.work_ideas.map((x) => <li key={x}>{x}</li>)}</ul></>}
      {!jobs.length && <Empty>No job or course is listed for this district yet. An administrator can add one.</Empty>}
      <ul>{jobs.map((e) => <li key={e.id} className="grid gap-3 border-t border-line py-3 md:grid-cols-[1fr_auto]"><div><h4 className="text-[17px] font-semibold leading-snug">{e.name} <span className="text-[14px] font-normal text-soft">{[e.kind_name, e.district].filter(Boolean).join(", ")}</span></h4><p className="flex flex-wrap gap-x-3 text-neem-800">{e.why.map((w) => <span key={w}>{w}</span>)}</p>{e.about && <p className="max-w-[72ch]">{e.about}</p>}{e.details.pay && <p>Pay: {e.details.pay}.</p>}{e.take_care.map((w) => <p key={w} className="text-haldi-800">{w}</p>)}<Reach e={e} /><Source e={e} /></div>
        <div className="flex flex-col items-start gap-2 md:items-end">{e.is_example && <Badge tone="warn">Not confirmed yet</Badge>}{added.includes(e.id) ? <Badge tone="good">In the plan</Badge> : can("rehab.write") && <FormDialog trigger={<Button small look="solid">Add to the plan</Button>} title={`Ask ${e.name}?`} note="This adds a task to call them. The app contacts nobody." submit="Add to the plan" onSubmit={async (x) => { await api.post(`/cases/${f.id}/recommendations/${e.id}`, { need: "EMPLOYMENT", worker_agrees: x.get("yes") === "on", share_details: false, note: x.get("note"), days: 2 }); setAdded([...added, e.id]); await cache.invalidateQueries({ queryKey: ["followups"] }); toast.success("Added to the plan and to the follow-ups."); }}><label className="mb-3 flex gap-2"><input type="checkbox" name="yes" required className="mt-1" />The worker wants this and agrees that we ask</label><Field label="Note for the caller">{(i) => <textarea id={i} name="note" className="field" rows={2} />}</Field></FormDialog>}</div></li>)}</ul>
    </section>
  );
}

/** Seven questions before a family goes to a new employer. It judges nobody: it only shows what is still open. */
function JobCheck() {
  const [yes, setYes] = useState<string[]>([]);
  const left = CHECKS.length - yes.length;
  return (
    <section className="mb-7"><h3 className="text-[18px] font-semibold">Is this job safe? Check before the family says yes</h3>
      <ul className="mt-1">{CHECKS.map((c) => <li key={c}><label className="flex cursor-pointer items-start gap-3 border-t border-line py-2 text-[16px]"><input type="checkbox" className="mt-1 h-5 w-5" checked={yes.includes(c)} onChange={() => setYes(yes.includes(c) ? yes.filter((x) => x !== c) : [...yes, c])} />{c}</label></li>)}</ul>
      <p role="status" className={clsx("mt-2 rounded-md px-3 py-2 font-semibold", left ? "bg-haldi-100/60 text-haldi-800" : "bg-neem-100 text-neem-800")}>{left ? `${left} ${left === 1 ? "point is" : "points are"} still open. Ask the employer before the family goes.` : "All points are clear. Call the family after the first pay day."}</p>
    </section>
  );
}
