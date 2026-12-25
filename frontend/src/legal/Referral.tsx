import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Check, Download, FileText } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { day, LANG_NAME, moment, words } from "../lib/format";
import type { Draft, Filing, Person, ReferralDetail } from "../lib/types";
import { useMe } from "../Staff";
import { English, foreign, Words } from "../ui/English";
import { Badge, Button, Doc, Empty, Field, FormDialog, Loading, Notice, Original, problem, Problem, Section, Tabs } from "../ui/kit";
import { DebtReport, ProvisionList } from "../ui/reports";
import { Mic } from "../ui/Voice";
import { Clock } from "./Legal";

const str = (f: FormData, k: string) => (f.get(k) as string)?.trim() || null;

export default function Referral() {
  const { id } = useParams();
  const { me, can } = useMe();
  const cache = useQueryClient();
  const [p, setP] = useSearchParams();
  const q = useQuery({ queryKey: ["referral", id], queryFn: () => api.get<ReferralDetail>(`/legal/referrals/${id}`) });
  const lawyers = useQuery({ queryKey: ["lawyers"], queryFn: () => api.get<(Person & { open_cases: number })[]>("/legal/lawyers"), enabled: can("referral.assign") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const r = q.data;
  const base = `/legal/referrals/${r.id}`;
  const mine = r.lawyer?.id === me.id;
  const works = !r.closed_at && r.consent_active && (mine || can("referral.assign"));
  const reload = () => cache.invalidateQueries();
  const post = (path: string, body: unknown, said: string) => api.post(path, body).then(async (x) => { toast.success(said); await reload(); return x; });
  const act = (action: string, label: string, submit: string, said: string, hint?: string, look: "solid" | "line" = "line") => (
    <FormDialog trigger={<Button look={look}>{label}</Button>} title={label} note={hint} submit={submit} onSubmit={(f) => post(`${base}/actions`, { action, details: f.get("d") }, said)}><Field label="Details">{(i) => <textarea id={i} name="d" className="field" rows={5} required minLength={3} autoFocus />}</Field></FormDialog>
  );
  const b = r.brief;
  const ctx = { r, base, post, works, mine };
  return (
    <>
      <Link to="/legal" className="text-indigo-700 underline">All cases</Link>
      <div className="mb-3 mt-1 flex flex-wrap items-start justify-between gap-4">
        <div><div className="flex flex-wrap items-center gap-2"><h1 className="num font-doc text-[30px] font-semibold leading-tight">{r.reference}</h1><Badge code={r.status} /><Badge code={r.priority} /></div>
          <p className="text-soft">{words(r.work_type)}, {r.district}. Referred {day(r.referred_at)} by {r.referred_by.name}. {r.lawyer ? `Lawyer: ${r.lawyer.name}.` : "No lawyer assigned."}</p>
          <div className="mt-1"><Clock r={r} /></div></div>
        {works && (
          <div className="flex max-w-[640px] flex-wrap justify-end gap-2">
            {mine && !r.acknowledged_at && act("ACCEPT", "Accept the case", "Accept case", "You have accepted this case.", "Say briefly what you will do first.", "solid")}
            {act("REQUEST_INFORMATION", "Ask for information", "Send request", "Request sent to the caseworker.", "The caseworker is notified. Ask one clear question at a time.")}
            {act("NOTE", "Add a note", "Add note", "Note added.")}
            {can("legal.act") && act("ADVICE", "Record advice", "Save advice", "Advice recorded.")}
            {act("COMPLETE_ACTION", "Mark something done", "Save", "Action recorded.")}
            {can("legal.act") && act("RECOMMEND_PROCEEDINGS", "Recommend proceedings", "Save recommendation", "Recommendation recorded.", "This records your view. It files nothing.")}
            {act("REFER_TO_PROFESSIONAL", "Refer to another professional", "Save referral", "Referral recorded.", "The legal coordinator is notified and arranges it with the worker's consent.")}
            <FormDialog trigger={<Button>Change status</Button>} title="Change status" note="“Submitted” and “Court proceedings” can be set only by confirming an actual filing." submit="Save status" onSubmit={(f) => post(`${base}/status`, { status: f.get("s"), note: f.get("n") }, "Status changed.")}><Field label="Status">{(i) => <select id={i} name="s" className="field">{["UNDER_LEGAL_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED", "DRAFTING_IN_PROGRESS", "READY_FOR_HUMAN_APPROVAL", "FOLLOW_UP_REQUIRED", "RESOLVED"].map((s) => <option key={s} value={s}>{words(s)}</option>)}</select>}</Field><Field label="Note">{(i) => <input id={i} name="n" className="field" required minLength={3} />}</Field></FormDialog>
            {can("referral.assign") && <FormDialog trigger={<Button look={r.lawyer && !r.overdue_since ? "line" : "solid"}>{r.lawyer ? "Reassign" : "Assign a lawyer"}</Button>} title={r.lawyer ? "Move to another lawyer" : "Assign a lawyer"} note="The new lawyer is notified. The previous one loses access." submit="Assign" onSubmit={(f) => post(`${base}/assign`, { lawyer_id: f.get("l"), reason: f.get("n") }, "Lawyer assigned.")}><Field label="Lawyer">{(i) => <select id={i} name="l" className="field">{lawyers.data?.filter((l) => l.id !== r.lawyer?.id).map((l) => <option key={l.id} value={l.id}>{l.name} ({l.open_cases} open)</option>)}</select>}</Field><Field label="Reason">{(i) => <input id={i} name="n" className="field" required minLength={5} />}</Field></FormDialog>}
            {can("referral.assign") && <FormDialog trigger={<Button>Close referral</Button>} title="Close this referral" note="Rehabilitation support continues in the operations dashboard." submit="Close referral" look="danger" onSubmit={(f) => post(`${base}/close`, { note: f.get("n") }, "Referral closed.")}><Field label="Outcome">{(i) => <textarea id={i} name="n" className="field" rows={4} required minLength={10} />}</Field></FormDialog>}
          </div>
        )}
      </div>
      {!r.consent_active && <Notice tone="bad"><strong>The worker has withdrawn consent.</strong> The file is locked. Stop work and speak to the caseworker.</Notice>}
      {r.closure_note && <Notice><strong>Closed {day(r.closed_at)}.</strong> {r.closure_note}</Notice>}
      <Tabs value={p.get("tab") ?? (r.escalations.some((e) => e.status === "RECOMMENDED") && can("referral.assign") ? "follow" : "brief")} onChange={(t) => setP({ tab: t }, { replace: true })} items={[
        { id: "brief", label: "Case brief", body: b ? <BriefTab {...ctx} /> : <Empty>The brief is locked.</Empty> },
        { id: "drafts", label: "Legal document and drafts", count: r.drafts.length, body: <Drafts {...ctx} /> },
        { id: "submit", label: "Submission", count: r.filings.length, body: <Filings {...ctx} /> },
        { id: "follow", label: "Follow-up", count: r.escalations.filter((e) => e.status === "RECOMMENDED").length, warn: true, body: <FollowUp {...ctx} /> },
        { id: "files", label: "Documents", count: r.documents.length + r.evidence.length, body: <Files {...ctx} /> },
        { id: "log", label: "Action history", body: <Log {...ctx} /> },
      ]} />
    </>
  );
}

interface C { r: ReferralDetail; base: string; post: (p: string, b: unknown, said: string) => Promise<unknown>; works: boolean; mine: boolean }

function BriefTab({ r, base, post, works }: C) {
  const b = r.brief!;
  const nav: [string, string][] = [["b1", "Summary"], ["b2", "Claims"], ["b3", "Differing accounts"], ["b4", "Work history"], ["b5", "Money"], ["b6", "Law"], ["b7", "Open questions"]];
  const Part = ({ id, title, note, children }: { id: string; title: string; note?: string; children: ReactNode }) => <section id={id} className="mb-10 scroll-mt-28"><h2 className="font-doc text-[21px] font-semibold">{title}</h2>{note && <p className="mb-2 max-w-[75ch] text-soft">{note}</p>}<div className="mt-2">{children}</div></section>;
  return (
    <div className="grid gap-8 lg:grid-cols-[170px_1fr]">
      <nav className="hidden lg:block" aria-label="Brief sections"><ul className="sticky top-32 border-s-2 border-line">{nav.map(([i, l]) => <li key={i}><a href={`#${i}`} className="block px-3 py-1 text-indigo-900 hover:bg-mist">{l}</a></li>)}</ul></nav>
      <div className="min-w-0">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-2 border-y border-line py-2"><p className="text-soft">Prepared {moment(b.prepared_at)}. {b.evidence_held_back > 0 && `${b.evidence_held_back} file(s) are held back until staff approve them.`}</p>{works && <Button small onClick={() => post(`${base}/refresh-brief`, {}, "Brief updated with the latest information.").catch(problem)}>Update brief</Button>}</div>
        <Part id="b1" title="Summary">
          <p className="font-doc max-w-[72ch] text-[17px] leading-relaxed">{b.summary}</p>
          {b.worker_correction && <div className="mt-2"><strong>The worker added:</strong> <Words lang={r.statement?.language}>{b.worker_correction}</Words></div>}
          <dl className="mt-4 grid max-w-2xl gap-x-4 sm:grid-cols-[190px_1fr]">{([["Worker", b.worker.name ?? `Name withheld (${b.worker.ledger_id})`], ["Contact", r.contact ? `${r.contact.phone ?? "No number"}. ${words(r.contact.safe_contact)}` : "Through the caseworker only"], ["Language", LANG_NAME[b.worker.language]], ["Identity", words(b.worker.identity_status)], ["Help requested", b.assistance_requested.join(", ") || "Not stated"], ["Priority", b.priority ? `${words(b.priority.level)}. ${b.priority.explanation}` : "Not assessed"]] as const).map(([k, v]) => <div key={k} className="contents"><dt className="text-soft">{k}</dt><dd>{v}</dd></div>)}</dl>
          {r.statement?.original && <div className="mt-4"><h3 className="font-semibold">The worker's own words</h3><Original bare lang={r.statement.language} className="border-s-4 border-madder-700 bg-madder-50 px-4 py-3">{r.statement.original}</Original>{(r.statement.language !== "en" || foreign(r.statement.original)) && (r.statement.translation ? <p className="mt-2 max-w-[75ch]">{r.statement.translation} <Badge>{words(r.statement.translation_status)}</Badge></p> : <English text={r.statement.original} lang={r.statement.language} />)}</div>}
        </Part>
        <Part id="b2" title="Claims" note="Each claim has its own status. Unverified means not checked yet.">
          <table className="w-full"><tbody>{b.claims.map((c, i) => <tr key={i} className="border-t border-line align-top"><td className="py-2 pe-4"><span className="font-medium">{c.text}</span><div className="text-[14px] text-soft">{c.rationale}</div></td><td className="whitespace-nowrap py-2 text-end"><Badge code={c.status} /><div className="text-[13px] text-soft">{c.reviewed_by_person ? "Reviewed by a person" : "Not reviewed"}</div></td></tr>)}</tbody></table>
        </Part>
        <Part id="b3" title="Differing accounts" note="All versions are shown. None has been chosen as correct.">
          {b.conflicts.length ? b.conflicts.map((x) => <div key={x.title} className="mb-4 border-t border-line pt-2"><h3 className="font-semibold">{x.title} <Badge code={x.status} /></h3><ul className="my-1 flex flex-wrap gap-x-8">{x.accounts.map((a, i) => <li key={i}><span className="text-soft">{a.who}:</span> <strong className="num">{a.value}</strong></li>)}</ul>{x.note && <div><Words>{x.note}</Words></div>}<p className="text-soft">To ask: {x.questions.join(" ")}</p></div>) : <p className="text-soft">None found.</p>}
        </Part>
        <Part id="b4" title="Work history" note={b.timeline_note ?? undefined}><ul>{b.timeline.map((t, i) => <li key={i} className="grid gap-x-4 border-t border-line py-1.5 sm:grid-cols-[190px_1fr_auto]"><span className="num font-medium first-letter:uppercase">{t.when}</span><span>{t.what}</span><Badge code={t.status} /></li>)}</ul></Part>
        <Part id="b5" title="Money">{b.debt ? <DebtReport r={b.debt.results} differences={b.debt.discrepancies} /> : <p className="text-soft">No report.</p>}</Part>
        <Part id="b6" title="Provisions that may be relevant" note={b.notice}><ProvisionList items={b.provisions} /></Part>
        <Part id="b7" title="Open questions and routes"><div className="grid gap-8 md:grid-cols-2"><ul className="list-disc ps-5">{b.open_questions.length ? b.open_questions.map((x) => <li key={x}>{x}</li>) : <li>None listed.</li>}</ul><ul>{b.pathways.map((x) => <li key={x.to} className="border-t border-line py-1.5"><strong>{x.to}.</strong> {x.why} <span className="text-soft">Decided by: {x.who_decides}.</span></li>)}</ul></div></Part>
      </div>
    </div>
  );
}

function Drafts({ r, base, post, works, mine }: C) {
  const { can } = useMe();
  const [sel, setSel] = useState<string | null>(null);
  const [edit, setEdit] = useState<string | null>(null);
  const d: Draft | undefined = r.drafts.find((x) => x.id === sel) ?? r.drafts.find((x) => x.status !== "SUPERSEDED") ?? r.drafts[0];
  const save = async () => {
    try {
      const x = (await post(`${base}/drafts`, { title: d!.title, body: edit, parent_id: d!.id }, "New version saved.")) as { draft: Draft };
      setSel(x.draft.id);
      setEdit(null);
    } catch (e) {
      problem(e);
    }
  };
  const blocks = d?.findings.filter((f) => f.level === "BLOCK") ?? [];
  const prepare = async () => {
    try {
      const x = (await post(`${base}/case-file`, {}, "The full legal document is ready. Check it, change it, then approve it.")) as { draft: Draft };
      setSel(x.draft.id);
      setEdit(null);
    } catch (e) {
      problem(e);
    }
  };
  return (
    <div className="grid gap-8 lg:grid-cols-[250px_1fr]">
      <div>
        {works && <><Button look="solid" className="mb-2 w-full py-2.5" onClick={() => void prepare()}><FileText size={16} aria-hidden />Prepare the full legal document</Button><p className="mb-3 text-[14px] text-soft">Parties, facts, past record, account, liabilities, differences, grounds, evidence and requests, filled from the case. You change and approve it.</p></>}
        {works && <FormDialog trigger={<Button className="w-full">Shorter draft from the brief</Button>} title="New draft" note="Starts from the current case brief. You can then edit every word." submit="Create draft" onSubmit={async (f) => { const x = (await post(`${base}/drafts`, { kind: f.get("k"), title: f.get("t") }, "Draft created.")) as { draft: Draft }; setSel(x.draft.id); }}><Field label="Type">{(i) => <select id={i} name="k" className="field"><option value="LEGAL_COMPLAINT">Complaint</option><option value="REPRESENTATION">Representation to a department</option>{can("legal.act") && <option value="PETITION_FOR_LAWYER_REVIEW">High Court petition, for a lawyer to assess</option>}</select>}</Field><Field label="Title">{(i) => <input id={i} name="t" className="field" required minLength={3} defaultValue={`Complaint for case ${r.reference}`} />}</Field></FormDialog>}
        <ul className="mt-3 border-y border-line">{r.drafts.map((x) => <li key={x.id}><button type="button" onClick={() => { setSel(x.id); setEdit(null); }} aria-current={x.id === d?.id} className={clsx("block w-full border-b border-s-4 border-b-line px-3 py-2 text-start", x.id === d?.id ? "border-s-madder-700 bg-madder-50" : "border-s-transparent hover:bg-mist", x.status === "SUPERSEDED" && "text-soft")}><span className="block font-medium">{x.title}</span><span className="text-[14px]">Version {x.version}, {day(x.created_at)} <Badge code={x.status} /></span></button></li>)}</ul>
      </div>
      {d ? (
        <div className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            {edit === null ? <>
              {works && d.status === "DRAFT" && <Button onClick={() => setEdit(d.body)}>Edit</Button>}
              {works && d.status === "APPROVED" && <Button onClick={() => setEdit(d.body)}>Make a new version</Button>}
              {mine && works && d.status === "DRAFT" && <FormDialog trigger={<Button look="solid"><Check size={16} aria-hidden />Approve as lawyer</Button>} title="Approve this draft" note="You confirm that you, as an authorised lawyer, have read and checked it. Approval does not send it anywhere." submit="Approve draft" onSubmit={(f) => post(`/legal/drafts/${d.id}/approve`, { comment: f.get("c"), checked_flags: f.get("ok") === "on" }, "Draft approved.")}><Field label="Comment">{(i) => <textarea id={i} name="c" className="field" rows={3} required minLength={5} />}</Field>{blocks.length > 0 && <label className="flex gap-2"><input type="checkbox" name="ok" className="mt-1" required /><span>I have checked each problem listed above this draft.</span></label>}</FormDialog>}
              <a href={`/api/legal/drafts/${d.id}/docx`} className="inline-flex items-center gap-1.5 rounded border border-indigo-900/40 px-3 py-1.5 font-medium text-indigo-900 hover:bg-indigo-50"><Download size={16} aria-hidden />Word file</a>
            </> : <><Button look="solid" onClick={save}>Save new version</Button><Button onClick={() => setEdit(null)}>Discard changes</Button></>}
            {d.approved_by && <span className="text-soft">Approved by {d.approved_by.name}, {day(d.approved_at)}: “{d.approval_comment}”</span>}
          </div>
          {d.findings.length > 0 && <details open={blocks.length > 0} className={clsx("mb-4 border-s-4 px-3 py-2", blocks.length ? "border-madder-700 bg-madder-50" : "border-haldi-600 bg-haldi-100/50")}><summary className="cursor-pointer font-semibold">{blocks.length ? `${blocks.length} problem(s) to check` : `${d.findings.length} source(s) to compare with the official text`}</summary><ul className="mt-1 list-disc ps-5">{d.findings.map((f, i) => <li key={i}><strong>{f.check}:</strong> {f.message}</li>)}</ul></details>}
          {edit === null ? <div className="border border-line p-5 sm:p-8"><Doc text={d.body} /></div> : <><div className="mb-1 flex justify-end"><Mic id="draft-text" label="Draft text" /></div><textarea id="draft-text" aria-label="Draft text" className="field font-doc min-h-[70vh] leading-relaxed" value={edit} onChange={(e) => setEdit(e.target.value)} /></>}
        </div>
      ) : <Empty>No drafts yet.</Empty>}
    </div>
  );
}

const STEPS = ["Lawyer proposes", "Worker agrees", "Coordinator approves", "Person confirms filing"];
function Filings({ r, base, post, works, mine }: C) {
  const { me, can } = useMe();
  const approved = r.drafts.filter((d) => d.status === "APPROVED");
  const recipients = ["DEPUTY_COMMISSIONER", "VIGILANCE_COMMITTEE", "LABOUR_DEPARTMENT", "POLICE", "HUMAN_RIGHTS_INSTITUTION", "MAGISTRATE", "SESSIONS_COURT", "LABOUR_COURT", "HIGH_COURT", "GOVERNMENT_DEPARTMENT_OR_MINISTRY", "OTHER"];
  const det: [string, string, string][] = [["remedy_available", "Is this remedy legally available here?", "Say why."], ["other_remedies", "Must other remedies be tried first?", "Name the ones you considered."], ["jurisdiction", "Which court or office has jurisdiction?", ""], ["procedure", "Is a petition, application or complaint needed?", ""], ["recipient_is_appropriate", "Why is this recipient the right one?", "A minister is not a court."]];
  return (
    <Section title="Sending the case outside Azad Ledger Agent" note="Azad Ledger Agent never sends anything by itself. Four steps, each by a named person." action={mine && works && (approved.length ? (
      <FormDialog wide trigger={<Button look="solid">Propose a submission</Button>} title="Propose a submission" note="Your answers are kept with the case. The worker and the legal coordinator must agree next." submit="Propose" onSubmit={(f) => post(`${base}/filings`, { draft_id: f.get("draft"), recipient_type: f.get("rt"), recipient_name: f.get("rn"), procedure_type: f.get("pt"), determinations: Object.fromEntries(det.map(([k]) => [k, f.get(k)])) }, "Proposal saved. The worker's consent is needed next.")}>
        <div className="grid gap-x-4 sm:grid-cols-2"><Field label="Approved draft">{(i) => <select id={i} name="draft" className="field">{approved.map((d) => <option key={d.id} value={d.id}>{d.title}, version {d.version}</option>)}</select>}</Field><Field label="Recipient type">{(i) => <select id={i} name="rt" className="field">{recipients.map((x) => <option key={x} value={x}>{words(x)}</option>)}</select>}</Field><Field label="Exact office or court">{(i) => <input id={i} name="rn" className="field" required minLength={3} />}</Field><Field label="Procedure">{(i) => <input id={i} name="pt" className="field" required minLength={3} placeholder="Complaint, application, petition" />}</Field></div>
        {det.map(([k, l, h]) => <Field key={k} label={l} hint={h}>{(i) => <textarea id={i} name={k} className="field" rows={2} required minLength={10} />}</Field>)}
      </FormDialog>) : <span className="text-soft">Approve a draft first.</span>)}>
      {!r.filings.length && <Empty>Nothing has been proposed or sent.</Empty>}
      {r.filings.map((f: Filing) => {
        const at = f.status === "CONFIRMED_SUBMITTED" ? 4 : f.status === "APPROVED_FOR_SUBMISSION" ? 3 : f.has_consent ? 2 : 1;
        return (
          <article key={f.id} className="mb-8 border-t-2 border-ink pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-[18px] font-semibold">{f.procedure_type} to {f.recipient_name}</h3><Badge code={f.status} /></div>
            {f.status !== "DECLINED" && <ol className="my-3 grid gap-2 sm:grid-cols-4">{STEPS.map((s, i) => <li key={s} className={clsx("border-t-4 pt-1", i < at ? "border-neem-600" : i === at ? "border-madder-700 font-semibold" : "border-line text-soft")}>{i < at && <Check size={15} className="me-1 inline text-neem-800" aria-label="Done" />}{s}</li>)}</ol>}
            <p className="text-soft">Proposed by {f.proposed_by.name}, {moment(f.created_at)}.{f.approved_by && ` Approved by ${f.approved_by.name}, ${moment(f.approved_at)}: “${f.approval_comment}”.`}{f.confirmed_by && ` ${f.confirmed_by.name} confirmed it was filed on ${day(f.filed_on)}${f.filing_number ? `, number ${f.filing_number}` : ""}.`}</p>
            <details className="mt-2"><summary className="cursor-pointer text-indigo-700">The lawyer's reasons</summary><dl className="mt-1">{det.map(([k, l]) => <div key={k} className="border-t border-line py-1.5"><dt className="font-medium">{l}</dt><dd>{f.determinations[k]}</dd></div>)}</dl></details>
            <div className="mt-3 flex flex-wrap gap-2">
              {f.status === "PROPOSED" && !f.has_consent && works && <FormDialog trigger={<Button>Record the worker's answer</Button>} title="Did the worker agree?" note={`Explain in their language: what is sent, to ${f.recipient_name}, what may happen, and that they can say no. The worker can also answer in the worker portal.`} submit="Save answer" onSubmit={(x) => post(`/legal/filings/${f.id}/consent`, { granted: x.get("g") === "yes", method: x.get("m"), explained: x.get("e") === "on", note: x.get("n") }, "Answer recorded.")}><Field label="Answer">{(i) => <select id={i} name="g" className="field"><option value="yes">Yes, the worker agrees</option><option value="no">No</option></select>}</Field><Field label="How">{(i) => <select id={i} name="m" className="field"><option value="IN_PERSON">In person</option><option value="PHONE">By phone</option></select>}</Field><Field label="What was said">{(i) => <input id={i} name="n" className="field" required minLength={5} />}</Field><label className="flex gap-2"><input type="checkbox" name="e" required />I explained this in a language the worker understands</label></FormDialog>}
              {f.status === "PROPOSED" && can("filing.approve") && f.proposed_by.id !== me.id && <><FormDialog trigger={<Button look="solid" disabled={!f.has_consent}>Approve submission</Button>} title="Approve this submission" note="After this, a person may file it. Azad Ledger Agent sends nothing." submit="Approve" onSubmit={(x) => post(`/legal/filings/${f.id}/decide`, { decision: "APPROVED", comment: x.get("c") }, "Submission approved.")}><Field label="Comment">{(i) => <textarea id={i} name="c" className="field" rows={3} required minLength={5} />}</Field></FormDialog><FormDialog trigger={<Button>Decline</Button>} title="Decline this submission" submit="Decline" onSubmit={(x) => post(`/legal/filings/${f.id}/decide`, { decision: "DECLINED", comment: x.get("c") }, "Submission declined.")}><Field label="Reason">{(i) => <textarea id={i} name="c" className="field" rows={3} required minLength={5} />}</Field></FormDialog>{!f.has_consent && <span className="self-center text-soft">Waiting for the worker's consent.</span>}</>}
              {f.status === "APPROVED_FOR_SUBMISSION" && works && <FormDialog trigger={<Button look="solid">Confirm it was filed</Button>} title="Confirm the filing" note="Only after it has really been handed in. This changes the case status." submit="Confirm filing" onSubmit={(x) => post(`/legal/filings/${f.id}/confirm`, { filed_on: x.get("d"), filing_number: str(x, "n"), i_confirm_it_was_actually_filed: x.get("y") === "on" }, "Filing confirmed.")}><Field label="Date filed">{(i) => <input id={i} name="d" type="date" className="field" required max={new Date().toISOString().slice(0, 10)} />}</Field><Field label="Receipt or case number">{(i) => <input id={i} name="n" className="field" />}</Field><label className="flex gap-2"><input type="checkbox" name="y" required />I confirm it was actually filed</label></FormDialog>}
            </div>
          </article>
        );
      })}
    </Section>
  );
}

function FollowUp({ r, base, post, works }: C) {
  const { can } = useMe();
  return (
    <>
      {r.escalations.map((e) => (
        <Section key={e.id} title={`Escalation level ${e.level}`} note={`${e.reason} Raised ${moment(e.raised_at)}. This is an internal service target, not a legal deadline.`} action={<Badge code={e.status} />}>
          <ul>{e.recommendations.map((x) => <li key={x.code} className={clsx("border-t border-line py-2", e.chosen_pathway === x.code && "bg-neem-100 px-2")}><strong>{x.title}</strong>{e.chosen_pathway === x.code && " (chosen)"}<p className="max-w-[80ch]">{x.explanation}</p><p className="text-[14px] text-soft">{x.automatic ? x.who_decides : `Decided by: ${x.who_decides}`}</p></li>)}</ul>
          {e.decision_note && <p className="mt-2 border-s-4 border-neem-600 ps-3">{e.decided_by?.name ?? "System"}, {moment(e.decided_at)}: {e.decision_note}</p>}
          {e.status === "RECOMMENDED" && can("referral.assign") && <div className="mt-3 flex gap-2">
            <FormDialog trigger={<Button look="solid">Choose a route</Button>} title="Choose a route" note="This starts work on the route. Nothing leaves Azad Ledger Agent without a lawyer's draft, the worker's consent and approval. To change lawyer, use Reassign at the top." submit="Save choice" onSubmit={(f) => post(`/legal/escalations/${e.id}/decide`, { decision: "APPROVED", pathway: f.get("p"), note: f.get("n") }, "Choice recorded.")}><Field label="Route">{(i) => <select id={i} name="p" className="field">{e.recommendations.filter((x) => !x.automatic).map((x) => <option key={x.code} value={x.code}>{x.title}</option>)}</select>}</Field><Field label="Reason and next step">{(i) => <textarea id={i} name="n" className="field" rows={3} required minLength={5} />}</Field></FormDialog>
            <FormDialog trigger={<Button>Not needed</Button>} title="No escalation needed" submit="Save" onSubmit={(f) => post(`/legal/escalations/${e.id}/decide`, { decision: "DECLINED", note: f.get("n") }, "Recorded.")}><Field label="Reason">{(i) => <textarea id={i} name="n" className="field" rows={3} required minLength={5} />}</Field></FormDialog></div>}
          <details className="mt-3"><summary className="cursor-pointer text-indigo-700">Escalation brief</summary><div className="mt-2 border border-line p-4"><Doc text={e.brief} /></div></details>
        </Section>
      ))}
      <Section title="Follow-up dates" action={works && <FormDialog trigger={<Button>Add a date</Button>} title="Add a follow-up date" submit="Add date" onSubmit={(f) => post(`${base}/follow-ups`, { due_on: f.get("d"), purpose: f.get("p") }, "Follow-up added.")}><Field label="Date">{(i) => <input id={i} type="date" name="d" className="field" required />}</Field><Field label="What must happen">{(i) => <input id={i} name="p" className="field" required minLength={3} />}</Field></FormDialog>}>
        {r.follow_ups.length ? <ul>{r.follow_ups.map((f) => <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-line py-2"><span className={clsx(f.completed_at && "text-soft line-through")}><strong className="num">{day(f.due_on)}</strong> {f.purpose}</span>{f.completed_at ? <Badge tone="good">Done</Badge> : works && <Button small onClick={() => post(`/legal/follow-ups/${f.id}/complete`, {}, "Marked as done.").catch(problem)}>Mark done</Button>}</li>)}</ul> : <p className="text-soft">No dates set.</p>}
      </Section>
      <Section title="Lawyers on this case"><ul>{r.assignments.map((a, i) => <li key={i} className="border-t border-line py-2"><strong>{a.lawyer.name}</strong>, from {day(a.assigned_at)}{a.ended_at ? ` to ${day(a.ended_at)} (${a.end_reason})` : ""}. {a.acknowledged_at ? `Accepted ${day(a.acknowledged_at)}.` : "Never accepted."}</li>)}</ul></Section>
    </>
  );
}

function Files({ r, base, works }: C) {
  const cache = useQueryClient();
  return (
    <>
      <Section title="Evidence approved for legal use" note="Each opening is recorded.">
        {r.evidence.length ? <div className="grid gap-6 md:grid-cols-2">{r.evidence.map((e) => { const u = `/api${base}/evidence/${e.id}`; return <figure key={e.id}>{e.mime.startsWith("image/") ? <a href={u} target="_blank" rel="noreferrer"><img src={u} alt={words(e.kind)} className="max-h-[420px] w-full border border-line object-contain" /></a> : <a href={u} target="_blank" rel="noreferrer" className="flex items-center gap-2 text-indigo-700 underline"><FileText aria-hidden />Open {words(e.kind).toLowerCase()}</a>}<figcaption className="mt-1 text-[14px]">{words(e.kind)}{e.page && `, page ${e.page} of ${e.pages}`}. <span className="num text-soft">Fingerprint {e.sha256.slice(0, 16)}</span>{e.issues.length > 0 && <ul className="list-disc ps-5">{e.issues.map((x) => <li key={x}>{x}</li>)}</ul>}</figcaption>{e.ocr && <details className="mt-1"><summary className="cursor-pointer text-indigo-700">Text as read by the computer</summary><pre dir="auto" className="whitespace-pre-wrap bg-mist p-3 font-sans">{e.ocr.corrected_text ?? e.ocr.text}</pre><English text={e.ocr.corrected_text ?? e.ocr.text} lang={r.statement?.language} /></details>}</figure>; })}</div> : <Empty>No evidence has been approved for the legal team yet. Ask the caseworker.</Empty>}
      </Section>
      <Section title="Legal documents" action={works && <FormDialog trigger={<Button>Upload a document</Button>} title="Upload a document" note="PDF or photo." submit="Upload" onSubmit={async (f) => { await api.post(`${base}/documents`, f); toast.success("Document uploaded."); await cache.invalidateQueries(); }}><Field label="Title">{(i) => <input id={i} name="title" className="field" required minLength={2} />}</Field><Field label="File">{(i) => <input id={i} type="file" name="file" required accept="application/pdf,image/*" />}</Field></FormDialog>}>
        {r.documents.length ? <ul>{r.documents.map((d) => <li key={d.id} className="border-t border-line py-2"><a href={`/api/legal/documents/${d.id}`} target="_blank" rel="noreferrer" className="font-medium text-indigo-700 underline">{d.title}</a> <span className="text-soft">{day(d.at)}, {Math.round(d.size / 1024)} KB</span></li>)}</ul> : <p className="text-soft">None yet.</p>}
      </Section>
    </>
  );
}

function Log({ r }: C) {
  return (
    <div className="grid gap-8 lg:grid-cols-[2fr_1fr]">
      <Section title="Every action" note="Opening the case is logged but does not count as action."><ol>{r.actions.map((a) => <li key={a.id} className={clsx("grid gap-x-4 border-t border-line py-2 sm:grid-cols-[130px_1fr]", a.action === "VIEWED" && "text-soft")}><span className="num text-[14px] text-soft">{moment(a.at)}</span><span><strong className={clsx(a.action === "VIEWED" && "font-normal")}>{words(a.action)}</strong>, {a.by.name}<span className="block whitespace-pre-wrap">{a.details}</span></span></li>)}</ol></Section>
      <Section title="Advice and recommendations">{r.reviews.length ? <ul>{r.reviews.map((x) => <li key={x.id} className="border-t border-line py-2"><strong>{x.type === "ADVICE" ? "Advice" : "Recommended proceedings"}</strong>, {x.by.name}, {day(x.at)}<p className="whitespace-pre-wrap">{x.conclusion}</p></li>)}</ul> : <p className="text-soft">None recorded yet.</p>}</Section>
    </div>
  );
}
