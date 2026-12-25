import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Check, FileText, Plus, Trash2, Upload } from "lucide-react";
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, tab } from "../lib/api";
import { day } from "../lib/format";
import { Button, Field, Loading, Notice, problem, Problem } from "../ui/kit";
import { useVoiceSetup, VoiceCtx, VoiceLanguage } from "../ui/Voice";

export interface AppFile { id: string; kind: string; name: string; mime: string; size: number; at: string }
export interface AppDetails {
  full_name: string | null; father_name: string | null; cnic: string | null; about: string | null; email: string | null; mobile: string | null; whatsapp: string | null; office_address: string | null; district: string | null; links: string | null; bar_council: string | null; licence_no: string | null; enrolled_on: string | null; licence_valid_until: string | null;
  courts: string[]; bar_association: string | null; years_in_practice: number | null; practice_areas: string[]; languages: string[]; districts_served: string[]; bonded_labour_work: string | null; capacity: number; free_of_charge: string | null; can_travel: string | null;
  education: { degree: string; place: string; year: string }[]; experience: { role: string; place: string; start: string; end: string; what: string }[]; referees: { name: string; role: string; phone: string }[]; complaint_before: string | null; complaint_details: string | null; works_for_owners: string | null; owners_details: string | null;
}
export interface FormInfo { districts: string[]; courts: Record<string, string>; areas: Record<string, string>; councils: string[]; reads_licence: boolean; demonstration: boolean }
interface App { id: string; reference: string; status: string; details: Partial<AppDetails>; missing: string[]; note: string | null; has_password: boolean; submitted_at: string | null; files: AppFile[]; token?: string }

const EMPTY: AppDetails = { full_name: "", father_name: "", cnic: "", about: "", email: "", mobile: "", whatsapp: "", office_address: "", district: "", links: "", bar_council: "Sindh Bar Council", licence_no: "", enrolled_on: "", licence_valid_until: null, courts: [], bar_association: "", years_in_practice: null, practice_areas: [], languages: [], districts_served: [], bonded_labour_work: "", capacity: 3, free_of_charge: null, can_travel: null, education: [{ degree: "", place: "", year: "" }], experience: [{ role: "", place: "", start: "", end: "", what: "" }], referees: [{ name: "", role: "", phone: "" }], complaint_before: null, complaint_details: "", works_for_owners: null, owners_details: "" };
const LANGS: [string, string][] = [["sd", "Sindhi"], ["ur", "Urdu"], ["en", "English"], ["ps", "Pashto"], ["pa", "Punjabi"], ["skr", "Saraiki"], ["bal", "Balochi"], ["thr", "Dhatki or Marwari"]];
const PAPERS: [string, string, string][] = [["LICENCE", "Bar licence", "Needed. A clear photo or PDF of your licence or bar council card."], ["CNIC", "CNIC", "Front side."], ["PHOTO", "Your photo", "A recent photo of your face."], ["CV", "CV", "PDF or photo."], ["DEGREE", "Law degree", ""], ["EXPERIENCE", "Experience letters", "From a chamber, NGO or employer."], ["OTHER", "Anything else", "Training, awards, membership cards."]];
const NEEDED = new Set(["full_name", "father_name", "cnic", "email", "mobile", "office_address", "licence_no", "enrolled_on"]);
const SHAPE: Record<string, { pattern: string; title: string }> = {
  cnic: { pattern: "\\D*(\\d\\D*){13}", title: "Please write all 13 numbers of the CNIC." },
  mobile: { pattern: "\\s*\\+?\\d[\\d\\s\\-]{9,}", title: "Please write a full phone number, for example 0300 1234567." },
  whatsapp: { pattern: "\\s*\\+?\\d[\\d\\s\\-]{9,}", title: "Please write a full phone number, for example 0300 1234567." },
};
const STEPS = ["You", "Licence", "Practice", "Experience", "Papers", "Check and send"];

