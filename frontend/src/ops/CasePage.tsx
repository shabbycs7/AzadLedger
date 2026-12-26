import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Check, Eye, FileText, Mic as MicIcon, RefreshCw } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { ago, day, LANG_NAME, moment, rs, span, words } from "../lib/format";
import type { CaseDetail, Claim, Evidence, Person, TimelineEvent, Txn } from "../lib/types";
import { useMe } from "../Staff";
import { English, foreign, langOf, Words } from "../ui/English";
import { Badge, Button, Empty, Field, FormDialog, Loading, Notice, Original, problem, Problem, Section, Tabs } from "../ui/kit";
import { DebtReport, ProvisionList } from "../ui/reports";
import { Mic } from "../ui/Voice";
import { type Contact, MapLink } from "./Safety";
import { CaseFollowUps, LegalDocument, PaperText, ReadableSummary, Recommendations, SevenSources } from "./CaseExtras";
import { LawyerChoice } from "./LawyerChoice";
import { DecideButtons } from "./Reviews";

const str = (f: FormData, k: string) => (f.get(k) as string)?.trim() || null;
const Opt = ({ list, blank }: { list: string[]; blank?: string }) => <>{blank !== undefined && <option value="">{blank}</option>}{list.map((x) => <option key={x} value={x}>{words(x)}</option>)}</>;

export default function CasePage() {
  const { id } = useParams();
  const [p, setP] = useSearchParams();
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["case", id], queryFn: () => api.get<CaseDetail>(`/cases/${id}`), refetchInterval: (x) => (x.state.data?.status === "AI_PROCESSING" ? 2000 : false) });
  const reload = () => cache.invalidateQueries();
  const save = async (work: Promise<unknown>, said: string) => {
    try {
      await work;
      toast.success(said);
      await reload();
    } catch (e) {
      problem(e);
    }
  };
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <Problem error={q.error} />;
  const c = q.data;
  const base = `/cases/${c.id}`;
  const pending = c.reviews.filter((r) => r.status === "PENDING");
  const open = c.conflicts.filter((x) => x.status !== "CLARIFIED").length;
  const props = { c, base, save, reload };
  const tab = p.get("tab") ?? "summary";
  return (
    <>
      <Head {...props} />
      <Journey c={c} />
      <NextStep c={c} pending={pending} reload={reload} go={(t) => setP({ tab: t }, { replace: true })} />
      <Tabs value={tab} onChange={(t) => setP({ tab: t }, { replace: true })} items={[
        { id: "summary", label: "The story", body: <Summary {...props} /> },
        { id: "timeline", label: "Work history", body: <Timeline {...props} /> },
        { id: "evidence", label: "Papers", count: c.evidence.length, body: <EvidenceTab {...props} /> },
        { id: "money", label: "Debt and pay", count: c.debt?.discrepancies.length ?? 0, warn: true, body: <Money {...props} /> },
        { id: "claims", label: "Facts to check", count: open, warn: true, body: <><SevenSources c={c} base={base} save={save} /><h2 className="mb-1 text-[17px] font-semibold">Each fact on its own</h2><Claims {...props} />{c.conflicts.length > 0 && <Section className="mt-10" title="Where accounts differ"><Conflicts {...props} /></Section>}</> },
        { id: "legal", label: "Lawyer", body: <LegalTab {...props} /> },
        { id: "support", label: "Support", count: c.rehabilitation?.tasks.filter((t) => !["DONE", "NOT_POSSIBLE"].includes(t.status)).length ?? 0, body: <Support {...props} /> },
        { id: "followups", label: "Follow-ups", body: <CaseFollowUps c={c} base={base} /> },
        { id: "activity", label: "What was done", body: <Activity id={c.id} /> },
      ]} />
    </>
  );
}

const JOURNEY: [string, string[]][] = [["Story received", ["SUBMITTED"]], ["Prepared by the agents", ["AI_PROCESSING"]], ["Verified by a person", ["AWAITING_HUMAN_REVIEW", "UNDER_INVESTIGATION"]], ["With a lawyer", ["APPROVED_FOR_LEGAL_REFERRAL", "REFERRED_TO_LEGAL"]], ["Support for the family", ["IN_REHABILITATION"]], ["Finished", ["CLOSED"]]];
function Journey({ c }: { c: CaseDetail }) {
  const at = JOURNEY.findIndex(([, s]) => s.includes(c.status));
  const seen = new Set(c.history.map((h) => h.to));
  return (
    <ol className="mb-4 flex overflow-x-auto" aria-label="Where this case is">
      {JOURNEY.map(([label, s], i) => {
        const done = i < at && s.some((x) => seen.has(x)) || c.status === "CLOSED" && i === at;
        return <li key={label} aria-current={i === at ? "step" : undefined} className="relative min-w-[120px] flex-1 pe-2"><span aria-hidden className={clsx("absolute start-8 top-[13px] h-0.5 w-[calc(100%-2rem)]", i < at ? "bg-indigo-900" : "bg-line", i === JOURNEY.length - 1 && "hidden")} /><span className={clsx("relative grid size-7 place-items-center rounded-full border-2", done ? "border-indigo-900 bg-indigo-900 text-white" : i === at ? "border-madder-700 bg-white" : "border-line bg-white")}>{done ? <Check size={16} aria-hidden /> : i === at ? <span className="size-3 rounded-full bg-madder-700" /> : null}</span><span className={clsx("mt-1 block pe-2 text-[14px] leading-tight", i === at ? "font-semibold" : "text-soft")}>{label}</span></li>;
      })}
    </ol>
  );
}

