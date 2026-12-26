import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Copy, ExternalLink, Mail, MapPin, Phone, Plus } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api, qs } from "../lib/api";
import { day, moment, words } from "../lib/format";
import { useMe } from "../Staff";
import { Badge, Button, Empty, Field, FormDialog, Loading, Notice, Problem } from "./kit";

export interface Entry {
  id: string; kind: string; kind_name: string; name: string; office: string | null; district: string | null; taluka: string | null; address: string | null; districts_served: string[]; needs: string[]; about: string; who_for: string | null; conditions: string | null; phones: string[]; email: string | null; website: string | null;
  hours: string | null; details: { pay?: string; last_day?: string; skills?: string[]; no_advance?: boolean }; source_url: string | null; source_name: string | null; checked_on: string | null; caution: string | null; is_example: boolean; km: number | null; map_url: string | null;
  status?: string; is_public?: boolean; latitude?: number | null; longitude?: number | null; contacts?: { id: string; at: string; channel: string; spoke_to: string | null; outcome: string; next_on: string | null; by: string }[];
}
interface Data { items: Entry[]; districts: string[]; kinds: Record<string, string>; needs: Record<string, string>; counts: { organisations: number; offices: number; spoken_to: number; partners: number; by_district: Record<string, number> } }

export const ORGS = ["NGO", "LEGAL_AID", "SHELTER", "HUMAN_RIGHTS"];
export const SERVICES = ["JOB", "TRAINING", "MONEY_SUPPORT", "LOAN", "IDENTITY", "HEALTH", "EDUCATION", "GOVERNMENT_OFFICE", "HELPLINE"];
const STATUS: Record<string, [string, "neutral" | "info" | "good" | "warn" | "bad"]> = { LISTED: ["From public information. Not contacted", "neutral"], CONTACTED: ["We have contacted them", "info"], AGREED: ["Has agreed to help", "good"], ACTIVE_PARTNER: ["Works with us", "good"], DO_NOT_USE: ["Do not use", "bad"] };
export const StatusBadge = ({ s }: { s?: string }) => (s ? <Badge tone={STATUS[s]?.[1]}>{STATUS[s]?.[0] ?? words(s)}</Badge> : null);

/** Opens a new message with the address (and letter) filled in. Works without a mail program on the computer: Gmail and Outlook open in the browser. */
export function WriteEmail({ to, subject = "", body = "" }: { to: string; subject?: string; body?: string }) {
  const q = (names: [string, string, string]) => names.map((n, i) => ({ n, v: [to, subject, body][i] })).filter((x) => x.v).map((x) => `${x.n}=${encodeURIComponent(x.v)}`).join("&");
  const mine = "inline-flex items-center gap-1.5 rounded border border-indigo-900/40 bg-white px-3 py-1.5 font-medium text-indigo-900 hover:bg-indigo-50";
  return (
    <>
      <a className={clsx(mine, "!bg-indigo-900 !text-white hover:!bg-indigo-700")} target="_blank" rel="noreferrer" href={`https://mail.google.com/mail/?view=cm&fs=1&${q(["to", "su", "body"])}`}><Mail size={15} aria-hidden />Open in Gmail</a>
      <a className={mine} target="_blank" rel="noreferrer" href={`https://outlook.live.com/mail/0/deeplink/compose?${q(["to", "subject", "body"])}`}><Mail size={15} aria-hidden />Open in Outlook</a>
      <a className={mine} href={`mailto:${to}${subject || body ? `?${[subject && `subject=${encodeURIComponent(subject)}`, body && `body=${encodeURIComponent(body)}`].filter(Boolean).join("&")}` : ""}`}><Mail size={15} aria-hidden />Mail app on this computer</a>
      <button type="button" className={mine} onClick={() => void navigator.clipboard.writeText(to).then(() => toast.success("Email address copied."))}><Copy size={15} aria-hidden />Copy address</button>
    </>
  );
}