export default function Apply() {
  const [token, setToken] = useState<string | null>(() => tab.get("lawyer"));
  const [app, setApp] = useState<App | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const info = useQuery({ queryKey: ["lawyer-form"], queryFn: () => api.get<FormInfo>("/lawyers/form"), staleTime: Infinity });
  const voice = useVoiceSetup(token);
  useEffect(() => { if (token && !app) api.get<App>("/lawyers/application", token).then(setApp).catch(() => { tab.set("lawyer", ""); setToken(null); }); }, [token, app]);
  const open = (x: App) => { tab.set("lawyer", x.token!); setToken(x.token!); setApp(x); };
  if (!info.data) return info.error ? <Problem error={info.error} /> : <Loading />;
  return (
    <VoiceCtx.Provider value={{ ...voice, token, text: { ...voice.text, off: "Voice to text is not switched on here yet. Please type." } }}>
      <div className="min-h-screen bg-white">
        <header className="on-indigo bg-indigo-900 text-white"><div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-2"><Link to="/" className="flex items-center gap-2 text-[17px] font-semibold"><img src="/icon.svg" alt="" width={28} height={28} className="rounded ring-1 ring-white/40" />Azad Ledger Agent</Link>{token && <VoiceLanguage dark />}</div><div className="ajrak" aria-hidden /></header>
        <main className="mx-auto max-w-5xl px-4 py-6">
          {err ? <Problem error={err} /> : null}
          {!token || !app ? <Start info={info.data} open={open} fail={setErr} /> : ["DRAFT", "MORE_NEEDED"].includes(app.status) ? <Form key={app.id} info={info.data} app={app} token={token} setApp={setApp} /> : <Status app={app} close={() => { tab.set("lawyer", ""); setToken(null); setApp(null); }} />}
        </main>
      </div>
    </VoiceCtx.Provider>
  );
}

function Start({ info, open, fail }: { info: FormInfo; open: (x: App) => void; fail: (e: unknown) => void }) {
  const [again, setAgain] = useState(false);
  const [bad, setBad] = useState("");
  const enter = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      open(await api.post<App>("/lawyers/applications/open", { reference: f.get("ref"), email: f.get("email"), password: f.get("pw") }));
    } catch (x) {
      setBad(x instanceof ApiError ? x.message : "This did not work. Please try again.");
    }
  };
  return (
    <div className="grid gap-10 md:grid-cols-[1.4fr_1fr]">
      <div>
        <h1 className="text-balance text-[34px] font-semibold leading-tight">Help families in bonded labour as their lawyer</h1>
        <p className="mt-2 max-w-[60ch] text-[18px] text-soft">Families tell their story here. A person on our team checks each case before it reaches you, so you start with the facts, the papers and the open questions already sorted.</p>
        <Button look="solid" className="mt-5 px-6 py-3 text-[18px]" onClick={() => void api.post<App>("/lawyers/applications").then(open).catch(fail)}>Start my application</Button>
        <h2 className="mt-8 text-[20px] font-semibold">Have these ready</h2>
        <ul className="mt-1 list-disc ps-5 text-[16px]"><li>Your bar licence, as a photo or PDF</li><li>Your CNIC number and office address</li><li>Your work experience and one referee we can call</li></ul>
        <h2 className="mt-6 text-[20px] font-semibold">What happens then</h2>
        <ol className="mt-1 list-decimal ps-5 text-[16px]"><li>An administrator reads your application and checks the licence with the bar council.</li><li>If something is missing, you see what to add.</li><li>After approval you can sign in. You see only the cases given to you.</li></ol>
        {info.demonstration && <div className="mt-6"><Notice tone="warn">This is a demonstration copy. Use invented details, not your real CNIC or licence.</Notice></div>}
      </div>
      <div className="rounded-xl border-2 border-line p-5 md:self-start">
        <h2 className="text-[19px] font-semibold">Already applied?</h2>
        {!again ? <><p className="mb-3 text-soft">See the decision or add what is missing.</p><Button onClick={() => setAgain(true)}>Open my application</Button></> : (
          <form onSubmit={enter} className="mt-2">{bad && <p role="alert" className="mb-2 bg-madder-100 px-3 py-2 text-madder-800">{bad}</p>}
            <label className="mb-3 block font-medium">Application number<input name="ref" className="field num mt-1 uppercase" placeholder="L26-XXXXXX" required autoComplete="off" /></label><label className="mb-3 block font-medium">Email<input name="email" type="email" className="field mt-1" required /></label><label className="mb-3 block font-medium">Password<input name="pw" type="password" className="field mt-1" required autoComplete="current-password" /></label><Button look="solid" type="submit">Open</Button></form>)}
        <p className="mt-4 border-t border-line pt-3 text-soft">Approved already? <Link to="/legal" className="text-indigo-700 underline">Go to the legal dashboard</Link></p>
      </div>
    </div>
  );
}