/** One plain sentence about what to do now, with the button that does it. */
function NextStep({ c, pending, reload, go }: { c: CaseDetail; pending: CaseDetail["reviews"]; reload: () => Promise<void>; go: (tab: string) => void }) {
  const [title, text, tab, button] = ({
    AI_PROCESSING: ["The agents are preparing this case", `${c.run?.step ? `Now: ${words(c.run.step).toLowerCase()}. ` : ""}This page updates by itself.`],
    SUBMITTED: ["The agents are preparing this case", "This page updates by itself."],
    UNDER_INVESTIGATION: ["More checking is needed", "Fill in what is missing, then press “Prepare for review again” above.", "claims", "See facts to check"],
    APPROVED_FOR_LEGAL_REFERRAL: ["Send it to a lawyer", "A person has checked this case. Choose a lawyer now.", "legal", "Choose a lawyer"],
    REFERRED_TO_LEGAL: ["A lawyer has this case", c.referral ? `${c.referral.lawyer?.name ?? "No lawyer chosen yet"}. ${c.referral.days_without_action} of ${c.referral.sla_days} days since the last action.` : "", "legal", "See the lawyer's progress"],
    IN_REHABILITATION: ["Help the family with the next steps", "Work through the support plan.", "support", "Open the support plan"],
    CLOSED: ["This case is finished", c.closure_reason ?? ""],
  } as Record<string, [string, string, string?, string?]>)[c.status] ?? ["", ""];
  if (!pending.length && !title) return null;
  return (
    <section aria-label="What to do now" className={clsx("mb-5 rounded-xl border-2 p-4", pending.some((r) => r.type === "URGENT_SAFETY") ? "border-madder-700 bg-madder-50" : "border-indigo-900 bg-indigo-50")}>
      <h2 className="text-[14px] font-semibold text-soft">What to do now</h2>
      {pending.length ? pending.map((r) => <div key={r.id} className="flex flex-wrap items-center justify-between gap-3 py-1"><div className="max-w-[75ch]"><p className="text-[19px] font-semibold leading-snug">{r.title}</p><p>{r.reason}</p></div><DecideButtons r={r} onDone={reload} /></div>)
        : <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-[19px] font-semibold leading-snug">{title}</p><p>{text}</p></div>{tab && <Button look="solid" onClick={() => go(tab)} className="py-2">{button}</Button>}</div>}
    </section>
  );
}

/** Where the threatened family is now. Only for the person who accepted the alert. */
function SafetyPlace({ a }: { a: NonNullable<CaseDetail["safety"]> }) {
  const [at, setAt] = useState<Contact["location"]>(null);
  return (
    <Notice>
      <strong>The family shared its current location.</strong>{" "}
      {a.accepted_by_me ? (at ? <span className="mt-2 flex flex-wrap items-center gap-3"><MapLink at={at} /><span className="text-soft">Sent {moment(at.at)}</span></span> : <Button small onClick={() => void api.post<Contact>(`/safety/alerts/${a.id}/contact`).then((x) => setAt(x.location)).catch(problem)}>Show the location</Button>)
        : <>{a.accepted_by ? `${a.accepted_by} accepted this alert, so only ${a.accepted_by} can open it.` : "It opens for the person who takes responsibility."} <Link to="/ops/safety" className="font-semibold text-indigo-700 underline">Open Family safety</Link></>}
    </Notice>
  );
}

interface P { c: CaseDetail; base: string; save: (w: Promise<unknown>, said: string) => Promise<void>; reload: () => Promise<void> }

function Head({ c, base, save, reload }: P) {
  const { can } = useMe();
  const staff = useQuery({ queryKey: ["staff"], queryFn: () => api.get<Person[]>("/staff"), enabled: can("case.assign") });
  const [who, setWho] = useState<Record<string, string | null> | null>(null);
  useEffect(() => { if (!who) return; const t = setTimeout(() => setWho(null), 60_000); return () => clearTimeout(t); }, [who]); // hides itself again after a minute
  return (
    <div className="mb-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2"><h1 className="num text-[28px] font-semibold leading-tight">{c.reference}</h1><Badge code={c.priority} /><Badge code={c.status} />{c.protected && <Badge tone="bad">Protected family</Badge>}</div>
          <p className="text-soft">{c.worker.display_name}, {words(c.work_type).toLowerCase()} in {c.district ?? "district not given"}. Reported {day(c.submitted_at)} in {LANG_NAME[c.complaint.language]}.</p>
          <p className="num text-soft">{c.worker.ledger_id}. {c.worker.identity_label}. <strong className={clsx(c.worker.safe_contact === "DO_NOT_CONTACT" && "text-madder-700")}>{words(c.worker.safe_contact)}.</strong></p>
        </div>
        <div className="flex flex-wrap gap-2">
          {can("worker.identity.view") && (c.worker.has_name || c.worker.has_phone) && (
            <FormDialog trigger={<Button><Eye size={16} aria-hidden />Show identity</Button>} title="Show the worker's identity" note="This is recorded in the audit history with your name and reason. It hides again after one minute." submit="Show for one minute" onSubmit={async (f) => setWho(await api.post(`${base}/unmask`, { reason: f.get("reason") }))}>
              <Field label="Why do you need it?">{(i) => <input id={i} name="reason" className="field" required minLength={5} autoFocus />}</Field>
            </FormDialog>
          )}
          {can("case.assign") && (
            <FormDialog trigger={<Button>{c.assigned_to ? `Assigned to ${c.assigned_to.name}` : "Assign"}</Button>} title="Assign this case" submit="Save" onSubmit={async (f) => { await api.post(`${base}/assign`, { user_id: str(f, "user") }); toast.success("Assignment saved."); await reload(); }}>
              <Field label="Staff member">{(i) => <select id={i} name="user" className="field" defaultValue={c.assigned_to?.id ?? ""}><option value="">Nobody</option>{staff.data?.map((s) => <option key={s.id} value={s.id}>{s.name}, {s.role_name}</option>)}</select>}</Field>
            </FormDialog>
          )}
          {can("case.write") && c.status !== "AI_PROCESSING" && <Button onClick={() => save(api.post(`${base}/refresh`), "The agents have updated their analysis.")}><RefreshCw size={16} aria-hidden />Update analysis</Button>}
          {can("case.write") && c.status === "UNDER_INVESTIGATION" && <Button look="solid" onClick={() => save(api.post(`${base}/run-agents`), "The agents have started. A new review will follow.")}>Prepare for review again</Button>}
          {can("case.close") && c.status !== "CLOSED" && (
            <FormDialog trigger={<Button>Close case</Button>} title="Close this case" note="Close it only when the worker agrees or support is finished." submit="Close case" look="danger" onSubmit={async (f) => { await api.post(`${base}/close`, { reason: f.get("reason") }); toast.success("Case closed."); await reload(); }}>
              <Field label="Reason">{(i) => <textarea id={i} name="reason" className="field" rows={3} required minLength={10} />}</Field>
            </FormDialog>
          )}
        </div>
      </div>
      {c.protected && <Notice tone="bad"><strong>This family is or was threatened.</strong> The name and the place open only for the person assigned to the case and for supervisors, and every opening is recorded. <Link to="/ops/safety" className="font-semibold text-indigo-700 underline">Family safety</Link></Notice>}
      {c.safety?.has_location && can("case.write") && <SafetyPlace a={c.safety} />}
      {who && <Notice tone="warn"><strong>Identity shown for one minute.</strong> Name: {who.full_name ?? who.alias ?? "not given"}. Phone: <span className="num">{who.phone ?? "not given"}</span>. CNIC: <span className="num">{who.cnic ?? "not recorded"}</span>. Exact place: {who.exact_location ?? "not recorded"}. <Button small look="quiet" onClick={() => setWho(null)}>Hide now</Button></Notice>}
    </div>
  );
}

function Summary({ c, base, save }: P) {
  const { can } = useMe();
  const k = c.complaint;
  return (
    <>
    <ReadableSummary c={c} base={base} />
    <div className="grid gap-8 xl:grid-cols-[1.4fr_1fr]">
      <div>
        <Section title="In the worker's own words" note={k.original_statement ? `Original in ${LANG_NAME[langOf(k.original_statement, k.language) as keyof typeof LANG_NAME]}. This text is never changed.` : undefined}>
          {k.original_statement ? <Original bare lang={k.language} className="border-s-4 border-indigo-900 bg-indigo-50 px-4 py-3">{k.original_statement}</Original> : <Empty>The worker did not write a statement. Check Evidence for a voice recording.</Empty>}
          {k.original_statement && (k.language !== "en" || foreign(k.original_statement)) && (
            <div className="mt-3">
              <div className="flex items-center justify-between"><h3 className="font-semibold">English <Badge tone={k.translation ? "neutral" : "warn"}>{words(k.translation_status)}</Badge></h3>
                {can("case.write") && <FormDialog wide trigger={<Button small>{k.translation ? "Edit translation" : "Add translation"}</Button>} title="English translation" submit="Save translation" onSubmit={async (f) => { await save(api.put(`${base}/translation`, { body: f.get("body") }), "Translation saved."); }}><Original bare lang={k.language} className="mb-3 max-h-40 overflow-y-auto bg-indigo-50 p-3">{k.original_statement}</Original><Field label="Translation" hint="Translate what was said. Do not add or explain.">{(i) => <textarea id={i} name="body" className="field" rows={6} required defaultValue={k.translation ?? ""} />}</Field></FormDialog>}</div>
              {k.translation ? <p className="mt-1 max-w-[75ch]">{k.translation}</p> : <English text={k.original_statement} lang={k.language} />}
            </div>
          )}
        </Section>
        <Section title="All answers" note={k.channel === "STAFF_ASSISTED" ? "Filled in together with a staff member." : undefined}>
          {[["Story", 1], ["Work history", 2], ["Help and permission", 4]].map(([h, n]) => { const list = k.answers.filter((x) => x.step === n); return list.length ? <details key={n} open={n === 1} className="group border-t border-line"><summary className="cursor-pointer py-2 font-semibold">{h} <span className="num font-normal text-soft">{list.length}</span></summary><dl className="grid gap-x-6 pb-2 sm:grid-cols-2">{list.map((x) => <div key={x.key} className="flex justify-between gap-3 border-b border-line py-1"><dt className="text-soft">{x.label}</dt><dd className={clsx("text-end font-medium", x.value === "Does not know" && "text-soft")}><Words lang={k.language}>{x.value}</Words></dd></div>)}</dl></details> : null; })}
        </Section>
        <Section title="Summary the worker checked" note="Built only from the worker's answers, before sending."><p className="max-w-[75ch]">{k.summary_en}</p>{k.correction_note && <div className="mt-2 max-w-[75ch]"><strong>The worker added:</strong> <Words lang={k.language}>{k.correction_note}</Words></div>}</Section>
        <Section title="Not known yet" note="Missing information does not count against the worker.">{k.missing.length ? <ul className="flex flex-wrap gap-2">{k.missing.map((m) => <li key={m.key} className="rounded-sm bg-mist px-2 py-1">{m.label}</li>)}</ul> : <p>The main questions are answered.</p>}</Section>
        <Section title="Staff notes">
          {can("case.write") && <form className="mb-3 flex items-center gap-2" onSubmit={(e) => { e.preventDefault(); const f = e.currentTarget; void save(api.post(`${base}/notes`, { body: new FormData(f).get("body") }), "Note added.").then(() => f.reset()); }}><input id="case-note" name="body" type="text" className="field" placeholder="Write or speak a note for the team" aria-label="New note" required /><Mic id="case-note" label="New note" /><Button type="submit">Add note</Button></form>}
          {c.notes.length ? <ul>{c.notes.map((n) => <li key={n.id} className="border-t border-line py-2"><div className="max-w-[80ch]"><Words>{n.body}</Words></div><p className="text-[13px] text-soft">{n.author.name}, {moment(n.at)}</p></li>)}</ul> : <p className="text-soft">No notes yet.</p>}
        </Section>
      </div>
      <div>
        {c.assessment && (
          <Section title="Why this priority" note={c.assessment.explanation} action={can("case.assign") && <FormDialog trigger={<Button small>Change level</Button>} title="Change the priority level" submit="Save level" onSubmit={async (f) => { await save(api.post(`${base}/priority`, { level: f.get("level"), reason: f.get("reason") }), "Priority changed."); }}><Field label="Level">{(i) => <select id={i} name="level" className="field" defaultValue={c.priority}><Opt list={["CRITICAL", "HIGH", "MEDIUM", "ROUTINE"]} /></select>}</Field><Field label="Reason">{(i) => <textarea id={i} name="reason" className="field" rows={3} required minLength={10} />}</Field></FormDialog>}>
            <table className="w-full"><caption className="sr-only">Priority points</caption><tbody>
              {c.assessment.factors.map((x) => <tr key={x.key} className="border-t border-line align-top"><td className="py-1.5 pe-3"><div className="font-medium">{x.name}</div><div className="text-[14px] text-soft">{x.reasons.join(" ")}</div></td><td className="num whitespace-nowrap py-1.5 text-end"><strong>{x.points}</strong> <span className="text-soft">of {x.weight}</span><div className="mt-1 h-1.5 w-20 bg-line" aria-hidden><div className="h-full bg-indigo-600" style={{ width: `${x.value * 100}%` }} /></div></td></tr>)}
              <tr className="border-t-4 border-double border-indigo-900 font-semibold"><td className="py-1.5">Total</td><td className="num py-1.5 text-end">{c.assessment.score} of 100</td></tr>
            </tbody></table>
          </Section>
        )}
        <Section title="Consent" action={can("case.write") && <FormDialog trigger={<Button small>Record consent</Button>} title="Record the worker's decision" note="Only record what the worker told you, after explaining it in their language." submit="Save" onSubmit={async (f) => { await save(api.post(`${base}/consents`, { scope: f.get("scope"), granted: f.get("granted") === "yes", method: f.get("method"), purpose: f.get("purpose") }), "Consent recorded."); }}>
          <Field label="About">{(i) => <select id={i} name="scope" className="field"><option value="SHARE_WITH_LEGAL_TEAM">Sharing the case with our lawyers</option><option value="SHARE_IDENTITY_WITH_LAWYER">Sharing name and number with the lawyer</option><option value="CONTACT_WITNESSES">Speaking to named witnesses</option><option value="EXTERNAL_AI_PROCESSING">Using an outside AI service</option></select>}</Field>
          <Field label="Answer">{(i) => <select id={i} name="granted" className="field"><option value="yes">Yes, agrees</option><option value="no">No, or withdraws</option></select>}</Field>
          <Field label="How">{(i) => <select id={i} name="method" className="field"><option value="IN_PERSON">In person</option><option value="PHONE">By phone</option></select>}</Field>
          <Field label="What you explained">{(i) => <input id={i} name="purpose" className="field" required minLength={5} />}</Field></FormDialog>}>
          <ul>{c.consents.filter((x, i, all) => all.findIndex((y) => y.scope === x.scope) === i).map((x) => <li key={x.id} className="flex items-baseline justify-between gap-3 border-t border-line py-1.5"><span>{words(x.scope)}</span><Badge tone={x.granted && !x.withdrawn_at ? "good" : "neutral"}>{x.granted && !x.withdrawn_at ? "Yes" : "No"}</Badge></li>)}</ul>
        </Section>
        <Section title="Where the case has been"><ol className="border-s-2 border-indigo-200 ps-4">{c.history.map((h, i) => <li key={i} className="relative pb-3"><span className="absolute -start-[21px] top-1.5 size-2.5 rounded-full bg-indigo-900" aria-hidden /><div className="font-medium">{words(h.to)}</div><div className="text-[14px] text-soft">{moment(h.at)}, {h.by}{h.note && `. ${h.note}`}</div></li>)}</ol></Section>
      </div>
    </div>
    </>
  );
}

const REL: Record<string, string> = { ORIGIN: "First reported", SUPPORTS: "Agrees", CONTRADICTS: "Differs", CONTEXT: "Background" };

function Claims({ c, base, save }: P) {
  const { can } = useMe();
  const [sel, setSel] = useState(c.claims[0]?.id);
  const x: Claim | undefined = c.claims.find((k) => k.id === sel) ?? c.claims[0];
  if (!x) return <Empty>No separate claims were found. Read the worker's own words in the summary.</Empty>;
  const byPerson = Boolean(x.reviewed_by);
  return (
    <>
      <p className="mb-4 max-w-[80ch] text-soft">Each claim is checked on its own. There is no score for the worker. A difference is a question to ask, and one wrong detail does not undo the rest.</p>
      <div className="grid gap-6 lg:grid-cols-[minmax(280px,2fr)_3fr]">
        <ul className="border-y border-line lg:self-start">
          {c.claims.map((k) => <li key={k.id}><button type="button" onClick={() => setSel(k.id)} aria-current={k.id === x.id} className={clsx("block w-full border-b border-s-4 border-b-line px-3 py-2.5 text-start", k.id === x.id ? "border-s-madder-700 bg-indigo-50" : "border-s-transparent hover:bg-indigo-50")}><span className="block font-medium">{k.normalised_text}</span><Badge code={k.status} /> <span className="text-[13px] text-soft">{k.reviewed_by ? `Decided by ${k.reviewed_by.name}` : "Suggested, not reviewed"}</span></button></li>)}
        </ul>
        <article aria-live="polite">
          <h2 className="text-[20px] font-semibold leading-snug">{x.normalised_text}</h2>
          <div className="mt-1 flex flex-wrap items-center gap-2"><Badge code={x.status} /><span className="text-soft">{byPerson ? `Decided by ${x.reviewed_by!.name}, ${day(x.reviewed_at)}` : "Suggested by software. A person has not decided yet."}</span></div>
          {byPerson && x.proposed_status !== x.status && <p className="mt-1 text-soft">With the current sources, the software would suggest: {words(x.proposed_status).toLowerCase()}.</p>}
          <div className="mt-2 max-w-[75ch]"><Words>{x.reviewer_comment ?? x.rationale}</Words></div>
          <h3 className="mt-4 font-semibold">What was said, unchanged</h3>
          <Original lang={x.original_language} className="bg-indigo-50 px-3 py-2">{x.original_wording}</Original>
          <h3 className="mt-4 font-semibold">Sources</h3>
          <ul>{x.sources.map((s) => <li key={s.id} className="grid grid-cols-[110px_1fr] gap-3 border-t border-line py-2"><span className={clsx("font-medium", s.relation === "SUPPORTS" ? "text-neem-800" : s.relation === "CONTRADICTS" ? "text-haldi-800" : "text-soft")}>{REL[s.relation]}</span><span><Words lang={x.original_language}>{s.text}</Words><span className="block text-[13px] text-soft">{words(s.type)}. {s.independent ? "Separate from the worker" : "From the worker's side"}. {s.checked ? "Checked by a person" : "Not checked by a person"}.</span></span></li>)}</ul>
          <div className="mt-4 grid gap-6 sm:grid-cols-2"><div><h3 className="font-semibold">Still unknown</h3><ul className="list-disc ps-5">{x.unknowns.map((u) => <li key={u}>{u}</li>)}</ul></div><div><h3 className="font-semibold">Check next</h3><ul className="list-disc ps-5">{x.next_steps.map((u) => <li key={u}>{u}</li>)}</ul></div></div>
          {can("claim.review") && (
            <div className="mt-5"><FormDialog trigger={<Button look="solid">Record a decision</Button>} title="Decide on this claim" note="“Disproved” is available only when a checked source contradicts the claim. Missing documents are never enough." submit="Save decision" onSubmit={async (f) => { await api.post(`${base}/claims/${x.id}/review`, { status: f.get("status"), comment: f.get("comment") }); await save(Promise.resolve(), "Decision recorded."); }}>
              <Field label="Status">{(i) => <select id={i} name="status" className="field" defaultValue={x.status}><Opt list={["SUPPORTED", "PARTIALLY_SUPPORTED", "UNVERIFIED", "CONFLICTING", "DISPROVED"]} /></select>}</Field>
              <Field label="Reason" hint="Name the source you relied on.">{(i) => <textarea id={i} name="comment" className="field" rows={4} required minLength={10} />}</Field></FormDialog></div>
          )}
          <details className="mt-5"><summary className="cursor-pointer font-semibold text-indigo-700">Change history ({x.history.length})</summary><ol className="mt-1">{x.history.map((h, i) => <li key={i} className="border-t border-line py-1.5 text-[14px]"><strong>{words(h.to)}</strong>{h.proposal && " (suggestion)"} by {h.by}, {moment(h.at)}. {h.rationale}{h.methods.length > 0 && <span className="text-soft"> Methods: {h.methods.join(", ").toLowerCase()}.</span>}</li>)}</ol></details>
        </article>
      </div>
      <Witnesses c={c} base={base} save={save} />
    </>
  );
}

function Witnesses({ c, base, save }: Omit<P, "reload">) {
  const { can } = useMe();
  return (
    <Section className="mt-10" title="Other people's statements" note="Only with the person's consent and after a safety check." action={can("case.write") && (
      <FormDialog wide trigger={<Button>Add a statement</Button>} title="Add a statement" note="Use an alias. Do not tell the person what others have said." submit="Add statement" onSubmit={async (f) => {
        await api.post(`${base}/witnesses`, { alias: f.get("alias"), relationship: f.get("rel"), independent: f.get("ind") === "on", consent_given: f.get("consent") === "on", safety_assessed: f.get("safe") === "on", statement: f.get("statement"), topic: str(f, "topic"), relation: str(f, "relation"), amount: str(f, "amount"), year: str(f, "year") });
        await save(Promise.resolve(), "Statement added. The claims were compared again.");
      }}>
        <div className="grid gap-x-4 sm:grid-cols-2">
          <Field label="Alias">{(i) => <input id={i} name="alias" className="field" required />}</Field>
          <Field label="Relationship to the worker">{(i) => <select id={i} name="rel" className="field"><Opt list={["CO_WORKER", "FAMILY", "NEIGHBOUR", "EMPLOYER_SIDE", "OTHER"]} /></select>}</Field>
          <Field label="About which claim">{(i) => <select id={i} name="topic" className="field"><Opt blank="No specific claim" list={[...new Set(c.claims.map((x) => x.category))]} /></select>}</Field>
          <Field label="Compared with the worker's claim" hint="Not needed if you enter an amount or year.">{(i) => <select id={i} name="relation" className="field"><option value="">Compare automatically</option><option value="SUPPORTS">Agrees</option><option value="CONTRADICTS">Differs</option><option value="CONTEXT">Background only</option></select>}</Field>
          <Field label="Amount, if given (Rs.)">{(i) => <input id={i} name="amount" type="number" min={0} className="field" />}</Field>
          <Field label="Year, if given">{(i) => <input id={i} name="year" type="number" min={1940} max={2100} className="field" />}</Field>
        </div>
        <Field label="What they said">{(i) => <textarea id={i} name="statement" className="field" rows={3} required />}</Field>
        <label className="flex gap-2"><input type="checkbox" name="ind" />Not related to the worker or the employer</label>
        <label className="flex gap-2"><input type="checkbox" name="consent" required />This person agreed to give a statement</label>
        <label className="flex gap-2"><input type="checkbox" name="safe" required />We checked that this is safe for them and for the worker</label>
      </FormDialog>
    )}>
      {c.witnesses.length ? <ul>{c.witnesses.map((w) => <li key={w.id} className="border-t border-line py-2"><strong>{w.alias}</strong> <span className="text-soft">({words(w.relationship).toLowerCase()}{w.independent ? ", independent" : ""}){w.topic && `, about: ${words(w.topic).toLowerCase()}`}{w.amount && `, ${rs(w.amount)}`}{w.year && `, about ${w.year}`}</span><div><Words lang={c.complaint.language}>{w.statement}</Words></div></li>)}</ul> : <p className="text-soft">No statements yet. They are helpful but not required.</p>}
    </Section>
  );
}

function Conflicts({ c, base, save }: P) {
  const { can } = useMe();
  if (!c.conflicts.length) return <Empty>No differing accounts found. New documents or statements are compared as soon as they are added.</Empty>;
  return (
    <>
      <p className="mb-5 max-w-[80ch] text-soft">These accounts do not match. The system shows all of them and chooses none.</p>
      {c.conflicts.map((x) => (
        <article key={x.id} className="mb-8 border-t-4 border-double border-indigo-900 pt-3">
          <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-[19px] font-semibold">{x.title}</h2><Badge code={x.status} /></div>
          <div className="my-3 grid gap-px border border-line bg-line sm:grid-cols-2 lg:grid-cols-[repeat(auto-fit,minmax(190px,1fr))]">
            {x.accounts.map((a, i) => <div key={i} className="bg-white p-3"><div className="text-soft">{a.who}</div><div className="num text-[24px] font-semibold leading-tight">{a.value}</div><div className="text-[14px]"><Words lang={c.complaint.language}>{a.detail}</Words></div></div>)}
          </div>
          <p>{x.summary}</p>
          <div className="mt-3 grid gap-6 lg:grid-cols-3">
            {[["Ordinary reasons this can happen", x.possible_explanations], ["Questions to ask", x.questions], ["Check safely", x.safe_steps]].map(([h, l]) => <div key={h as string}><h3 className="font-semibold">{h}</h3><ul className="list-disc ps-5">{(l as string[]).map((s) => <li key={s}>{s}</li>)}</ul></div>)}
          </div>
          {x.resolution_note && <div className="mt-3 border-s-4 border-neem-600 ps-3"><Words>{x.resolution_note}</Words></div>}
          {can("case.write") && <div className="mt-3"><FormDialog trigger={<Button>Update</Button>} title="What have you found out?" submit="Save" onSubmit={async (f) => { await api.patch(`${base}/conflicts/${x.id}`, { status: f.get("status"), note: f.get("note") }); await save(Promise.resolve(), "Saved."); }}>
            <Field label="Status">{(i) => <select id={i} name="status" className="field" defaultValue={x.status}><Opt list={["OPEN", "CLARIFICATION_REQUESTED", "CLARIFIED", "REMAINS_DISPUTED"]} /></select>}</Field>
            <Field label="Note" hint="If it is clarified, say how and by whom.">{(i) => <textarea id={i} name="note" className="field" rows={3} required minLength={5} />}</Field></FormDialog></div>}
        </article>
      ))}
    </>
  );
}

function Timeline({ c, base, save }: P) {
  const { can } = useMe();
  const e = c.employment;
  const years = c.timeline.flatMap((x) => [x.from, x.to]).filter(Boolean).map((s) => Number(s!.slice(0, 4)));
  const lo = Math.min(...years, new Date().getFullYear()) - 1, hi = new Date().getFullYear() + 1;
  const at = (s: string) => ((new Date(s).getTime() - new Date(`${lo}-01-01`).getTime()) / (new Date(`${hi}-12-31`).getTime() - new Date(`${lo}-01-01`).getTime())) * 100;
  const ticks = Array.from({ length: hi - lo + 1 }, (_, i) => lo + i).filter((y) => y % Math.max(1, Math.ceil((hi - lo) / 8)) === 0);
  return (
    <>
      <Section title={e?.from || e?.to ? `Work began ${span(e.from, e.to, e.precision).toLowerCase()}` : "Start of work is not known"} note={e?.uncertainty ?? undefined} action={can("case.write") && (
        <FormDialog wide trigger={<Button>Add an event</Button>} title="Add an event" note="Keep approximate dates approximate. An exact date needs a dated document." submit="Add event" onSubmit={async (f) => { await api.post(`${base}/timeline`, { description: f.get("d"), date_from: str(f, "from"), date_to: str(f, "to"), precision: f.get("precision"), source: f.get("source"), source_detail: str(f, "detail"), uncertainty: str(f, "unsure") ?? "", status: f.get("status") }); await save(Promise.resolve(), "Event added."); }}>
          <Field label="What happened">{(i) => <input id={i} name="d" className="field" required minLength={3} />}</Field>
          <div className="grid gap-x-4 sm:grid-cols-2">
            <Field label="Earliest date">{(i) => <input id={i} name="from" type="date" className="field" />}</Field><Field label="Latest date">{(i) => <input id={i} name="to" type="date" className="field" />}</Field>
            <Field label="How exact">{(i) => <select id={i} name="precision" className="field"><Opt list={["RANGE", "YEAR", "MONTH", "UNKNOWN", "EXACT_DOCUMENTED"]} /></select>}</Field>
            <Field label="Source">{(i) => <select id={i} name="source" className="field"><Opt list={["WORKER_INTERVIEW", "FAMILY_STATEMENT", "WITNESS_STATEMENT", "WAGE_RECORD", "EMPLOYER_RECORD", "NGO_RECORD", "DATED_DOCUMENT", "HISTORICAL_EVENT"]} /></select>}</Field>
            <Field label="How well supported">{(i) => <select id={i} name="status" className="field"><Opt list={["WORKER_REPORTED", "DOCUMENT_SUPPORTED", "CORROBORATED", "DISPUTED", "UNVERIFIED"]} /></select>}</Field><Field label="Source details">{(i) => <input id={i} name="detail" className="field" />}</Field>
          </div>
          <Field label="What is uncertain">{(i) => <input id={i} name="unsure" className="field" />}</Field>
        </FormDialog>)}>
        <div className="overflow-x-auto"><div className="min-w-[780px]">
          {/* a bar shows a span of possible dates; a diamond marks a date written on a document */}
          <div className="relative ms-[310px] h-6 text-[13px] text-soft">{ticks.map((y) => <span key={y} className="num absolute -translate-x-1/2" style={{ left: `${at(`${y}-07-01`)}%` }}>{y}</span>)}</div>
          {c.timeline.map((x) => <Row key={x.id} x={x} at={at} />)}
        </div></div>
      </Section>
      <div className="grid gap-8 lg:grid-cols-2">
        <Section title="Clues used">{e?.clues.length ? <ul>{e.clues.map((k) => <li key={k.label} className="flex justify-between gap-3 border-t border-line py-1.5"><span>{k.label}</span><span className="num text-soft">{k.low && k.high ? `${k.low} to ${k.high}` : k.low ? `${k.low} or later` : `${k.high} or earlier`}</span></li>)}</ul> : <p className="text-soft">The worker could not place the start of work. That is common.</p>}</Section>
        <Section title="Questions that would help">{e?.questions.length ? <ul className="list-disc ps-5">{e.questions.map((s) => <li key={s}>{s}</li>)}</ul> : <p className="text-soft">No further questions suggested.</p>}</Section>
      </div>
      <Section title="Events in detail">
        <ul>{c.timeline.map((x) => <li key={x.id} className="grid gap-x-4 border-t border-line py-2 md:grid-cols-[180px_1fr_auto]"><span className="num font-medium">{span(x.from, x.to, x.precision)}</span><span><Words lang={c.complaint.language}>{x.description}</Words><span className="block text-[14px] text-soft">{words(x.source)}{x.source_detail && <>: <Words lang={c.complaint.language}>{x.source_detail}</Words></>}. {x.uncertainty}{x.reviewer_notes && <> Reviewer: <Words>{x.reviewer_notes}</Words></>}</span></span><span className="flex items-start gap-2"><Badge code={x.status} />{can("case.write") && x.type !== "REPORT_SUBMITTED" && <FormDialog trigger={<Button small look="quiet">Review</Button>} title={x.description} note="A review changes how well the event is supported. It never turns an approximate date into an exact one." submit="Save review" onSubmit={async (f) => { await api.patch(`${base}/timeline/${x.id}`, { status: f.get("status"), reviewer_notes: f.get("n") }); await save(Promise.resolve(), "Review saved."); }}><Field label="How well supported">{(i) => <select id={i} name="status" className="field" defaultValue={x.status}><Opt list={["WORKER_REPORTED", "DOCUMENT_SUPPORTED", "CORROBORATED", "HUMAN_CONFIRMED", "DISPUTED", "UNVERIFIED"]} /></select>}</Field><Field label="Note">{(i) => <textarea id={i} name="n" className="field" rows={3} required minLength={3} />}</Field></FormDialog>}</span></li>)}</ul>
      </Section>
    </>
  );
}

function Row({ x, at }: { x: TimelineEvent; at: (s: string) => number }) {
  const l = x.from ? at(x.from) : 0, r = x.to ? at(x.to) : 100;
  const exact = x.precision === "EXACT_DOCUMENTED";
  const known = x.from || x.to;
  return (
    <div className="grid grid-cols-[310px_1fr] items-center border-t border-line" title={`${x.description}: ${span(x.from, x.to, x.precision)}`}>
      <span className="py-1.5 pe-3 leading-snug">{x.description}</span>
      <span className="relative h-7">
        {known ? exact ? <span className="absolute top-1.5 size-3.5 -translate-x-1/2 rotate-45 bg-madder-700" style={{ left: `${l}%` }} /> : <span className={clsx("absolute top-2 h-3 rounded-sm", x.source === "HISTORICAL_EVENT" ? "bg-line" : x.status === "DISPUTED" ? "bg-haldi-600" : "bg-indigo-600")} style={{ left: `${l}%`, width: `max(8px, ${r - l}%)` }} /> : <span className="text-[14px] text-soft">Date not known</span>}
      </span>
    </div>
  );
}

function EvidenceTab({ c, base, save }: P) {
  const { can } = useMe();
  const [busy, setBusy] = useState(false);
  return (
    <>
      {can("case.write") && (
        <form className="mb-6 flex flex-wrap items-end gap-3 border-y border-line bg-indigo-50 p-3" onSubmit={async (e) => { e.preventDefault(); const f = e.currentTarget; setBusy(true); await save(api.post(`${base}/evidence`, new FormData(f)), "File added and read. Check every row before relying on it."); setBusy(false); f.reset(); }}>
          <label className="font-medium">File<input type="file" name="file" required className="block font-normal" accept="image/*,application/pdf,audio/*" /></label>
          <label className="font-medium">Type<select name="kind" className="field block font-normal"><Opt list={["LEDGER", "RECEIPT", "WAGE_RECORD", "PHOTO", "IDENTITY", "VOICE", "OTHER"]} /></select></label>
          <label className="flex items-center gap-2 pb-2 font-medium"><input type="checkbox" name="handwritten" value="true" />Written by hand</label>
          <label className="font-medium">Language<select name="language" className="field block font-normal" defaultValue={c.complaint.language}>{Object.entries(LANG_NAME).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <Button look="solid" type="submit" busy={busy}>Add file</Button>
        </form>
      )}
      {!c.evidence.length && <Empty>No files. Many workers have none, and the complaint is just as valid.</Empty>}
      {c.evidence.map((d) => <Doc key={d.id} d={d} c={c} base={base} save={save} />)}
    </>
  );
}

function Doc({ d, c, base, save }: { d: Evidence } & Omit<P, "reload">) {
  const { can } = useMe();
  const [shared, setShared] = useState(d.approved_for_legal);
  useEffect(() => { setShared(d.approved_for_legal); }, [d]); // back to the saved value if the change did not go through
  const file = `/api${base}/evidence/${d.id}/file`;
  const rows = c.transactions.filter((t) => t.evidence_id === d.id);
  const left = rows.filter((t) => t.review_state === "UNREVIEWED").length;
  const write = can("case.write");
  return (
    <article className="mb-10 border-t-4 border-double border-indigo-900 pt-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[18px] font-semibold">{words(d.kind)} <span className="font-normal text-soft">{d.page && d.pages ? `page ${d.page} of ${d.pages}, ` : ""}added {day(d.uploaded_at)} by {d.uploaded_by === "WORKER" ? "the worker" : "staff"}{d.handwritten && ", written by hand"}</span></h2>
        <div className="flex items-center gap-3"><Badge code={d.status} />{write && <label className="flex items-center gap-2 font-medium"><input type="checkbox" checked={shared} onChange={(e) => { const on = e.target.checked; setShared(on); void save(api.patch(`${base}/evidence/${d.id}`, { approved_for_legal: on }), on ? "The legal team can now see this file." : "This file is no longer shared with the legal team."); }} />Share with legal team</label>}</div>
      </div>
      {d.issues.length > 0 && <ul className="mb-3 list-disc border-s-4 border-haldi-600 bg-haldi-100/50 py-2 pe-3 ps-7">{d.issues.map((i) => <li key={i}>{i}</li>)}</ul>}
      <div className="grid gap-6 xl:grid-cols-2">
        <div>
          {d.mime.startsWith("image/") ? <a href={file} target="_blank" rel="noreferrer"><img src={file} alt={`Uploaded ${words(d.kind).toLowerCase()}`} className="max-h-[480px] w-full border border-line object-contain" loading="lazy" /></a> : d.mime.startsWith("audio/") ? <div className="flex items-center gap-3"><MicIcon aria-hidden /><audio controls src={file} className="w-full" /></div> : <a href={file} target="_blank" rel="noreferrer" className="flex items-center gap-2 text-indigo-700 underline"><FileText aria-hidden />Open the PDF</a>}
          <p className="num mt-1 text-[13px] text-soft">Fingerprint {d.sha256.slice(0, 16)}. The original file is kept unchanged.</p>
          {d.kind === "VOICE" && <div className="mt-3"><h3 className="font-semibold">Transcript</h3>{d.transcript ? <><Original lang={c.complaint.language}>{d.transcript}</Original><Badge>{d.transcript_method === "HUMAN_TRANSCRIBED" ? "Written by staff" : "Automatic, not checked"}</Badge></> : <p className="text-soft">Not written down yet. Listen and type what is said.</p>}
            {write && <div className="mt-2"><FormDialog trigger={<Button small>{d.transcript ? "Edit transcript" : "Add transcript"}</Button>} title="Transcript" note="Write exactly what is said, in the same language." submit="Save transcript" onSubmit={async (f) => { await save(api.patch(`${base}/evidence/${d.id}`, { transcript: f.get("t") }), "Transcript saved."); }}><Field label="Words">{(i) => <textarea id={i} name="t" className="field" rows={7} dir={c.complaint.language === "en" ? "ltr" : "rtl"} required defaultValue={d.transcript ?? ""} />}</Field></FormDialog></div>}</div>}
        </div>
        <div>
          {d.kind !== "VOICE" && <PaperText key={d.ocr?.id ?? d.id} d={d} c={c} base={base} save={save} />}
          {rows.length > 0 && <>
            <div className="mb-1 flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">Rows read from the page <span className="font-normal text-soft">{left ? `${left} not checked` : "all checked"}</span></h3>{write && left > 0 && <Button small onClick={() => save(api.post(`${base}/evidence/${d.id}/confirm-rows`), "Rows confirmed.")}>I compared every row with the page</Button>}</div>
            <TxnTable rows={rows} base={base} save={save} />
          </>}
          {d.ocr && d.ocr.unread_lines.length > 0 && <p className="mt-3"><strong>Could not be read:</strong> {d.ocr.unread_lines.map((u) => `line ${u.line}`).join(", ")}. Add these by hand under “Debt and pay”.</p>}
        </div>
      </div>
    </article>
  );
}

const KINDS = ["ADVANCE", "REPAYMENT", "DEDUCTION", "WAGE_CREDIT", "INTEREST_OR_CHARGE", "STATED_BALANCE", "UNKNOWN"];
function TxnTable({ rows, base, save }: { rows: Txn[]; base: string; save: P["save"] }) {
  const { can } = useMe();
  return (
    <div className="overflow-x-auto"><table className="w-full min-w-[520px]"><thead><tr className="border-b border-indigo-900 text-[14px]"><th className="py-1 text-start font-semibold">Date</th><th className="text-start font-semibold">Entry</th><th className="text-end font-semibold">Amount</th><th className="ps-3 text-start font-semibold">Check</th></tr></thead><tbody>
      {rows.map((t) => (
        <tr key={t.id} className={clsx("border-b border-line align-top", t.review_state === "REJECTED" && "text-soft line-through")}>
          <td className="num whitespace-nowrap py-1.5 pe-2">{t.date ? day(t.date) : t.date_text ?? "No date"}</td><td className="py-1.5 pe-2">{words(t.kind)}{!t.description.toLowerCase().startsWith(words(t.kind).toLowerCase()) && t.kind !== "STATED_BALANCE" && <div className="text-[13px] text-soft"><Words>{t.description}</Words></div>}</td>
          <td className="num whitespace-nowrap py-1.5 text-end font-semibold">{rs(t.amount)}{t.original && t.original.amount !== t.amount && <div className="text-[13px] font-normal text-soft">read as {rs(t.original.amount)}</div>}</td>
          <td className="whitespace-nowrap py-1.5 ps-3"><Badge code={t.review_state} />{t.review_state === "UNREVIEWED" && (t.worker_says || t.needs_check) && <div className={clsx("text-[13px]", t.worker_says === "RIGHT" ? "text-neem-800" : "text-haldi-800")}>{t.worker_says === "RIGHT" ? "Worker says it is right" : t.worker_says === "WRONG" ? "Worker says it is wrong" : "Unclear number"}</div>}{can("case.write") && (
            <span className="ms-1">{t.review_state === "UNREVIEWED" && <Button small look="quiet" onClick={() => save(api.patch(`${base}/transactions/${t.id}`, { action: "CONFIRM" }), "Row confirmed.")}>Confirm</Button>}
              <FormDialog trigger={<Button small look="quiet">Correct</Button>} title="Correct this row" note="The first reading is kept beside your correction." submit="Save correction" onSubmit={async (f) => { await api.patch(`${base}/transactions/${t.id}`, f.get("reject") ? { action: "REJECT" } : { action: "CORRECT", date: str(f, "date"), kind: f.get("kind"), amount: f.get("amount"), description: str(f, "desc") }); await save(Promise.resolve(), "Row updated."); }}>
                <Field label="Date">{(i) => <input id={i} type="date" name="date" className="field" defaultValue={t.date ?? ""} />}</Field><Field label="Type">{(i) => <select id={i} name="kind" className="field" defaultValue={t.kind}><Opt list={KINDS} /></select>}</Field>
                <Field label="Amount (Rs.)">{(i) => <input id={i} type="number" step="0.01" min={0} name="amount" className="field" defaultValue={t.amount} required />}</Field><Field label="Description">{(i) => <input id={i} name="desc" className="field" defaultValue={t.description} />}</Field><label className="flex gap-2"><input type="checkbox" name="reject" />This is not a real entry. Leave it out.</label></FormDialog></span>)}</td>
        </tr>
      ))}</tbody></table></div>
  );
}

function Money({ c, base, save }: P) {
  const { can } = useMe();
  const other = c.transactions.filter((t) => !t.evidence_id);
  return (
    <>
      {c.debt ? <DebtReport r={c.debt.results} differences={c.debt.discrepancies.map((x) => x.text)} /> : <Empty>The debt report is not ready yet.</Empty>}
      <Section title="Entries added by hand" action={can("case.write") && <FormDialog trigger={<Button>Add an entry</Button>} title="Add an entry" note="For figures from interviews or pages the software could not read." submit="Add entry" onSubmit={async (f) => { await api.post(`${base}/transactions`, { date: str(f, "date"), kind: f.get("kind"), amount: f.get("amount"), description: f.get("desc") }); await save(Promise.resolve(), "Entry added and the report recalculated."); }}><Field label="Date, if known">{(i) => <input id={i} type="date" name="date" className="field" />}</Field><Field label="Type">{(i) => <select id={i} name="kind" className="field"><Opt list={KINDS.slice(0, 6)} /></select>}</Field><Field label="Amount (Rs.)">{(i) => <input id={i} type="number" min={0} step="0.01" name="amount" className="field" required />}</Field><Field label="Where this comes from">{(i) => <input id={i} name="desc" className="field" required minLength={2} />}</Field></FormDialog>}>
        {other.length ? <TxnTable rows={other} base={base} save={save} /> : <p className="text-soft">None.</p>}
      </Section>
      <Section title="Pay" note="Add time worked and pay received to see what may still be due at the reported rate.">
        {c.wages.length ? <ul>{c.wages.map((w) => <li key={w.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-line py-2"><span>{rs(w.rate)} per {words(w.unit).toLowerCase()}. Worked: {w.units ? `${w.units}` : "not recorded"}. Paid: {rs(w.paid)}.</span>{can("case.write") && <FormDialog trigger={<Button small>Update</Button>} title="Time worked and pay received" submit="Save" onSubmit={async (f) => { await api.patch(`${base}/wages/${w.id}`, { units_worked: str(f, "u"), amount_paid: str(f, "p") }); await save(Promise.resolve(), "Pay details saved."); }}><Field label={`Number worked (${words(w.unit).toLowerCase()})`}>{(i) => <input id={i} name="u" type="number" min={0} step="0.5" className="field" defaultValue={w.units ?? ""} />}</Field><Field label="Total received (Rs.)">{(i) => <input id={i} name="p" type="number" min={0} className="field" defaultValue={w.paid ?? ""} />}</Field></FormDialog>}</li>)}</ul> : <p className="text-soft">The worker did not state a rate of pay.</p>}
      </Section>
    </>
  );
}

function LegalTab({ c, base, reload }: P) {
  const { can } = useMe();
  const ready = c.status === "APPROVED_FOR_LEGAL_REFERRAL";
  const check = c.reviews.find((r) => r.type === "CASE_APPROVAL" && r.status === "APPROVED");
  return (
    <>
      <Section title="From the check to the lawyer">
        <ol className="border-y border-line">
          <li className="border-b border-line py-2.5"><strong>1. Verified by a person: </strong>{check ? <>{check.decided_by?.name}, {day(check.decided_at)}. “{check.comment}”{check.context.checked && <details><summary className="cursor-pointer text-indigo-700">What was checked</summary><ul className="list-disc ps-5">{check.context.checked.map((x) => <li key={x}>{x}</li>)}</ul></details>}</> : "not yet. The case cannot go to a lawyer before this."}</li>
          <li className="border-b border-line py-2.5"><strong>2. The worker agrees: </strong>{c.legal.worker_agreed_to_lawyers ? "yes, lawyers may see the case." : "not yet. Explain what it means, then record the answer under “The story”, Consent."}</li>
          <li className="py-2.5"><strong>3. Lawyer: </strong>{c.referral ? <span className="inline-flex flex-wrap items-center gap-2"><Badge code={c.referral.status} />{c.referral.lawyer ? `With ${c.referral.lawyer.name}` : "No lawyer assigned yet"}, referred {day(c.referral.referred_at)}. {c.referral.closed_at ? "Closed." : `Last lawyer action: ${c.referral.last_action_at ? ago(c.referral.last_action_at) : "none yet"}.`}{can("referral.read_all") && <Link to={`/legal/referrals/${c.referral.id}`} className="text-indigo-700 underline">Open in the legal dashboard</Link>}</span>
            : ready && c.legal.worker_agreed_to_lawyers && can("referral.create") ? <FormDialog wide trigger={<Button look="solid">Choose a lawyer</Button>} title="Send the verified case to a lawyer" note="The brief includes approved evidence, open questions and points that differ. The worker's name is included only if they agreed." submit="Send the case" onSubmit={async (f) => { await api.post(`${base}/refer`, { lawyer_id: f.get("lawyer") || null, note: f.get("n") }); toast.success("The case is with the legal team."); await reload(); }}>
              <LawyerChoice caseId={c.id} />
              <Field label="Note for the lawyer">{(i) => <textarea id={i} name="n" className="field" rows={3} required minLength={5} />}</Field></FormDialog>
              : "waits for the steps above."}</li>
        </ol>
      </Section>
      <LegalDocument c={c} base={base} />
      <div className="grid gap-8 lg:grid-cols-2">
        <Section title="Possible routes" note="A lawyer decides, with the worker."><ul>{c.legal.pathways.map((x) => <li key={x.to} className="border-t border-line py-2"><strong>{x.to}</strong><p>{x.why}</p><p className="text-[14px] text-soft">Decided by: {x.who_decides}</p></li>)}</ul></Section>
        <Section title="Evidence checklist" note="Helpful, never required."><ul>{c.legal.checklist.map((x) => <li key={x.item} className="flex items-baseline justify-between gap-3 border-t border-line py-2"><span>{x.item}</span><Badge tone={x.have ? "good" : x.helpful_now ? "warn" : "neutral"}>{x.have ? "Have it" : x.helpful_now ? "Would help" : "Optional"}</Badge></li>)}</ul></Section>
      </div>
      <Section title="Provisions a lawyer may want to look at" note={c.legal.notice}><ProvisionList items={c.legal.provisions} /></Section>
    </>
  );
}

function Support({ c, base, save }: P) {
  const { can } = useMe();
  const r = c.rehabilitation;
  if (!r) return <Empty>The support plan is created when the agents finish.</Empty>;
  const finished = r.tasks.filter((t) => ["DONE", "NOT_POSSIBLE"].includes(t.status)).length;
  return (
    <>
    <Section title={`Rehabilitation plan: ${finished} of ${r.tasks.length} done`} note={`${r.summary} ${r.disclaimer}`} action={can("rehab.write") && <FormDialog trigger={<Button>Add a task</Button>} title="Add a support task" submit="Add task" onSubmit={async (f) => { await api.post(`${base}/tasks`, { category: f.get("cat"), title: f.get("t"), description: str(f, "d") ?? "", due_on: str(f, "due") }); await save(Promise.resolve(), "Task added."); }}><Field label="Area">{(i) => <select id={i} name="cat" className="field"><Opt list={["CNIC", "BIRTH_CERTIFICATE", "IDENTITY_SUPPORT", "EDUCATION", "HEALTHCARE", "SHELTER", "FINANCIAL", "EMPLOYMENT", "GOVERNMENT_SERVICES"]} /></select>}</Field><Field label="Task">{(i) => <input id={i} name="t" className="field" required minLength={3} />}</Field><Field label="Details">{(i) => <textarea id={i} name="d" className="field" rows={2} />}</Field><Field label="Due">{(i) => <input id={i} name="due" type="date" className="field" />}</Field></FormDialog>}>
      <div className="mb-2 flex h-2.5 gap-0.5" role="img" aria-label={`${finished} of ${r.tasks.length} tasks finished`}>{r.tasks.map((t) => <span key={t.id} className={clsx("flex-1 rounded-sm", t.status === "DONE" ? "bg-neem-600" : t.status === "NOT_POSSIBLE" ? "bg-soft" : t.status === "NOT_STARTED" ? "bg-line" : "bg-haldi-600")} />)}</div>
      <ul>{r.tasks.map((t) => {
        const late = t.due_on && !["DONE", "NOT_POSSIBLE"].includes(t.status) && t.due_on < new Date().toISOString().slice(0, 10);
        return <li key={t.id} className="grid gap-2 border-t border-line py-3 md:grid-cols-[150px_1fr_auto]"><span className="text-soft">{words(t.category)}</span><span><strong>{t.title}</strong><p className="max-w-[75ch]">{t.description}</p>{t.organisation && <p>With: <strong>{t.organisation.name}</strong> {t.organisation.phones.map((p) => <a key={p} href={`tel:${p.replace(/[^\d+]/g, "")}`} className="num me-2 text-indigo-700 underline">{p}</a>)}</p>}{t.outcome_note && <p className="mt-1 border-s-4 border-neem-600 ps-2">{t.outcome_note}</p>}<span className={clsx("text-[14px]", late ? "font-semibold text-madder-700" : "text-soft")}>{t.due_on ? `Due ${day(t.due_on)}${late ? ", late" : ""}` : "No due date"}{t.assigned_to && `, ${t.assigned_to.name}`}</span></span>
          <span className="flex items-start gap-2"><Badge code={t.status} />{can("rehab.write") && <FormDialog trigger={<Button small>Update</Button>} title={t.title} submit="Save" onSubmit={async (f) => { await api.patch(`${base}/tasks/${t.id}`, { status: f.get("s"), ...(str(f, "n") ? { outcome_note: str(f, "n") } : {}), due_on: str(f, "due") }); await save(Promise.resolve(), "Task updated."); }}><Field label="Status">{(i) => <select id={i} name="s" className="field" defaultValue={t.status}><Opt list={["NOT_STARTED", "IN_PROGRESS", "WAITING_ON_SERVICE", "DONE", "NOT_POSSIBLE"]} /></select>}</Field><Field label="What happened">{(i) => <textarea id={i} name="n" className="field" rows={2} defaultValue={t.outcome_note ?? ""} />}</Field><Field label="Due">{(i) => <input id={i} name="due" type="date" className="field" defaultValue={t.due_on ?? ""} />}</Field></FormDialog>}</span></li>;
      })}</ul>
    </Section>
    <Recommendations c={c} base={base} save={save} />
    </>
  );
}

interface Exec { id: string; agent: string; name: string; mode: string; attempt: number; status: string; at: string; duration_ms: number; output: Record<string, unknown>; error: string | null }
function Activity({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["activity", id], queryFn: () => api.get<{ executions: Exec[]; messages: { at: string; from: string; to: string; content: string }[]; audit: { id: number; at: string; actor: string; action: string; details: Record<string, unknown> }[] }>(`/cases/${id}/activity`) });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const lists: [string, ReactNode][] = [
    ["What the agents did", <ul key="a">{q.data.executions.map((x) => <li key={x.id} className="border-t border-line py-1.5"><details><summary className="flex cursor-pointer flex-wrap items-baseline justify-between gap-2"><span className="font-medium">{x.name}{x.attempt > 1 && ` (try ${x.attempt})`}</span><span className="text-[13px] text-soft">{moment(x.at)}, {x.duration_ms} ms <Badge code={x.status}>{x.status === "SUCCEEDED" ? "Done" : "Failed"}</Badge></span></summary><p className="text-[13px] text-soft">Method: {x.mode}</p><pre className="max-h-72 overflow-auto whitespace-pre-wrap bg-mist p-2 text-[13px]">{x.error ?? JSON.stringify(x.output, null, 2)}</pre></details></li>)}</ul>],
    ["Audit history", <ul key="b">{q.data.audit.map((x) => <li key={x.id} className="border-t border-line py-1.5"><span className="font-medium">{words(x.action.replaceAll(".", "_").toUpperCase())}</span> <span className="text-soft">{x.actor}, {moment(x.at)}</span></li>)}</ul>],
    ["Messages between agents", <ul key="c">{q.data.messages.map((x, i) => <li key={i} className="border-t border-line py-1.5"><span className="font-medium">{words(x.from)} to {words(x.to).toLowerCase()}:</span> {x.content}</li>)}</ul>],
  ];
  return <div className="grid gap-8 lg:grid-cols-3">{lists.map(([t, b]) => <Section key={t} title={t}>{b}</Section>)}</div>;
}