/** Phone, email, map and website of one entry, as links that work on a phone. */
export function Reach({ e }: { e: Entry }) {
  const link = "inline-flex items-center gap-1.5 font-medium text-indigo-700 underline underline-offset-2";
  const [mail, setMail] = useState(false);
  return (
    <div className="mt-1.5 flex flex-wrap gap-x-5 gap-y-1">
      {e.phones.map((p) => <a key={p} href={`tel:${p.replace(/[^\d+]/g, "")}`} className={clsx(link, "num")}><Phone size={15} aria-hidden /><bdi dir="ltr">{p}</bdi></a>)}
      {e.email && <button type="button" aria-expanded={mail} onClick={() => setMail(!mail)} className={link}><Mail size={15} aria-hidden />{e.email}</button>}
      {e.map_url && <a href={e.map_url} target="_blank" rel="noreferrer" className={link}><MapPin size={15} aria-hidden />Map</a>}
      {e.website && <a href={e.website} target="_blank" rel="noreferrer" className={link}><ExternalLink size={15} aria-hidden />Website</a>}
      {mail && e.email && <div className="my-1 flex w-full flex-wrap gap-2 rounded bg-indigo-50 p-2"><WriteEmail to={e.email} /></div>}
    </div>
  );
}

export const Source = ({ e }: { e: Entry }) => (
  <p className="mt-1.5 text-[13px] text-soft">{e.is_example ? "Entered by the team." : <>Read on {day(e.checked_on)} at: {e.source_url ? <a href={e.source_url} target="_blank" rel="noreferrer" className="underline">{e.source_name}</a> : e.source_name}.</>}</p>
);

const list = (v: FormDataEntryValue | null) => String(v ?? "").split(/[,\n]/).map((x) => x.trim()).filter(Boolean);
const s = (f: FormData, k: string) => (f.get(k) as string)?.trim() || null;