function Status({ app, close }: { app: App; close: () => void }) {
  const [title, text] = ({ SUBMITTED: ["Your application is with us", "A person will check your licence with the bar council and call one of your referees. Come back with your application number, email and password to see the decision."], APPROVED: ["You are approved", "Sign in to the legal dashboard with your email and the password you chose."], REJECTED: ["We could not accept your application", app.note ?? ""] } as Record<string, [string, string]>)[app.status];
  return (
    <div className="mx-auto max-w-xl">
      <h1 className="text-[30px] font-semibold">{title}</h1>
      <p className="mt-2 text-[18px]">{text}</p>
      <div className="my-5 border-y-4 border-double border-indigo-900 py-4"><p className="text-soft">Application number. Please write it down.</p><p className="num text-[34px] font-semibold">{app.reference}</p>{app.submitted_at && <p className="text-soft">Sent {day(app.submitted_at)}</p>}</div>
      <div className="flex gap-2">{app.status === "APPROVED" && <Link to="/legal" className="rounded bg-indigo-900 px-4 py-2 font-medium text-white">Go to the legal dashboard</Link>}<Button onClick={close}>Close this application</Button></div>
    </div>
  );
}

const Star = () => <span className="ms-0.5 text-madder-700">*<span className="sr-only"> needed</span></span>;
const Group = ({ title, note, children }: { title: string; note?: string; children: ReactNode }) => <section className="mb-8"><h2 className="text-[20px] font-semibold">{title}</h2>{note && <p className="mb-2 max-w-[70ch] text-soft">{note}</p>}<div className="mt-3">{children}</div></section>;

