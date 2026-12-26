import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { BellRing, CalendarDays, Download, ExternalLink, Landmark, Phone, Plus, Send } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { day } from "../lib/format";
import { useMe } from "../Staff";
import { type Entry, Source } from "../ui/Directory";
import { Words } from "../ui/English";
import { Badge, Button, Empty, Field, FormDialog, Loading, Notice, problem, Problem, Tabs } from "../ui/kit";

interface District {
  district: string; standing: "UNKNOWN" | "ACTIVE" | "NOT_ACTIVE"; complaint_cell: string; ngo_seat: string; contact: string | null; next_meeting: string | null; note: string | null; checked_on: string | null; checked_by: string | null; old: boolean;
  news: { on: string; text: string; url: string } | null; ready: { id: string; reference: string; work: string | null; danger: boolean; protected: boolean }[]; sent: number; open_cases: number;
}
interface Letter { id: string; from_lawyer: boolean; referral_id?: string; case_id: string; reference: string; office_name: string; sent_on: string; number: string | null; remind_on: string | null; status: "WAITING" | "REPLIED" | "CLOSED" | "LEGAL"; late: boolean; days: number; replied_on: string | null; reply: string | null; note: string | null; sent_by: string | null }
interface Data { districts: District[]; week: { from: string; to: string }; letters: Letter[]; offices: Record<string, string>; cases: { id: string; reference: string; district: string | null; checked: boolean }[] }

