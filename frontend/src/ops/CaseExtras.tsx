import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Copy, Download, FileText, Plus, Printer, RefreshCw, Trash2 } from "lucide-react";
import { useId, useState } from "react";
import { toast } from "sonner";
import { api } from "../lib/api";
import { day, LANG_NAME, words } from "../lib/format";
import type { CaseDetail, Evidence } from "../lib/types";
import { useMe } from "../Staff";
import { type Entry, Reach, Source, StatusBadge } from "../ui/Directory";
import { English, foreign, langOf, Words } from "../ui/English";
import { Badge, Button, Doc, Empty, Field, FormDialog, Loading, Notice, Original, Problem, Section } from "../ui/kit";
import { Mic } from "../ui/Voice";
import { AddFollowUp, type FollowUp, FollowUpRow } from "./FollowUps";

type Save = (w: Promise<unknown>, said: string) => Promise<void>;
const FileLink = ({ href, children }: { href: string; children: string }) => <a href={href} className="inline-flex items-center gap-1.5 rounded border border-indigo-900/40 bg-white px-3 py-1.5 font-medium text-indigo-900 hover:bg-indigo-50"><Download size={15} aria-hidden />{children}</a>;

// ------------------------------------------------------------------ readable summary

interface Sum { parts: { title: string; lines: string[] }[]; own_language: { language: string; lines: string[] }; worker_added: string | null; statement: string | null; translation: string | null; translated_by_person: boolean }
export function ReadableSummary({ c, base }: { c: CaseDetail; base: string }) {
  const q = useQuery({ queryKey: ["summary", c.id, c.updated_at], queryFn: () => api.get<Sum>(`${base}/summary`) });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const s = q.data;
  return (
    <Section title="Complaint summary" note="One page, in plain words. Built only from the answers, papers and checks in this case." action={<span className="no-print flex gap-2"><Button onClick={() => window.print()}><Printer size={15} aria-hidden />Print</Button><FileLink href={`/api${base}/summary.docx`}>Word</FileLink></span>}>
      <dl className="grid border-y-4 border-double border-indigo-900 md:grid-cols-[170px_1fr]">
        {s.statement && <div className="contents"><dt className="border-line pt-2 font-semibold md:border-t md:py-2">Their story</dt><dd className="pb-2 text-[16px] md:border-t md:border-line md:py-2">{!foreign(s.statement) ? <p className="whitespace-pre-wrap">{s.statement}</p> : s.translation ? <><p className="whitespace-pre-wrap">{s.translation}</p><p className="text-[13px] text-soft">{s.translated_by_person ? "Translated by a person" : "Computer translation"} from {LANG_NAME[langOf(s.statement, s.own_language.language) as keyof typeof LANG_NAME]}. The original is below.</p></> : <English text={s.statement} lang={s.own_language.language} />}</dd></div>}
        {s.parts.map((p) => <div key={p.title} className="contents"><dt className={clsx("border-line pt-2 font-semibold md:border-t md:py-2", p.title === "Danger" && "text-madder-700")}>{p.title}</dt><dd className="border-b border-line pb-2 text-[16px] md:border-b-0 md:border-t md:py-2">{p.lines.map((l) => <div key={l}><Words lang={s.own_language.language}>{l}</Words></div>)}</dd></div>)}
        {s.worker_added && <div className="contents"><dt className="border-line pt-2 font-semibold md:border-t md:py-2">They added</dt><dd className="pb-2 text-[16px] md:border-t md:border-line md:py-2"><Words lang={s.own_language.language}>{s.worker_added}</Words></dd></div>}
      </dl>
      {s.own_language.language !== "en" && s.own_language.lines.length > 0 && <details className="mt-2"><summary className="cursor-pointer text-indigo-700">The same in {LANG_NAME[s.own_language.language]}, as the worker saw it</summary><Original bare lang={s.own_language.language} className="mt-1 bg-indigo-50 px-4 py-3">{s.own_language.lines.map((l) => <p key={l}>{l}</p>)}</Original></details>}
    </Section>
  );
}

// ------------------------------------------------------------------ seven sources