function EntryForm({ d, e, kinds, trigger, title }: { d: Data; e?: Entry; kinds: string[]; trigger: ReactNode; title: string }) {
  const cache = useQueryClient();
  const [kind, setKind] = useState(e?.kind ?? kinds[0]);
  const job = kind === "JOB";
  const save = async (f: FormData) => {
    const at = String(f.get("place") ?? "").match(/(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)/);
    const body = { kind, name: f.get("name"), office: s(f, "office"), district: s(f, "district"), taluka: s(f, "taluka"), address: s(f, "address"), latitude: at ? Number(at[1]) : null, longitude: at ? Number(at[2]) : null, districts_served: f.get("all") ? ["ALL"] : f.getAll("served"), needs: f.getAll("needs"), about: s(f, "about") ?? "",
      who_for: s(f, "who_for"), conditions: s(f, "conditions"), phones: list(f.get("phones")), email: s(f, "email"), website: s(f, "website"), hours: s(f, "hours"), pay: s(f, "pay"), last_day: s(f, "last_day"), skills: f.getAll("skills"), source_name: s(f, "source_name") ?? "", source_url: s(f, "source_url"), caution: s(f, "caution"), is_public: f.get("is_public") === "on", no_advance: f.get("no_advance") === "on" };
    if (e) await api.put(`/directory/${e.id}`, body);
    else await api.post("/directory", body);
    toast.success(e ? "Changes saved." : "Added. It now shows up for cases in these districts.");
    await cache.invalidateQueries({ queryKey: ["directory"] });
  };
  const served = new Set(e?.districts_served ?? []);
  return (
    <FormDialog wide trigger={trigger} title={title} submit="Save" onSubmit={save}>
      <div className="grid gap-x-4 sm:grid-cols-2">
        <Field label="Type">{(i) => <select id={i} className="field" value={kind} onChange={(x) => setKind(x.target.value)}>{kinds.map((k) => <option key={k} value={k}>{d.kinds[k]}</option>)}</select>}</Field>
        <Field label={job ? "Job and employer" : "Name"}>{(i) => <input id={i} name="name" type="text" className="field" required minLength={3} defaultValue={e?.name} />}</Field>
        <Field label="District">{(i) => <select id={i} name="district" className="field" defaultValue={e?.district ?? ""}><option value="">No fixed place (phone service)</option>{d.districts.map((x) => <option key={x}>{x}</option>)}</select>}</Field>
        <Field label="Taluka or town">{(i) => <input id={i} name="taluka" type="text" className="field" defaultValue={e?.taluka ?? ""} />}</Field>
      </div>
      <Field label="Full address">{(i) => <textarea id={i} name="address" className="field" rows={2} defaultValue={e?.address ?? ""} />}</Field>
      <Field label="Exact place on the map (if you have it)" hint="In Google Maps, press and hold on the place and copy the two numbers, for example 25.3960, 68.3578.">{(i) => <input id={i} name="place" className="field num" inputMode="decimal" pattern="\s*-?\d{1,3}\.\d+\s*,\s*-?\d{1,3}\.\d+\s*" title="Please write two numbers with a comma, for example 25.3960, 68.3578." defaultValue={e?.latitude ? `${e.latitude}, ${e.longitude}` : ""} />}</Field>
      <div className="grid gap-x-4 sm:grid-cols-2">
        <Field label="Phone numbers" hint="Put a comma between them.">{(i) => <input id={i} name="phones" type="text" data-voice="digits" className="field num" pattern="[\d\s,+\(\)\-]{3,}" title="Please write only phone numbers, with a comma between them." defaultValue={e?.phones.join(", ")} />}</Field>
        <Field label="Email">{(i) => <input id={i} name="email" type="email" className="field" defaultValue={e?.email ?? ""} />}</Field>
        <Field label="Website">{(i) => <input id={i} name="website" className="field" type="text" defaultValue={e?.website ?? ""} />}</Field>
        <Field label="Office or branch name">{(i) => <input id={i} name="office" type="text" className="field" defaultValue={e?.office ?? ""} />}</Field>
        <Field label="Opening hours">{(i) => <input id={i} name="hours" type="text" className="field" defaultValue={e?.hours ?? ""} />}</Field>
        <Field label="Who it is for">{(i) => <input id={i} name="who_for" type="text" className="field" placeholder="For example: women and children" defaultValue={e?.who_for ?? ""} />}</Field>
      </div>
      <fieldset className="mb-3"><legend className="mb-1 font-medium">Helps with</legend><div className="flex flex-wrap gap-x-5 gap-y-1">{Object.entries(d.needs).map(([k, n]) => <label key={k} className="flex items-center gap-1.5"><input type="checkbox" name="needs" value={k} defaultChecked={e?.needs.includes(k)} />{n}</label>)}</div></fieldset>
      <fieldset className="mb-3"><legend className="mb-1 font-medium">Districts it serves</legend><label className="mb-1 flex items-center gap-1.5 font-medium"><input type="checkbox" name="all" defaultChecked={served.has("ALL")} />All of Sindh</label><details><summary className="cursor-pointer text-indigo-700">Choose districts (empty means its own district)</summary><div className="mt-1 grid grid-cols-2 gap-1 sm:grid-cols-3">{d.districts.map((x) => <label key={x} className="flex items-center gap-1.5"><input type="checkbox" name="served" value={x} defaultChecked={served.has(x)} />{x}</label>)}</div></details></fieldset>
      {job && <div className="mb-3 rounded border border-haldi-600 bg-haldi-100/40 p-3">
        <div className="grid gap-x-4 sm:grid-cols-2"><Field label="Pay">{(i) => <input id={i} name="pay" type="text" className="field" defaultValue={e?.details.pay} />}</Field><Field label="Last day to apply">{(i) => <input id={i} name="last_day" type="date" className="field" defaultValue={e?.details.last_day} />}</Field></div>
        <div className="mb-2 flex flex-wrap gap-x-4"><span className="font-medium">Suits people from:</span>{["BRICK_KILN", "FARM", "FACTORY", "HOUSE", "FISHING"].map((k) => <label key={k} className="flex items-center gap-1.5"><input type="checkbox" name="skills" value={k} defaultChecked={e?.details.skills?.includes(k)} />{words(k)}</label>)}</div>
        <label className="flex gap-2 font-medium"><input type="checkbox" name="no_advance" required defaultChecked={e?.details.no_advance} />I checked: no advance is given and nobody keeps the worker's papers</label>
      </div>}
      <Field label="What they do">{(i) => <textarea id={i} name="about" className="field" rows={3} defaultValue={e?.about} />}</Field>
      <Field label="Conditions">{(i) => <textarea id={i} name="conditions" className="field" rows={2} defaultValue={e?.conditions ?? ""} />}</Field>
      <div className="grid gap-x-4 sm:grid-cols-2"><Field label="Where you got these details" hint="A web page, or the person who told you.">{(i) => <input id={i} name="source_name" type="text" className="field" required minLength={3} defaultValue={e?.source_name ?? ""} />}</Field><Field label="Link to that page">{(i) => <input id={i} name="source_url" type="text" className="field" defaultValue={e?.source_url ?? ""} />}</Field></div>
      <Field label="Something to be careful about">{(i) => <input id={i} name="caution" type="text" className="field" defaultValue={e?.caution ?? ""} />}</Field>
      <label className="flex gap-2"><input type="checkbox" name="is_public" defaultChecked={e?.is_public ?? true} />Show it to workers on the “Help near me” page</label>
    </FormDialog>
  );
}