function Form({ info, app, token, setApp }: { info: FormInfo; app: App; token: string; setApp: (x: App) => void }) {
  const [d, setD] = useState<AppDetails>({ ...EMPTY, ...Object.fromEntries(Object.entries(app.details).filter(([, v]) => v !== null && !(Array.isArray(v) && !v.length))) });
  const [step, setStep] = useState(0);
  const [saved, setSaved] = useState<"" | "saving" | "saved">("");
  const [busy, setBusy] = useState("");
  const first = useRef(true);
  const clean = (x: AppDetails) => ({ ...x, licence_valid_until: x.licence_valid_until || null, years_in_practice: x.years_in_practice === null || Number.isNaN(x.years_in_practice) ? null : x.years_in_practice, capacity: x.capacity || 1, district: x.district || null });
  const save = () => api.put<App>("/lawyers/application", clean(d), token).then((x) => { setApp(x); setSaved("saved"); return x; });
  useEffect(() => { // saves by itself a moment after the last change
    if (first.current) return void (first.current = false);
    setSaved("saving");
    const t = setTimeout(() => void save().catch((e) => { setSaved(""); problem(e); }), 700);
    return () => clearTimeout(t);
  }, [d]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = <K extends keyof AppDetails>(k: K, v: AppDetails[K]) => setD((o) => ({ ...o, [k]: v }));
  const text = (k: keyof AppDetails, label: string, o: { hint?: string; type?: string; long?: boolean; voice?: string; place?: string } = {}) => (
    <Field label={label} hint={o.hint}>{(i) => o.long ? <textarea id={i} className="field" rows={3} required={NEEDED.has(k)} value={(d[k] as string) ?? ""} onChange={(e) => set(k, e.target.value as never)} /> : <input id={i} type={o.type ?? "text"} required={NEEDED.has(k)} {...SHAPE[k]} data-voice={o.voice} placeholder={o.place} className="field" value={(d[k] as string) ?? ""} onChange={(e) => set(k, e.target.value as never)} />}</Field>
  );
  const ticks = (k: "courts" | "practice_areas" | "languages" | "districts_served", options: [string, string][]) => <div className="flex flex-wrap gap-2">{options.map(([v, n]) => { const on = d[k].includes(v); return <label key={v} className={clsx("flex cursor-pointer items-center gap-2 rounded-md border-2 px-3 py-1.5", on ? "border-indigo-900 bg-indigo-100 font-medium" : "border-line hover:border-indigo-600")}><input type="checkbox" checked={on} onChange={() => set(k, on ? d[k].filter((x) => x !== v) : [...d[k], v])} />{n}</label>; })}</div>;
  const choice = (k: "complaint_before" | "works_for_owners" | "free_of_charge" | "can_travel", options: [string, string][]) => <div className="flex flex-wrap gap-2" role="radiogroup">{options.map(([v, n]) => <label key={v} className={clsx("flex cursor-pointer items-center gap-2 rounded-md border-2 px-3 py-1.5", d[k] === v ? "border-indigo-900 bg-indigo-100 font-medium" : "border-line hover:border-indigo-600")}><input type="radio" name={k} checked={d[k] === v} onChange={() => set(k, v)} />{n}</label>)}</div>;
  const rows = <T extends Record<string, string>>(k: "education" | "experience" | "referees", blank: T, one: string, fields: [keyof T & string, string, boolean?, string?][]) => {
    const list = d[k] as unknown as T[];
    const put = (n: T[]) => set(k, n as never);
    return <>{list.map((row, n) => <div key={n} className="mb-3 rounded-lg border-2 border-line p-3"><div className="mb-1 flex items-center justify-between"><h3 className="font-semibold">{one} {n + 1}</h3>{list.length > 1 && <button type="button" onClick={() => put(list.filter((_, i) => i !== n))} className="flex items-center gap-1 text-madder-800"><Trash2 size={15} aria-hidden />Remove</button>}</div><div className="grid gap-x-4 sm:grid-cols-2">{fields.map(([f, label, long, type]) => <div key={f} className={long ? "sm:col-span-2" : undefined}><Field label={label}>{(i) => long ? <textarea id={i} className="field" rows={2} value={row[f]} onChange={(e) => put(list.map((x, j) => (j === n ? { ...x, [f]: e.target.value } : x)))} /> : <input id={i} type={type ?? "text"} className="field" value={row[f]} onChange={(e) => put(list.map((x, j) => (j === n ? { ...x, [f]: e.target.value } : x)))} />}</Field></div>)}</div></div>)}<Button onClick={() => put([...list, { ...blank }])}><Plus size={16} aria-hidden />Add another</Button></>;
  };
  const upload = async (kind: string, files: FileList | null) => {
    if (!files?.length) return;
    setBusy(kind);
    try {
      let x = app;
      for (const file of Array.from(files)) {
        const f = new FormData();
        f.append("kind", kind);
        f.append("file", file);
        x = await api.post<App>("/lawyers/application/files", f, token);
      }
      setApp(x);
    } catch (e) {
      problem(e);
    }
    setBusy("");
  };
  const send = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy("send");
    try {
      await save();
      setApp(await api.post<App>("/lawyers/application/submit", { everything_is_true: f.get("true") === "on", may_check: f.get("check") === "on", password: f.get("pw") || null }, token));
      window.scrollTo(0, 0);
    } catch (x) {
      problem(x);
    }
    setBusy("");
  };
  const go = (n: number) => { setStep(n); window.scrollTo(0, 0); };
  /** Next works only when the boxes on this part are filled in properly. Each wrong box says what it needs. */
  const next = () => {
    const wrong = Array.from(document.querySelectorAll<HTMLInputElement>("#part input, #part textarea, #part select")).filter((x) => !x.checkValidity());
    if (wrong.length) return wrong[0].focus();
    go(step + 1);
  };
  const bodies: ReactNode[] = [
    <Group key="a" title="About you" note="Your name as it is on your licence."><div className="grid gap-x-5 sm:grid-cols-2">{text("full_name", "Full name")}{text("father_name", "Father's name")}{text("cnic", "CNIC number", { voice: "digits", place: "00000-0000000-0" })}{text("email", "Email", { type: "email", hint: "You sign in with this later." })}{text("mobile", "Mobile number", { type: "tel" })}{text("whatsapp", "WhatsApp number, if different", { type: "tel" })}
      <Field label="District of your office">{(i) => <select id={i} required className="field" value={d.district ?? ""} onChange={(e) => set("district", e.target.value)}><option value="">Choose</option>{info.districts.map((x) => <option key={x}>{x}</option>)}</select>}</Field>{text("links", "Website, LinkedIn or other page")}</div>{text("office_address", "Office address", { long: true })}{text("about", "A few lines about you", { long: true })}</Group>,
    <Group key="b" title="Your licence" note="An administrator checks these with the bar council."><div className="grid gap-x-5 sm:grid-cols-2"><Field label="Bar council">{(i) => <select id={i} className="field" value={d.bar_council ?? ""} onChange={(e) => set("bar_council", e.target.value)}>{info.councils.map((x) => <option key={x}>{x}</option>)}</select>}</Field>{text("licence_no", "Licence or enrolment number")}{text("enrolled_on", "Date of enrolment", { type: "date" })}{text("licence_valid_until", "Valid until, if printed on it", { type: "date" })}{text("bar_association", "Bar association")}</div><h3 className="mb-1 mt-2 font-medium">Courts you may appear in<Star /></h3>{ticks("courts", Object.entries(info.courts))}</Group>,
    <div key="c"><Group title="Your practice"><div className="grid gap-x-5 sm:grid-cols-2"><Field label="Years in practice">{(i) => <input id={i} type="number" required min={0} max={70} className="field" value={d.years_in_practice ?? ""} onChange={(e) => set("years_in_practice", e.target.value === "" ? null : Number(e.target.value))} />}</Field><Field label="How many of our cases can you take at one time?">{(i) => <input id={i} type="number" min={1} max={50} className="field" value={d.capacity || ""} onChange={(e) => set("capacity", Number(e.target.value))} />}</Field></div><h3 className="mb-1 mt-2 font-medium">Areas of law<Star /></h3>{ticks("practice_areas", Object.entries(info.areas))}<h3 className="mb-1 mt-4 font-medium">Languages you speak with clients<Star /></h3>{ticks("languages", LANGS)}</Group>
      <Group title="Where you can work"><div className="mb-2">{ticks("districts_served", [["ALL", "All of Sindh"]])}</div>{!d.districts_served.includes("ALL") && ticks("districts_served", info.districts.map((x) => [x, x]))}<h3 className="mb-1 mt-4 font-medium">Can you travel to meet a family?</h3>{choice("can_travel", [["YES", "Yes"], ["NO", "No"]])}<h3 className="mb-1 mt-4 font-medium">Can you work free of charge for these families?</h3>{choice("free_of_charge", [["YES", "Yes"], ["SOMETIMES", "Sometimes"], ["NO", "No"]])}</Group></div>,
    <div key="d"><Group title="Work experience" note="Chambers, legal aid offices, NGOs or companies. Start with the newest.">{rows("experience", EMPTY.experience[0], "Job", [["role", "Your role"], ["place", "Where"], ["start", "From"], ["end", "Until"], ["what", "What you did", true]])}</Group><Group title="Bonded labour and labour cases">{text("bonded_labour_work", "Cases like these that you have worked on", { long: true, hint: "Do not write clients' names." })}</Group><Group title="Education">{rows("education", EMPTY.education[0], "Degree", [["degree", "Degree"], ["place", "University or college"], ["year", "Year"]])}</Group><Group title="Referees" note="People who know your work. We call at least one.">{rows("referees", EMPTY.referees[0], "Referee", [["name", "Name"], ["role", "How they know you"], ["phone", "Phone", false, "tel"]])}</Group></div>,
    <Group key="e" title="Papers" note={`Photo or PDF, up to 10 MB each. Stored encrypted and seen only by the administrators.${info.reads_licence ? " The computer reads the licence to help the check, but a person decides." : ""}`}><ul className="border-t border-line">{PAPERS.map(([k, n, h]) => { const have = app.files.filter((f) => f.kind === k); return <li key={k} className="grid gap-2 border-b border-line py-3 sm:grid-cols-[1fr_auto]"><div><p className="flex items-center gap-2 text-[17px] font-semibold">{have.length > 0 && <Check size={18} className="text-neem-800" aria-label="Added" />}{n}</p>{h && <p className="text-soft">{h}</p>}{have.map((f) => <p key={f.id} className="mt-1 flex items-center gap-2"><FileText size={15} aria-hidden />{f.name}<button type="button" className="text-madder-800 underline" onClick={() => void api.del<App>(`/lawyers/application/files/${f.id}`, token).then(setApp).catch(problem)}>Remove</button></p>)}</div><label className={clsx("flex cursor-pointer items-center gap-2 self-start rounded border border-indigo-900/40 px-3 py-1.5 font-medium text-indigo-900 focus-within:outline-3 focus-within:outline-indigo-600 hover:bg-indigo-50", busy === k && "opacity-60")}><Upload size={16} aria-hidden />{busy === k ? "Adding…" : have.length ? "Add another" : "Add file"}<input type="file" className="sr-only" accept="image/jpeg,image/png,image/webp,application/pdf" multiple disabled={Boolean(busy)} onChange={(e) => { void upload(k, e.target.files); e.target.value = ""; }} /></label></li>; })}</ul></Group>,
    <form key="f" onSubmit={send}><Group title="Two questions about trust" note="A yes does not end your application. We will ask you about it."><h3 className="mb-1 font-medium">Has there ever been a complaint against you at a bar council?<Star /></h3>{choice("complaint_before", [["NO", "No"], ["YES", "Yes"]])}{d.complaint_before === "YES" && <div className="mt-2">{text("complaint_details", "What was it about, and how did it end?", { long: true })}</div>}<h3 className="mb-1 mt-4 font-medium">Do you work for owners of kilns, factories or farmland?<Star /></h3>{choice("works_for_owners", [["NO", "No"], ["YES", "Yes"]])}{d.works_for_owners === "YES" && <div className="mt-2">{text("owners_details", "For whom?", { long: true })}</div>}</Group>
      {app.missing.length > 0 && <Notice tone="warn"><strong>Still needed:</strong><ul className="list-disc ps-5">{app.missing.map((m) => <li key={m}>{m}</li>)}</ul></Notice>}
      {!app.has_password && <div className="max-w-sm"><Field label="Choose a password" hint="10 characters or more. You need it to see the decision and to sign in later.">{(i) => <input id={i} name="pw" type="password" className="field" minLength={10} required autoComplete="new-password" />}</Field></div>}
      <label className="mb-2 flex gap-2"><input type="checkbox" name="true" required className="mt-1" />Everything here is true.</label><label className="mb-4 flex gap-2"><input type="checkbox" name="check" required className="mt-1" />You may ask the bar council and my referees about me.</label>
      <Button look="solid" type="submit" className="px-6 py-3 text-[18px]" busy={busy === "send"} disabled={app.missing.length > 0}>Send my application</Button></form>,
  ];
  return (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-2"><h1 className="text-[28px] font-semibold">Lawyer application</h1><p className="text-soft"><span className="num font-medium text-ink">{app.reference}</span> <span role="status">{saved === "saving" ? "Saving…" : saved === "saved" ? "Saved" : ""}</span></p></div>
      {app.status === "MORE_NEEDED" && <div className="mt-3"><Notice tone="warn"><strong>The administrator asks:</strong> {app.note}</Notice></div>}
      {info.demonstration && <p className="mt-1 text-haldi-800">Demonstration copy: use invented details.</p>}
      <nav aria-label="Parts of the application" className="my-5 flex gap-1 overflow-x-auto">{STEPS.map((n, i) => <button key={n} type="button" aria-current={i === step ? "step" : undefined} onClick={() => go(i)} className={clsx("flex shrink-0 items-center gap-2 rounded-md px-3 py-2 font-medium", i === step ? "bg-indigo-900 text-white" : "bg-mist hover:bg-indigo-100")}><span className="num">{i + 1}</span>{n}</button>)}</nav>
      <p className="mb-3 text-soft">A red star means it is needed.</p>
      <div id="part">{bodies[step]}</div>
      <div className="mt-4 flex justify-between border-t border-line pt-4">{step > 0 ? <Button onClick={() => go(step - 1)}>Back</Button> : <span />}{step < 5 && <Button look="solid" className="px-6 py-2" onClick={next}>Next</Button>}</div>
    </>
  );
}