interface Cell { value: string; raw: string; note: string; checked: boolean; evidence_id: string | null }
interface Compared { sources: { code: string; name: string }[]; rows: { topic: string; label: string; state: "SAME" | "DIFFERENT" | "ONE_SOURCE" | "NOTHING"; gap: string | null; ask: string | null; cells: Record<string, Cell[]> }[]; different: number; same: number; missing_sources: string[]; topics: { code: string; label: string; kind: string }[]; note: string }
const RESULT = { SAME: ["Agree", "good"], DIFFERENT: ["Differ", "warn"], ONE_SOURCE: ["One source", "neutral"], NOTHING: ["", "neutral"] } as const;

export function SevenSources({ c, base, save }: { c: CaseDetail; base: string; save: Save }) {
  const { can } = useMe();
  const q = useQuery({ queryKey: ["compare", c.id, c.updated_at], queryFn: () => api.get<Compared>(`${base}/compare`) });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const d = q.data;
  const rows = d.rows.filter((r) => r.state !== "NOTHING");
  return (
    <Section className="mb-10" title="What each source says" note={d.note} action={can("case.write") && <AddRecord d={d} c={c} base={base} save={save} />}>
      {!rows.length ? <Empty>Nothing to compare yet.</Empty> : <>
        <div className="overflow-x-auto"><table className="w-full min-w-[960px] border-y-4 border-double border-indigo-900"><thead><tr className="border-b border-indigo-900 text-[14px]"><th className="px-2 py-2 text-start font-semibold">Point</th>{d.sources.map((s) => <th key={s.code} className="px-2 py-2 text-start font-semibold">{s.name}</th>)}<th className="px-2 py-2 text-start font-semibold">Result</th></tr></thead><tbody>
          {rows.map((r) => <tr key={r.topic} className={clsx("border-b border-line align-top last:border-0", r.state === "DIFFERENT" && "bg-haldi-100/50")}><th scope="row" className="px-2 py-2 text-start font-medium">{r.label}</th>
            {d.sources.map((s) => <td key={s.code} className="px-2 py-2">{r.cells[s.code].length ? r.cells[s.code].map((x, i) => <div key={i} title={x.note} className={clsx(i > 0 && "mt-1 border-t border-line pt-1")}><span className="num font-semibold">{x.value}</span><span className="block text-[13px] leading-snug text-soft">{x.note}{s.code === "PAPERS" && !x.checked && <span className="block text-haldi-800">Not checked by a person</span>}</span></div>) : <span className="text-line" aria-label="nothing">–</span>}</td>)}
            <td className="px-2 py-2"><Badge tone={RESULT[r.state][1]}>{RESULT[r.state][0]}</Badge></td></tr>)}
        </tbody></table></div>
        {d.different > 0 && <div className="mt-4 grid gap-3 lg:grid-cols-2">{rows.filter((r) => r.state === "DIFFERENT").map((r) => <div key={r.topic} className="border-s-4 border-haldi-600 bg-haldi-100/40 p-3"><p className="font-semibold">{r.label}</p><p>{r.gap}</p><p><strong>Ask:</strong> {r.ask}</p></div>)}</div>}
        {d.missing_sources.length > 0 && <p className="mt-3 text-soft">Nothing yet from: {d.missing_sources.join(", ").toLowerCase()}. That is common and does not weaken the complaint.</p>}
      </>}
      {c.records.length > 0 && <details className="mt-3"><summary className="cursor-pointer font-medium text-indigo-700">Employer's records and earlier interviews ({c.records.length})</summary><ul>{c.records.map((r) => <li key={r.id} className="flex items-start justify-between gap-3 border-t border-line py-2"><span><strong><Words>{r.title}</Words></strong> <span className="text-soft">{words(r.kind)}{r.recorded_on && `, ${day(r.recorded_on)}`}{r.taken_by && `, ${r.taken_by}`}</span><div className="max-w-[80ch]"><Words>{r.text}</Words></div></span>{can("case.write") && <FormDialog trigger={<Button small look="quiet" aria-label={`Remove ${r.title}`}><Trash2 size={15} aria-hidden /></Button>} title="Remove this record?" note="The sources are compared again without it. The removal stays in the history." submit="Remove" look="danger" onSubmit={async () => { await save(api.del(`${base}/records/${r.id}`), "Removed."); }} />}</li>)}</ul></details>}
    </Section>
  );
}

function AddRecord({ d, c, base, save }: { d: Compared; c: CaseDetail; base: string; save: Save }) {
  return (
    <FormDialog wide trigger={<Button look="solid"><Plus size={16} aria-hidden />Add a record or interview</Button>} title="Add an employer's record or an earlier interview" note="Never ask the employer for papers. Use what the worker, a co-worker or an office already has." submit="Add and compare" onSubmit={async (f) => {
      const figures = Object.fromEntries(d.topics.map((t) => [t.code, String(f.get(`v_${t.code}`) ?? "")]).filter(([, v]) => v));
      await api.post(`${base}/records`, { kind: f.get("kind"), title: f.get("title"), recorded_on: f.get("on") || null, taken_by: f.get("by") || null, text: f.get("text"), evidence_id: f.get("ev") || null, figures });
      await save(Promise.resolve(), "Added. All sources were compared again.");
    }}>
      <div className="grid gap-x-4 sm:grid-cols-2">
        <Field label="What is it?">{(i) => <select id={i} name="kind" className="field"><option value="EMPLOYER_RECORD">Employer's record</option><option value="PREVIOUS_INTERVIEW">Earlier interview</option></select>}</Field><Field label="Short name">{(i) => <input id={i} name="title" type="text" className="field" required minLength={3} placeholder="For example: page of the clerk's register" />}</Field>
        <Field label="Date of the record">{(i) => <input id={i} name="on" type="date" className="field" />}</Field><Field label="Who took it down">{(i) => <input id={i} name="by" type="text" className="field" />}</Field>
      </div>
      <Field label="What it says">{(i) => <textarea id={i} name="text" className="field" rows={4} required minLength={3} />}</Field>
      <fieldset className="mb-3"><legend className="mb-1 font-medium">Points to compare <span className="font-normal text-soft">(fill in only what it says)</span></legend><div className="grid gap-x-4 sm:grid-cols-2">{d.topics.map((t) => <Field key={t.code} label={`${t.label}${t.kind === "money" ? " (Rs.)" : t.kind === "year" ? " (year)" : ""}`}>{(i) => t.kind === "yesno" ? <select id={i} name={`v_${t.code}`} className="field"><option value="">Not mentioned</option><option value="YES">Yes</option><option value="NO">No</option><option value="SOMETIMES">Sometimes</option></select> : <input id={i} name={`v_${t.code}`} type="number" min={0} className="field" />}</Field>)}</div></fieldset>
      {c.evidence.length > 0 && <Field label="File in this case that shows it">{(i) => <select id={i} name="ev" className="field"><option value="">None</option>{c.evidence.map((e, n) => <option key={e.id} value={e.id}>File {n + 1}: {words(e.kind)}, {day(e.uploaded_at)}</option>)}</select>}</Field>}
    </FormDialog>
  );
}

// ------------------------------------------------------------------ the text of a paper

/** Photo on one side, its words on the other. Correct them by typing or speaking, then send the text back through the Evidence Agent. */
export function PaperText({ d, c, base, save }: { d: Evidence; c: CaseDetail; base: string; save: Save }) {
  const { can } = useMe();
  const id = useId();
  const has = d.ocr?.corrected_text ?? d.ocr?.text ?? "";
  const [text, setText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const write = can("case.write");
  const shown = text ?? has;
  const go = async (work: Promise<unknown>, said: string) => { setBusy(true); await save(work, said); setBusy(false); setText(null); };
  return (
    <section className="mb-4">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">Text of this paper {d.ocr && <Badge tone={d.ocr.corrected_text ? "good" : "warn"}>{d.ocr.corrected_text ? "Corrected by a person" : "Read by computer, not checked"}</Badge>}</h3>{write && d.ocr && <Mic id={id} label="Text of this paper" />}</div>
      {d.ocr ? <>
        <textarea id={id} dir="auto" rows={Math.min(14, Math.max(5, shown.split("\n").length + 1))} readOnly={!write} className="field font-sans" aria-label="Text of this paper" value={shown} onChange={(e) => setText(e.target.value)} placeholder="Nothing could be read. Type what the paper says." />
        <p className="text-[13px] text-soft">{d.ocr.engine}{d.ocr.confidence && `, ${Math.round(Number(d.ocr.confidence))}% sure. That can still be wrong`}. The first reading is always kept.</p>
        <English text={has} lang={c.complaint.language} className="mt-2 max-h-80 overflow-y-auto" />
        <div className="mt-2 flex flex-wrap gap-2">
          {write && <Button look="solid" small busy={busy} disabled={!shown.trim() || (text === null && Boolean(d.ocr.corrected_text))} onClick={() => void go(api.post(`${base}/evidence/${d.id}/use-text`, { body: shown }), "Text sent again. Dates and amounts were taken from it.")}>{text === null ? "The text is right. Use it" : "Save the text and send it again"}</Button>}
          <Button small onClick={() => void navigator.clipboard.writeText(shown).then(() => toast.success("Text copied."))}><Copy size={14} aria-hidden />Copy</Button>
          {has && <a className="inline-flex items-center gap-1.5 rounded border border-indigo-900/40 px-2 py-1 text-[13px] font-medium text-indigo-900 hover:bg-indigo-50" href={`/api${base}/evidence/${d.id}/text.docx`}><Download size={14} aria-hidden />Word</a>}
          {write && <ReadAgain d={d} c={c} go={(b) => go(api.post(`${base}/evidence/${d.id}/read`, b), "The paper was read again.")} label="Read again" />}
        </div>
      </> : write ? <><p className="mb-2 text-soft">Not turned into text yet.</p><ReadAgain d={d} c={c} go={(b) => go(api.post(`${base}/evidence/${d.id}/read`, b), "The paper was turned into text.")} label="Turn into text" /></> : <p className="text-soft">Not turned into text yet.</p>}
    </section>
  );
}

function ReadAgain({ d, c, go, label }: { d: Evidence; c: CaseDetail; go: (b: unknown) => Promise<void>; label: string }) {
  return (
    <FormDialog trigger={<Button small><RefreshCw size={14} aria-hidden />{label}</Button>} title={label} note="Choose the language on the paper. Rows that a person has already checked stay as they are." submit={label} onSubmit={(f) => go({ language: f.get("lang"), handwritten: f.get("hand") === "on" })}>
      <Field label="Language on the paper">{(i) => <select id={i} name="lang" className="field" defaultValue={c.complaint.language}>{Object.entries(LANG_NAME).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field><label className="flex gap-2"><input type="checkbox" name="hand" defaultChecked={Boolean(d.handwritten)} />Written by hand</label>
    </FormDialog>
  );
}

// ------------------------------------------------------------------ legal document

export function LegalDocument({ c, base }: { c: CaseDetail; base: string }) {
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["legal-document", c.id, c.updated_at], queryFn: () => api.get<{ text: string }>(`${base}/legal-document`), enabled: open });
  return (
    <Section title="Full legal document" note="Laid out the way a lawyer prepares a case file: parties, facts, past record, account, liabilities on both sides, points that differ, grounds, evidence and what is asked for. The lawyer completes and signs it." action={<FileLink href={`/api${base}/legal-document.docx`}>Word</FileLink>}>
      {!open ? <Button look="solid" onClick={() => setOpen(true)}><FileText size={16} aria-hidden />Prepare and show it here</Button> : !q.data ? q.error ? <Problem error={q.error} /> : <Loading /> : <div className="max-h-[75vh] overflow-y-auto border-2 border-line p-5"><Doc text={q.data.text} /></div>}
    </Section>
  );
}

// ------------------------------------------------------------------ jobs, shelters and services

interface Rec extends Entry { why: string[]; take_care: string[] }
interface Recs { groups: { need: string; title: string; reason: string; items: Rec[] }[]; work_ideas: string[]; work_rule: string; note: string }
export function Recommendations({ c, base, save }: { c: CaseDetail; base: string; save: Save }) {
  const { can } = useMe();
  const q = useQuery({ queryKey: ["recs", c.id, c.updated_at], queryFn: () => api.get<Recs>(`${base}/recommendations`) });
  const [open, setOpen] = useState<string | null>(null);
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const d = q.data;
  const chosen = new Set(c.rehabilitation?.tasks.map((t) => t.organisation?.id).filter(Boolean));
  const at = open ?? d.groups[0]?.need;
  const g = d.groups.find((x) => x.need === at);
  return (
    <Section title={`Where this family can get help${c.district ? ` near ${c.district}` : ""}`} note={d.note}>
      <div className="mb-3 flex flex-wrap gap-1" role="group" aria-label="Kind of help">{d.groups.map((x) => <button key={x.need} type="button" aria-pressed={at === x.need} onClick={() => setOpen(x.need)} className={clsx("rounded px-3 py-1.5", at === x.need ? "bg-indigo-900 font-semibold text-white" : "bg-mist hover:bg-indigo-100")}>{x.title}</button>)}</div>
      {g && <div>
        <p className="mb-1"><strong>Why:</strong> {g.reason}</p>
        {g.need === "EMPLOYMENT" && <Notice tone="warn"><strong>{d.work_rule}</strong><ul className="mt-1 list-disc ps-5">{d.work_ideas.map((x) => <li key={x}>{x}</li>)}</ul></Notice>}
        {!g.items.length && <Empty>Nothing listed yet for this. An administrator can add organisations and jobs.</Empty>}
        <ul>{g.items.map((e) => (
          <li key={e.id} className="grid gap-3 border-t border-line py-3 md:grid-cols-[1fr_auto]">
            <div>
              <h3 className="text-[17px] font-semibold leading-snug">{e.name} <span className="text-[14px] font-normal text-soft">{[e.kind_name, e.office, e.district].filter(Boolean).join(", ")}</span></h3>
              <p className="flex flex-wrap gap-x-3 text-neem-800">{e.why.map((w) => <span key={w}>{w}</span>)}</p>
              {e.about && <p className="max-w-[75ch]">{e.about}</p>}
              {e.details.pay && <p>Pay: {e.details.pay}.</p>}
              {e.take_care.map((w) => <p key={w} className="text-haldi-800">{w}</p>)}
              {e.conditions && <p className="max-w-[75ch]"><strong>Good to know:</strong> {e.conditions}</p>}
              {e.caution && <p className="text-haldi-800">{e.caution}</p>}
              <Reach e={e} /><Source e={e} />
            </div>
            <div className="flex flex-col items-start gap-2 md:items-end">{e.is_example ? <Badge tone="warn">Not confirmed yet</Badge> : <StatusBadge s={e.status} />}
              {chosen.has(e.id) ? <Badge tone="good">In the plan</Badge> : can("rehab.write") && <FormDialog trigger={<Button small look="solid">Add to the plan</Button>} title={`Ask ${e.name} for help?`} note="This adds a task to call them. The app contacts nobody." submit="Add to the plan" onSubmit={async (f) => { await api.post(`${base}/recommendations/${e.id}`, { need: g.need, worker_agrees: f.get("yes") === "on", share_details: f.get("share") === "on", note: f.get("note"), days: Number(f.get("days")) }); await save(Promise.resolve(), "Added to the plan and to the follow-ups."); }}>
                <label className="mb-2 flex gap-2"><input type="checkbox" name="yes" required className="mt-1" />The worker wants this and agrees that we ask</label><label className="mb-3 flex gap-2"><input type="checkbox" name="share" className="mt-1" />The worker also agrees that we give their name and place</label>
                <Field label="Call within (days)">{(i) => <input id={i} name="days" type="number" min={0} max={60} defaultValue={2} className="field" />}</Field><Field label="Note for the caller">{(i) => <textarea id={i} name="note" className="field" rows={2} />}</Field></FormDialog>}
            </div>
          </li>))}</ul>
      </div>}
    </Section>
  );
}

// ------------------------------------------------------------------ follow-ups of one case

export function CaseFollowUps({ c, base }: { c: CaseDetail; base: string }) {
  const { can } = useMe();
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["followups", c.id], queryFn: () => api.get<{ items: FollowUp[]; how: string | null }>(`${base}/followups`) });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  return (
    <Section title="Follow-ups" note={q.data.how ?? undefined} action={can("case.write") && <AddFollowUp base={base} trigger={<Button look="solid"><Plus size={16} aria-hidden />Add a follow-up</Button>} />}>
      {q.data.items.length ? <ul>{q.data.items.map((f) => <FollowUpRow key={f.id} f={f} plain reload={() => cache.invalidateQueries()} />)}</ul> : <Empty>None yet. The app plans three check-ins when a person verifies the case.</Empty>}
    </Section>
  );
}