/** A letter to read, change and send from your own email. The app sends nothing. */
function Letter({ e }: { e: Entry }) {
  const [words, setWords] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["letter", e.id], queryFn: () => api.get<{ to: string | null; subject: string; body: string; mailto: string | null }>(`/directory/${e.id}/letter`), staleTime: Infinity });
  if (!q.data) return <Loading />;
  const l = q.data;
  const body = words ?? l.body;
  return (
    <>
      <p className="mb-2"><strong>To:</strong> {l.to ?? "no email known. Read it out on the phone or print it"}</p>
      <textarea rows={14} className="field font-doc" aria-label="Letter" value={body} onChange={(x) => setWords(x.target.value)} />
      <div className="mt-2 flex flex-wrap gap-2">{l.to && <WriteEmail to={l.to} subject={l.subject} body={body} />}<Button onClick={() => void navigator.clipboard.writeText(body).then(() => toast.success("Letter copied."))}><Copy size={15} aria-hidden />Copy letter</Button></div>
      <p className="mt-2 text-soft">After you send it, press Save to note it in the record.</p>
    </>
  );
}

export function EntryCard({ e, d, kinds, manage, children }: { e: Entry; d?: Data; kinds?: string[]; manage?: boolean; children?: ReactNode }) {
  const { can } = useMe();
  const cache = useQueryClient();
  const again = () => cache.invalidateQueries({ queryKey: ["directory"] });
  const log = async (f: FormData) => {
    await api.post(`/directory/${e.id}/contacts`, { channel: f.get("channel"), spoke_to: s(f, "who"), outcome: f.get("outcome"), next_on: s(f, "next") });
    toast.success("Contact recorded.");
    await again();
  };
  return (
    <li className="border-t border-line py-4">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="min-w-0">
          <h3 className="text-[17px] font-semibold leading-snug">{e.name}</h3>
          <p className="text-soft">{[e.kind_name, e.office, e.taluka, e.district].filter(Boolean).join(", ")}{e.km ? `, about ${e.km} km away` : ""}</p>
        </div>
        <div className="flex flex-wrap gap-1.5">{!e.is_example && <StatusBadge s={e.status} />}{e.is_example && <Badge tone="warn">Not confirmed yet</Badge>}</div>
      </div>
      {e.address && <p>{e.address}</p>}
      <Reach e={e} />
      {e.about && <p className="mt-1.5 max-w-[80ch]">{e.about}{e.hours && ` ${e.hours}.`}</p>}
      {e.details.pay && <p>Pay: {e.details.pay}.{e.details.no_advance && " No advance attached."}{e.details.last_day && ` Apply by ${day(e.details.last_day)}.`}</p>}
      {e.who_for && <p><strong>For:</strong> {e.who_for}</p>}
      {e.conditions && <p className="max-w-[80ch]"><strong>Good to know:</strong> {e.conditions}</p>}
      {e.caution && <p className="mt-1.5 border-s-4 border-haldi-600 ps-2 text-haldi-800">{e.caution}</p>}
      <Source e={e} />
      {children}
      {d && can("directory.contact") && (
        <div className="mt-2 flex flex-wrap gap-2">
          <FormDialog trigger={<Button small>Record a call or visit</Button>} title={`Contact with ${e.name}`} submit="Save" onSubmit={log}>
            <div className="grid gap-x-4 sm:grid-cols-2"><Field label="How">{(i) => <select id={i} name="channel" className="field"><option value="PHONE">Phone call</option><option value="VISIT">Visit</option><option value="EMAIL">Email</option><option value="LETTER">Letter</option></select>}</Field><Field label="Who you spoke to">{(i) => <input id={i} name="who" type="text" className="field" />}</Field></div>
            <Field label="What they said">{(i) => <textarea id={i} name="outcome" className="field" rows={3} required minLength={3} />}</Field>
            <Field label="Contact them again on">{(i) => <input id={i} name="next" type="date" className="field" />}</Field>
          </FormDialog>
          {ORGS.includes(e.kind) && <FormDialog wide trigger={<Button small>Prepare a letter</Button>} title={`Letter to ${e.name}`} note="Read it, change it, and send it from your own email. The app sends nothing by itself." submit="Save: I sent it" onSubmit={async () => { await api.post(`/directory/${e.id}/contacts`, { channel: "EMAIL", outcome: "Sent the first letter and asked if they can help.", next_on: new Date(Date.now() + 7 * 864e5).toISOString().slice(0, 10) }); toast.success("Recorded. A reminder is set for one week."); await again(); }}><Letter e={e} /></FormDialog>}
          {manage && kinds && <>
            <EntryForm d={d} e={e} kinds={kinds} title="Change details" trigger={<Button small>Change</Button>} />
            <FormDialog trigger={<Button small>Set status</Button>} title="Where do we stand with them?" note="Mark an organisation as working with us only after it has said yes to a person." submit="Save" onSubmit={async (f) => { await api.post(`/directory/${e.id}/status`, { status: f.get("st"), note: f.get("n") }); toast.success("Status saved."); await again(); }}><Field label="Status">{(i) => <select id={i} name="st" className="field" defaultValue={e.status}>{Object.entries(STATUS).map(([k, [n]]) => <option key={k} value={k}>{n}</option>)}</select>}</Field><Field label="Why">{(i) => <textarea id={i} name="n" className="field" rows={2} required minLength={5} />}</Field></FormDialog>
            <FormDialog trigger={<Button small look="quiet">Remove</Button>} title={`Remove ${e.name}?`} note="It disappears from the lists. The history stays." submit="Remove" look="danger" onSubmit={async () => { await api.del(`/directory/${e.id}`); toast.success("Removed."); await again(); }} />
          </>}
        </div>
      )}
      {e.contacts && e.contacts.length > 0 && <details className="mt-2"><summary className="cursor-pointer text-indigo-700">Contact so far ({e.contacts.length})</summary><ul>{e.contacts.map((c) => <li key={c.id} className="border-t border-line py-1.5"><strong>{words(c.channel)}</strong>, {moment(c.at)}, {c.by}{c.spoke_to && `, spoke to ${c.spoke_to}`}: {c.outcome}{c.next_on && ` Again on ${day(c.next_on)}.`}</li>)}</ul></details>}
    </li>
  );
}

