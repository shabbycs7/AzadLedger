import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { BedDouble, ExternalLink, Eye, MapPin, Phone, ShieldAlert, ShieldCheck, Siren } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { ago, LANG_NAME, moment } from "../lib/format";
import { useMe } from "../Staff";
import { Badge, Button, Empty, Field, FormDialog, Loading, Notice, problem, Problem } from "../ui/kit";

interface Alert {
  id: string; reference: string; origin: string; status: string; danger_now: boolean; at: string; respond_by: string; late: boolean; language: string; district: string | null; threats: string[]; words: string | null; who: string | null; has_phone: boolean; has_place: boolean; has_location: boolean; has_voice: boolean; accepted_by_me: boolean;
  safe_contact: string; how: string; safe_time: string | null; is_example: boolean; case: { id: string; reference: string; assigned_to: string | null } | null; seen_by: string | null; closed_at: string | null;
  steps: { id: string; at: string; label: string; note: string | null; by: string | null }[]; shelters: { id: string; name: string; who_for: string | null; district: string | null; phones: string[]; km: number | null }[];
}
interface Desk { items: Alert[]; steps: { code: string; label: string }[]; endings: { code: string; label: string }[] }

export interface Contact { phone: string | null; place: string | null; location: { url: string; metres: number | null; at: string } | null }