const RULES = "https://sindhlaws.gov.pk/setup/publications_SindhCode/PUB-NEW-22-000005.pdf";
const HRW = "https://voicepk.net/2026/12/pakistans-farmworkers-face-exploitation-unsafe-conditions-amid-gaps-in-labour-protection-hrw-report/";
const YES: Record<string, string> = { YES: "Yes", NO: "No", UNKNOWN: "Not known yet" };
const iso = (d = 0) => new Date(Date.now() + d * 864e5).toLocaleDateString("en-CA");
const Out = ({ href, children }: { href: string; children: ReactNode }) => <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-indigo-700 underline">{children}<ExternalLink size={14} aria-hidden /></a>;
const Pick = ({ id, name, value, items }: { id: string; name: string; value: string; items: [string, string][] }) => <select id={id} name={name} defaultValue={value} className="field">{items.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>;

export const useGovernmentCount = () => useQuery({ queryKey: ["government", "count"], queryFn: () => api.get<{ late: number }>("/government/count"), refetchInterval: 120_000 });

export default function Government() {
  const [tab, setTab] = useState("committees");
  const q = useQuery({ queryKey: ["government"], queryFn: () => api.get<Data>("/government") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const d = q.data;
  const late = d.letters.filter((x) => x.late).length;
  return (
    <>
      <h1 className="text-[28px] font-semibold leading-tight">Government help and supports</h1>
      <p className="mb-4 max-w-[80ch] text-[16px] text-soft">Which government office can help, what was sent to it, and what it answered. The app sends nothing by itself. A person sends, after the worker agrees.</p>
      <Tabs value={tab} onChange={setTab} items={[
        { id: "committees", label: "Vigilance committees", body: <Committees d={d} /> },
        { id: "sent", label: "Sent and replies", count: late || d.letters.filter((x) => x.status === "WAITING").length || undefined, warn: late > 0, body: <Letters d={d} /> },
        { id: "report", label: "Report for government", body: <Report /> },
        { id: "offices", label: "Offices and helplines", body: <Offices /> },
      ]} />
    </>
  );
}

function Committees({ d }: { d: Data }) {
  const [all, setAll] = useState(false);
  const mine = (x: District) => x.open_cases > 0 || x.standing !== "UNKNOWN" || x.news !== null;
  const rows = [...d.districts].filter((x) => all || mine(x)).sort((a, b) => b.ready.length - a.ready.length || b.open_cases - a.open_cases || a.district.localeCompare(b.district));
  return (
    <>
      <Notice tone="warn"><strong>Check that the committee is active first.</strong> Human Rights Watch wrote in December 2026 that these committees do not protect workers well enough. <Out href={HRW}>Read the report news</Out></Notice>
      <details className="mb-4 rounded-md border border-line px-4 py-2.5"><summary className="cursor-pointer font-semibold">What the 2021 rules of Sindh say</summary>
        <ul className="mt-2 list-disc ps-5"><li>Every district has a Vigilance Committee.</li><li>One seat is for a human rights NGO.</li><li>The Deputy Commissioner’s office needs a complaint cell.</li><li>The committee meets in the first week of every month. The next one: <strong>{day(d.week.from)} to {day(d.week.to)}</strong>. Ask the office for the exact day.</li></ul>
        <p className="mt-2 text-soft">The published scan is unclear in places. A lawyer should confirm the rule before you use it. <Out href={RULES}>Open the rules</Out></p>
      </details>
      <div className="mb-1 flex gap-1" role="group" aria-label="Which districts">{[[false, "Districts with cases"], [true, `All ${d.districts.length} districts`]].map(([v, n]) => <button key={String(v)} type="button" aria-pressed={all === v} onClick={() => setAll(v as boolean)} className={clsx("rounded-md px-3 py-1.5", all === v ? "bg-indigo-900 font-semibold text-white" : "bg-mist hover:bg-indigo-100")}>{n}</button>)}</div>
      <ul>{rows.map((x) => <Committee key={x.district} x={x} d={d} />)}</ul>
    </>
  );
}

function Committee({ x, d }: { x: District; d: Data }) {
  const { can } = useMe();
  const cache = useQueryClient();
  const save = async (f: FormData) => {
    await api.put(`/government/committees/${encodeURIComponent(x.district)}`, { standing: f.get("standing"), complaint_cell: f.get("cell"), ngo_seat: f.get("seat"), contact: f.get("contact") || null, next_meeting: f.get("meeting") || null, note: f.get("note") });
    toast.success(`${x.district} saved.`);
    await cache.invalidateQueries({ queryKey: ["government"] });
  };
  return (
    <li className="border-t border-line py-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-[19px] font-semibold">{x.district}</h2>
        {x.standing === "ACTIVE" ? <Badge tone="good">Active</Badge> : x.standing === "NOT_ACTIVE" ? <Badge tone="bad">Not active</Badge> : <Badge tone="warn">Not checked yet</Badge>}
        {x.old && <Badge tone="warn">Check again</Badge>}
        {can("directory.contact") && <span className="ms-auto"><FormDialog trigger={<Button look={x.standing === "UNKNOWN" ? "solid" : "line"}>{x.standing === "UNKNOWN" ? "I checked this committee" : "Update"}</Button>} title={`Vigilance Committee, ${x.district}`} note="Call or visit the Deputy Commissioner’s office. Say no family’s name or place." submit="Save" onSubmit={save}>
          <Field label="Is it active?">{(i) => <Pick id={i} name="standing" value={x.standing} items={[["ACTIVE", "Yes, it meets"], ["NOT_ACTIVE", "No"], ["UNKNOWN", "Not known yet"]]} />}</Field>
          <Field label="Next meeting">{(i) => <input id={i} name="meeting" type="date" min={iso()} defaultValue={x.next_meeting && x.next_meeting >= iso() ? x.next_meeting : ""} className="field" />}</Field>
          <Field label="Is there a complaint cell?">{(i) => <Pick id={i} name="cell" value={x.complaint_cell} items={Object.entries(YES)} />}</Field>
          <Field label="Is the NGO seat filled?">{(i) => <Pick id={i} name="seat" value={x.ngo_seat} items={Object.entries(YES)} />}</Field>
          <Field label="Whom to call">{(i) => <input id={i} name="contact" type="text" maxLength={300} defaultValue={x.contact ?? ""} className="field" />}</Field>
          <Field label="How do you know?">{(i) => <textarea id={i} name="note" className="field" rows={2} required minLength={5} maxLength={1500} defaultValue={x.note ?? ""} />}</Field>
        </FormDialog></span>}
      </div>
      <dl className="mt-2 flex flex-wrap gap-x-8 gap-y-1">
        <div><dt className="inline text-soft">Next meeting: </dt><dd className="inline font-medium">{x.next_meeting ? day(x.next_meeting) : "ask the office"}</dd></div>
        <div><dt className="inline text-soft">Complaint cell: </dt><dd className="inline font-medium">{YES[x.complaint_cell]}</dd></div>
        <div><dt className="inline text-soft">NGO seat filled: </dt><dd className="inline font-medium">{YES[x.ngo_seat]}</dd></div>
        {x.contact && <div><dt className="inline text-soft">Call: </dt><dd className="inline font-medium"><bdi>{x.contact}</bdi></dd></div>}
      </dl>
      {x.note && <p className="mt-1"><Words>{x.note}</Words> <span className="text-soft">{x.checked_by}, {day(x.checked_on)}</span></p>}
      {x.news && <p className="mt-1 text-soft">In the news, {day(x.news.on)}: {x.news.text} <Out href={x.news.url}>Source</Out></p>}
      {x.ready.length > 0 ? (
        <div className="mt-3"><h3 className="font-semibold">Ready for the committee ({x.ready.length})</h3>
          <ul className="mt-1">{x.ready.map((c) => <li key={c.id} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 py-1.5"><Link to={`/ops/cases/${c.id}`} className="num font-medium text-indigo-700 underline">{c.reference}</Link><span>{c.work}</span>{c.danger && <Badge tone="bad">Danger reported</Badge>}{c.protected && <Badge tone="warn">Threatened: ask a supervisor first</Badge>}<span className="ms-auto"><SendForm d={d} caseId={c.id} office="VIGILANCE_COMMITTEE" trigger={<Button small><Send size={15} aria-hidden />I sent this case</Button>} /></span></li>)}</ul></div>
      ) : <p className="mt-2 text-soft">{x.open_cases ? `${x.open_cases} open ${x.open_cases === 1 ? "case" : "cases"} here, none waiting to be sent.` : "No open cases here."}</p>}
    </li>
  );
}

function SendForm({ d, caseId, office = "LABOUR", trigger }: { d: Data; caseId?: string; office?: string; trigger: ReactNode }) {
  const { can } = useMe();
  const cache = useQueryClient();
  const [to, setTo] = useState(office);
  if (!can("case.write")) return null;
  const send = async (f: FormData) => {
    await api.post("/government/letters", { case_id: caseId ?? f.get("case"), office: f.get("office"), office_name: f.get("name") ?? "", sent_on: f.get("on"), number: f.get("number") || null, remind_days: Number(f.get("days")), note: f.get("note") || null, worker_agreed: f.get("yes") === "on" });
    toast.success("Saved. A reminder is in the follow-ups.");
    await cache.invalidateQueries();
  };
  return (
    <FormDialog trigger={trigger} title="A case was sent to an office" note="Write down what you sent. The app sends nothing." submit="Save" onSubmit={send}>
      {!caseId && <Field label="Case" hint="Only cases that a person has already checked.">{(i) => <select id={i} name="case" className="field" required>{d.cases.filter((c) => c.checked).map((c) => <option key={c.id} value={c.id}>{c.reference}{c.district && `, ${c.district}`}</option>)}</select>}</Field>}
      <Field label="Office">{(i) => <select id={i} name="office" className="field" value={to} onChange={(e) => setTo(e.target.value)}>{Object.entries(d.offices).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>}</Field>
      {to === "OTHER" && <Field label="Name of the office">{(i) => <input id={i} name="name" type="text" className="field" required minLength={3} maxLength={200} />}</Field>}
      <Field label="Sent on">{(i) => <input id={i} name="on" type="date" className="field" required max={iso()} defaultValue={iso()} />}</Field>
      <Field label="Number the office gave" hint="Leave empty if they gave none.">{(i) => <input id={i} name="number" type="text" maxLength={120} className="field" />}</Field>
      <Field label="Remind me after (days)">{(i) => <input id={i} name="days" type="number" min={1} max={120} defaultValue={14} required className="field" />}</Field>
      <Field label="Note">{(i) => <textarea id={i} name="note" className="field" rows={2} maxLength={1500} />}</Field>
      <label className="mb-3 flex gap-2"><input type="checkbox" name="yes" required className="mt-1" />The worker understood and agreed to this</label>
    </FormDialog>
  );
}

const STATE: Record<Letter["status"], [string, "good" | "warn" | "bad" | undefined]> = { WAITING: ["Waiting for a reply", "warn"], REPLIED: ["Reply received", "good"], CLOSED: ["Closed without a reply", undefined], LEGAL: ["Sent by the legal team", undefined] };
function Letters({ d }: { d: Data }) {
  const { can } = useMe();
  const cache = useQueryClient();
  const act = (x: Letter, action: string, said: string) => async (f: FormData) => {
    await api.post(`/government/letters/${x.id}`, { action, note: f.get("note"), replied_on: f.get("on") || null, number: f.get("number") || null, remind_days: Number(f.get("days") ?? 14) });
    toast.success(said);
    await cache.invalidateQueries();
  };
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3"><p className="max-w-[70ch] text-soft">Every case that went to an office. If no answer comes, a reminder appears here and in the follow-ups.</p><SendForm d={d} trigger={<Button look="solid"><Plus size={16} aria-hidden />Write down a sent case</Button>} /></div>
      {!d.letters.length && <Empty>Nothing was sent yet. When you send a case to an office, write it down here.</Empty>}
      <ul>{d.letters.map((x) => (
        <li key={x.id} className={clsx("grid gap-x-5 gap-y-2 border-t border-line py-3.5 md:grid-cols-[1fr_auto]", x.late && "border-s-4 border-s-madder-700 ps-3")}>
          <div>
            <p className="flex flex-wrap items-center gap-2 text-[17px] font-semibold"><Landmark size={18} aria-hidden className="text-indigo-700" />{x.office_name}{x.late ? <Badge tone="bad"><BellRing size={13} aria-hidden className="me-1 inline" />No answer after {x.days} {x.days === 1 ? "day" : "days"}</Badge> : <Badge tone={STATE[x.status][1]}>{STATE[x.status][0]}</Badge>}</p>
            <p>Case <Link to={`/ops/cases/${x.case_id}`} className="num text-indigo-700 underline">{x.reference}</Link>, sent {day(x.sent_on)}{x.sent_by && ` by ${x.sent_by}`}. Office number: <strong className="num">{x.number ?? "none yet"}</strong></p>
            {x.status === "WAITING" && !x.late && x.remind_on && <p className="text-soft"><CalendarDays size={15} aria-hidden className="inline" /> Reminder on {day(x.remind_on)}</p>}
            {x.reply && <p className="mt-1 whitespace-pre-wrap border-s-4 border-neem-600 ps-2"><Words>{x.reply}</Words> <span className="text-soft">{day(x.replied_on)}</span></p>}
            {x.note && <p className="mt-1 whitespace-pre-wrap text-soft"><Words>{x.note}</Words></p>}
          </div>
          <div className="flex flex-wrap items-start gap-2">
            {x.from_lawyer ? (can("referral.read_all") ? <Link to={`/legal/referrals/${x.referral_id}`} className="font-medium text-indigo-700 underline">Open the legal case</Link> : null) : x.status === "WAITING" && can("case.write") && <>
              <FormDialog trigger={<Button small look="solid">Reply came</Button>} title="What did the office answer?" submit="Save" onSubmit={act(x, "REPLIED", "Reply saved.")}><Field label="The reply">{(i) => <textarea id={i} name="note" className="field" rows={3} required minLength={3} maxLength={2000} />}</Field><Field label="Day of the reply">{(i) => <input id={i} name="on" type="date" className="field" min={x.sent_on} max={iso()} defaultValue={iso()} required />}</Field><Field label="Number the office gave">{(i) => <input id={i} name="number" type="text" maxLength={120} defaultValue={x.number ?? ""} className="field" />}</Field></FormDialog>
              <FormDialog trigger={<Button small>I asked again</Button>} title="You asked the office again" submit="Save" onSubmit={act(x, "ASK_AGAIN", "New reminder set.")}><Field label="Who did you speak to, and what did they say?">{(i) => <textarea id={i} name="note" className="field" rows={2} required minLength={3} maxLength={2000} />}</Field><Field label="Remind me after (days)">{(i) => <input id={i} name="days" type="number" min={1} max={120} defaultValue={7} required className="field" />}</Field></FormDialog>
              <FormDialog trigger={<Button small look="quiet">Close</Button>} title="Close without a reply" submit="Close" onSubmit={act(x, "CLOSED", "Closed.")}><Field label="Why">{(i) => <textarea id={i} name="note" className="field" rows={2} required minLength={3} maxLength={2000} />}</Field></FormDialog></>}
          </div>
        </li>))}</ul>
    </>
  );
}

function Report() {
  const cards: [string, string, string][] = [["LABOUR", "Labour Department", "Asks which districts have an active committee, and for written replies."], ["SHRC", "Sindh Human Rights Commission", "Asks it to look into cases that got no reply from the district."]];
  const [busy, setBusy] = useState("");
  const get = async (code: string) => {
    setBusy(code);
    try {
      const r = await fetch(`/api/government/report.pdf?office=${code}`, { headers: { "X-Azad-Ledger": "1" }, credentials: "same-origin" });
      if (!r.ok) throw new Error();
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await r.blob()), download: `bonded-labour-report-${code.toLowerCase()}-${iso()}.pdf` });
      a.click();
      toast.success("The report is in your downloads.");
    } catch (e) { problem(e); } finally { setBusy(""); }
  };
  return (
    <>
      <p className="mb-4 max-w-[75ch]">One click makes a PDF with totals by district. <strong>It has no names, no addresses, no phone numbers and no case numbers.</strong> Read it before you send it. The app does not send it.</p>
      <ul>{cards.map(([code, name, what]) => <li key={code} className="flex flex-wrap items-center justify-between gap-3 border-t border-line py-4"><span><span className="block text-[18px] font-semibold">{name}</span><span className="text-soft">{what}</span></span><Button look="solid" className="py-2.5 text-[16px]" busy={busy === code} onClick={() => void get(code)}><Download size={17} aria-hidden />Make the PDF</Button></li>)}</ul>
      <p className="mt-3 text-soft">Azad Ledger Agent is built to work with government offices. There is no official partnership yet.</p>
    </>
  );
}

function Offices() {
  const q = useQuery({ queryKey: ["directory", "government"], queryFn: () => api.get<{ items: Entry[] }>("/directory?kind=GOVERNMENT_OFFICE,MONEY_SUPPORT,IDENTITY,HELPLINE,HUMAN_RIGHTS") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const items = q.data.items.filter((e) => !e.is_example && (e.kind !== "HUMAN_RIGHTS" || e.name.startsWith("Sindh Human Rights Commission")));
  return (
    <>
      <p className="mb-3 text-soft">Public contacts. Check a number before you give it to a family.</p>
      <ul>{items.map((e) => <li key={e.id} className="grid gap-x-5 gap-y-1 border-t border-line py-3 md:grid-cols-[1fr_auto]"><div><h3 className="text-[17px] font-semibold">{e.name} <span className="text-[14px] font-normal text-soft">{[e.office, e.district].filter(Boolean).join(", ")}</span></h3>{e.about && <p className="max-w-[75ch]">{e.about}</p>}{e.conditions && <p className="max-w-[75ch] text-soft">{e.conditions}</p>}{e.caution && <p className="text-haldi-800">{e.caution}</p>}<Source e={e} /></div><p className="flex flex-col items-start gap-1 md:items-end">{e.phones.map((p) => <a key={p} href={`tel:${p.replace(/[^\d+]/g, "")}`} className="num inline-flex items-center gap-1.5 text-[17px] font-medium text-indigo-700 underline"><Phone size={15} aria-hidden />{p}</a>)}</p></li>)}</ul>
    </>
  );
}