export default function Directory({ mode, manage }: { mode: "orgs" | "services" | "all"; manage?: boolean }) {
  const [p, setP] = useSearchParams();
  const kinds = mode === "orgs" ? ORGS : mode === "services" ? SERVICES : [...ORGS, ...SERVICES];
  const district = p.get("district") ?? "", kind = p.get("kind") ?? "", need = p.get("need") ?? "", q = p.get("q") ?? "";
  const set = (k: string, v: string) => { const n = new URLSearchParams(p); if (v) n.set(k, v); else n.delete(k); setP(n, { replace: true }); };
  const r = useQuery({ queryKey: ["directory", mode, district, kind, need, q], queryFn: () => api.get<Data>(`/directory${qs({ district, kind: kind || kinds.join(","), need, q })}`), placeholderData: (x) => x });
  if (!r.data) return r.error ? <Problem error={r.error} /> : <Loading />;
  const d = r.data;
  const near = district ? d.items.filter((e) => e.district === district) : d.items;
  const far = district ? d.items.filter((e) => e.district !== district) : [];
  const card = (e: Entry) => <EntryCard key={e.id} e={e} d={d} kinds={kinds} manage={manage} />;
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h1 className="text-[26px] font-semibold">{mode === "services" ? "Jobs and services" : mode === "orgs" ? "NGOs and shelters" : "NGOs, shelters, jobs and services"}</h1><p className="mb-4 max-w-[80ch] text-soft">Real contact details from public pages, each with its source. {d.counts.spoken_to ? `The team has spoken to ${d.counts.spoken_to} so far.` : "Nobody has been contacted yet, so call before you send a family anywhere."}</p></div>
        {manage && <EntryForm d={d} kinds={kinds} title={mode === "services" ? "Add a job or service" : "Add an NGO or shelter"} trigger={<Button look="solid" className="py-2"><Plus size={18} aria-hidden />{mode === "services" ? "Add a job or service" : "Add an NGO or shelter"}</Button>} />}
      </div>
      <div className="grid gap-8 xl:grid-cols-[230px_1fr]">
        <nav aria-label="Districts">
          <h2 className="mb-1 font-semibold">By district</h2>
          <select className="field xl:hidden" aria-label="District" value={district} onChange={(e) => set("district", e.target.value)}><option value="">All of Sindh</option>{d.districts.map((x) => <option key={x} value={x}>{x} ({d.counts.by_district[x]})</option>)}</select>
          <ul className="hidden border-y-4 border-double border-indigo-900 xl:block">{["", ...d.districts].map((x) => <li key={x} className="border-b border-line last:border-0"><button type="button" aria-pressed={district === x} onClick={() => set("district", x)} className={clsx("flex w-full justify-between px-2 py-1 text-start", district === x ? "bg-indigo-900 font-semibold text-white" : "hover:bg-indigo-50")}><span>{x || "All of Sindh"}</span><span className={clsx("num", x && !d.counts.by_district[x] && "text-madder-700")}>{x ? d.counts.by_district[x] : d.counts.offices}</span></button></li>)}</ul>
        </nav>
        <div className="min-w-0">
          <div className="mb-3 flex flex-wrap gap-2">
            <input className="field max-w-60" type="search" placeholder="Search by name or place" aria-label="Search" defaultValue={q} onChange={(e) => set("q", e.target.value)} />
            <select className="field w-auto" aria-label="Type" value={kind} onChange={(e) => set("kind", e.target.value)}><option value="">All types</option>{kinds.map((k) => <option key={k} value={k}>{d.kinds[k]}</option>)}</select>
            <select className="field w-auto" aria-label="Helps with" value={need} onChange={(e) => set("need", e.target.value)}><option value="">Any kind of help</option>{Object.entries(d.needs).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
          </div>
          {district && !near.length && <Notice tone="warn">No office in {district} is listed here yet.{manage && " If you know one, add it."} The closest ones that also work there are below.</Notice>}
          {!d.items.length ? <Empty>Nothing matches. Clear a filter{manage && ", or add an entry"}.</Empty> : <>
            {near.length > 0 && <section><h2 className="mb-1 text-[17px] font-semibold">{district ? `In ${district}` : "All"} <span className="num font-normal text-soft">{near.length}</span></h2><ul>{near.map(card)}</ul></section>}
            {far.length > 0 && <section className="mt-6"><h2 className="mb-1 text-[17px] font-semibold">Also work in {district}, closest first <span className="num font-normal text-soft">{far.length}</span></h2><ul>{far.map(card)}</ul></section>}
          </>}
        </div>
      </div>
    </>
  );
}