/** Opens in Google Maps. The server gives this link only to the person who accepted the alert. */
export const MapLink = ({ at }: { at: NonNullable<Contact["location"]> }) => <a href={at.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-md bg-indigo-900 px-3 py-2 font-semibold text-white hover:bg-indigo-700"><MapPin size={17} aria-hidden />Open the current location<ExternalLink size={14} aria-hidden /></a>;

export const useSafetyCount = () => useQuery({ queryKey: ["safety-count"], queryFn: () => api.get<{ open: number; new: number; late: number }>("/safety/count"), refetchInterval: 45_000 });

export default function Safety() {
  const [closed, setClosed] = useState(false);
  const q = useQuery({ queryKey: ["safety", closed], queryFn: () => api.get<Desk>(`/safety/alerts?closed=${closed}`), refetchInterval: 45_000 });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  return (
    <>
      <h1 className="text-[28px] font-semibold leading-tight">Family safety</h1>
      <p className="mb-4 text-[16px] text-soft">Families who say they are being threatened, and families who did not press “I am safe” in time.</p>
      <Notice tone="warn"><strong>If somebody is in danger now, call the police on <a href="tel:15" className="num underline">15</a>.</strong> The software calls nobody. Never contact the employer or his people, and never tell them who complained.</Notice>
      <div className="mb-4 flex gap-1" role="group" aria-label="Which alerts">{[false, true].map((v) => <button key={String(v)} type="button" aria-pressed={closed === v} onClick={() => setClosed(v)} className={clsx("rounded-md px-4 py-2 text-[16px] font-medium", closed === v ? "bg-indigo-900 text-white" : "bg-mist hover:bg-indigo-100")}>{v ? "Closed" : "Open"}</button>)}</div>
      {q.data.items.length ? q.data.items.map((a) => <Card key={a.id} a={a} desk={q.data} />) : <Empty>{closed ? "No closed alerts." : "No family has asked for help. New alerts appear here by themselves."}</Empty>}
    </>
  );
}

function Card({ a, desk }: { a: Alert; desk: Desk }) {
  const { can } = useMe();
  const cache = useQueryClient();
  const [open, setOpen] = useState<Contact | null>(null);
  useEffect(() => { if (!open) return; const t = setTimeout(() => setOpen(null), 60_000); return () => clearTimeout(t); }, [open]);
  const done = () => Promise.all([cache.invalidateQueries({ queryKey: ["safety"] }), cache.invalidateQueries({ queryKey: ["safety-count"] })]);
  const step = async (code: string, note?: string) => { await api.post(`/safety/alerts/${a.id}/steps`, { code, note }); await done(); };
  const waiting = a.status === "NEW";
  const live = a.status !== "CLOSED";
  return (
    <article className={clsx("mb-5 rounded-xl border-2 p-4", !live ? "border-line" : a.danger_now || a.late ? "border-madder-700" : "border-indigo-900")}>
      <div className="flex flex-wrap items-center gap-2">
        {a.danger_now ? <Siren aria-hidden className="text-madder-700" /> : <ShieldAlert aria-hidden className="text-indigo-700" />}
        <h2 className="num text-[20px] font-semibold">{a.reference}</h2>
        {a.danger_now && <Badge tone="bad">In danger now</Badge>}
        {a.origin === "MISSED_CHECK_IN" && <Badge tone="warn">Did not check in</Badge>}
        {a.late && <Badge tone="bad">Nobody has answered yet</Badge>}
        <span className="ms-auto text-soft">{ago(a.at)}{a.district && `, ${a.district}`}, {LANG_NAME[a.language]}</span>
      </div>
      {a.threats.length > 0 && <ul className="mt-2 flex flex-wrap gap-1.5">{a.threats.map((t) => <li key={t} className="rounded bg-madder-100 px-2 py-0.5 text-[15px] text-madder-800">{t}</li>)}</ul>}
      {a.words && <p dir="auto" className="mt-3 whitespace-pre-wrap text-[17px]">{a.words}</p>}
      {a.origin === "MISSED_CHECK_IN" && !a.words && <p className="mt-3 text-[17px]">The family set a timer and did not press “I am safe” before it ended. It can be a flat battery, or it can be serious. Find out in the safe way.</p>}
      <p className="mt-3 rounded-md bg-haldi-100/60 px-3 py-2 text-[16px]"><strong>{a.how}</strong>{a.safe_time && <> Safe time: <bdi>{a.safe_time}</bdi>.</>}</p>
      {a.case && <p className="mt-2">Case <Link to={`/ops/cases/${a.case.id}`} className="num font-medium text-indigo-700 underline">{a.case.reference}</Link>, {a.case.assigned_to ? `assigned to ${a.case.assigned_to}` : "assigned to nobody"}. <ShieldCheck size={16} aria-hidden className="inline text-neem-600" /> Name and place are protected.</p>}
      {open && <p className="mt-2 rounded-md border-2 border-haldi-600 px-3 py-2 text-[17px]" role="status">Phone: <strong className="num">{open.phone ?? "not given"}</strong>. Place: <strong dir="auto">{open.place ?? "not given"}</strong>. <span className="text-soft">Hides after one minute.</span></p>}
      {open?.location && <p className="mt-2 flex flex-wrap items-center gap-3"><MapLink at={open.location} /><span className="text-soft">Sent {ago(open.location.at)}{open.location.metres !== null && `, right to about ${open.location.metres} metres`}</span></p>}
      {a.has_location && waiting && <p className="mt-2 flex items-center gap-1.5 font-medium text-indigo-900"><MapPin size={17} aria-hidden className="text-madder-700" />The family shared its current location. It opens for the person who takes responsibility.</p>}
      {a.has_location && live && !waiting && !a.accepted_by_me && can("case.write") && <p className="mt-2 flex flex-wrap items-center gap-2"><MapPin size={17} aria-hidden className="text-madder-700" />{a.seen_by} accepted this alert, so only {a.seen_by} can open the location. <Button small onClick={() => void step("SEEN").then(() => toast.success("You are responsible for this alert now.")).catch(problem)}>Take over</Button></p>}
      {a.has_voice && live && !waiting && can("worker.identity.view") && <div className="mt-2"><span className="font-medium">Recording: </span><audio controls preload="none" src={`/api/safety/alerts/${a.id}/voice`} className="inline-block h-9 max-w-full align-middle" /></div>}
      {a.shelters.length > 0 && live && <div className="mt-3"><h3 className="flex items-center gap-1.5 font-semibold"><BedDouble size={18} aria-hidden />Nearest places to stay</h3><ul className="mt-1">{a.shelters.map((s) => <li key={s.id} className="flex flex-wrap justify-between gap-x-4 border-t border-line py-1"><span>{s.name}{s.who_for && <span className="text-soft">, {s.who_for.charAt(0).toLowerCase() + s.who_for.slice(1)}</span>}{s.km !== null && s.km > 0 && <span className="text-soft"> ({s.km} km)</span>}</span><span className="num flex items-center gap-1"><Phone size={14} aria-hidden />{s.phones[0]}</span></li>)}</ul><p className="text-[14px] text-soft">Call first. Do not send a family before the shelter has said yes.</p></div>}
      {!a.district && live && <p className="mt-3 text-soft">The district was not given. Ask for it in the safe way to find a place to stay nearby.</p>}
      {a.steps.length > 0 && <ol className="mt-3 border-s-2 border-indigo-200 ps-3">{a.steps.map((s) => <li key={s.id} className="py-0.5"><strong>{s.label}</strong>{s.note && <>: <span dir="auto">{s.note}</span></>} <span className="text-soft">{s.by && `${s.by}, `}{moment(s.at)}</span></li>)}</ol>}
      {live && can("case.write") && (
        <div className="mt-4 flex flex-wrap gap-2">
          {waiting ? <Button look="danger" className="py-2.5 text-[17px]" onClick={() => void step("SEEN").then(() => toast.success("You are responsible for this alert now.")).catch(problem)}>I take responsibility</Button> : (
            <>
              {can("worker.identity.view") && (a.has_phone || a.has_place || a.accepted_by_me && a.has_location) && <Button onClick={() => void api.post(`/safety/alerts/${a.id}/contact`).then(setOpen).catch(problem)}><Eye size={16} aria-hidden />{a.accepted_by_me && a.has_location ? "Show phone and location" : "Show phone and place"}</Button>}
              <FormDialog trigger={<Button look="solid">Write down what was done</Button>} title="What was done?" submit="Save" onSubmit={async (f) => { await step(String(f.get("code")), String(f.get("note") ?? "")); toast.success("Saved."); }}>
                <Field label="Step">{(i) => <select id={i} name="code" className="field" required>{desk.steps.map((s) => <option key={s.code} value={s.code}>{s.label}</option>)}</select>}</Field>
                <Field label="Note">{(i) => <textarea id={i} name="note" className="field" rows={3} maxLength={1500} />}</Field>
              </FormDialog>
              <FormDialog trigger={<Button>Close the alert</Button>} title="Close this alert" note="Only when you know how it ended. The case stays protected." submit="Close the alert" onSubmit={async (f) => { await api.post(`/safety/alerts/${a.id}/close`, { ending: f.get("ending"), note: f.get("note") }); toast.success("Alert closed."); await done(); }}>
                <Field label="How did it end?">{(i) => <select id={i} name="ending" className="field" required>{desk.endings.map((s) => <option key={s.code} value={s.code}>{s.label}</option>)}</select>}</Field>
                <Field label="How do you know?">{(i) => <textarea id={i} name="note" className="field" rows={3} required minLength={10} maxLength={1500} />}</Field>
              </FormDialog>
            </>
          )}
          {waiting && !a.is_example && <span className="self-center text-soft">Answer before {moment(a.respond_by)}</span>}
        </div>
      )}
      {live && !can("case.write") && <p className="mt-3 text-soft">{a.seen_by ? `${a.seen_by} is responsible.` : "Waiting for a caseworker or supervisor."}</p>}
    </article>
  );
}
