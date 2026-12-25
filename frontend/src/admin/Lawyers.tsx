import { useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Check, FileText, X } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { ago, day, LANG_NAME, words } from "../lib/format";
import { Badge, Button, Empty, Field, FormDialog, Loading, Notice, problem, Problem, Section } from "../ui/kit";
import type { AppDetails, AppFile, FormInfo } from "../lawyers/Apply";

const STATE: Record<string, [string, "warn" | "info" | "good" | "neutral"]> = { SUBMITTED: ["Waiting for you", "warn"], MORE_NEEDED: ["Asked for more", "info"], APPROVED: ["Approved", "good"], REJECTED: ["Not accepted", "neutral"] };
const Title = ({ children, note }: { children: ReactNode; note: string }) => <div className="mb-5"><h1 className="text-[26px] font-semibold">{children}</h1><p className="max-w-[80ch] text-soft">{note}</p></div>;

interface Row { id: string; reference: string; status: string; name: string | null; district: string | null; years: number | null; areas: string[]; submitted_at: string | null; decided_at: string | null; is_example: boolean; files: number }
export function Applications() {
  const [show, setShow] = useState("SUBMITTED");
  const q = useQuery({ queryKey: ["applications"], queryFn: () => api.get<{ items: Row[]; waiting: number }>("/admin/lawyer-applications") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const rows = q.data.items.filter((x) => x.status === show);
  return (
    <>
      <Title note="A lawyer sees no case and has no account until you have checked the licence and approved. The page to apply is open to everyone.">Lawyers who applied</Title>
      <div className="mb-4 flex flex-wrap items-center gap-1" role="group" aria-label="Show">{Object.entries(STATE).map(([k, [l]]) => <button key={k} type="button" aria-pressed={show === k} onClick={() => setShow(k)} className={clsx("rounded px-3 py-1.5 font-medium", show === k ? "bg-indigo-900 text-white" : "bg-mist hover:bg-indigo-100")}>{l} <span className="num">{q.data.items.filter((x) => x.status === k).length}</span></button>)}<a href="/lawyers" target="_blank" rel="noreferrer" className="ms-auto text-indigo-700 underline">Open the page where lawyers apply</a></div>
      {!rows.length ? <Empty>{show === "SUBMITTED" ? "Nobody is waiting. Send lawyers the address of the page where they apply." : "None."}</Empty> : <ul className="grid gap-2">{rows.map((x) => (
        <li key={x.id}><Link to={`/admin/applications/${x.id}`} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border-2 border-line px-4 py-3 hover:border-indigo-600 hover:bg-indigo-50">
          <span><span className="block text-[18px] font-semibold">{x.name ?? "No name"} {x.is_example && <Badge tone="warn">Invented example</Badge>}</span><span className="text-soft">{x.district}, {x.years ?? "?"} years in practice. {x.areas.join(", ")}.</span></span>
          <span className="text-end text-soft"><span className="num block font-medium text-ink">{x.reference}</span>{x.decided_at ? `Decided ${ago(x.decided_at)}` : x.submitted_at && `Sent ${ago(x.submitted_at)}`}, {x.files} file(s)</span>
        </Link></li>))}</ul>}
    </>
  );
}

interface App { id: string; reference: string; status: string; details: AppDetails; missing: string[]; note: string | null; submitted_at: string | null; decided_at: string | null; decided_by: string | null; is_example: boolean; files: AppFile[]; checks: { ticked?: string[]; council_note?: string | null }; licence_reading: { text: string; number_found: boolean; name_found: boolean } | null; check_list: { code: string; label: string }[]; user_id: string | null }
const KIND: Record<string, string> = { LICENCE: "Bar licence", CNIC: "CNIC", PHOTO: "Photo", CV: "CV", DEGREE: "Degree", EXPERIENCE: "Experience letter", OTHER: "Other paper" };

export function Application() {
  const { id } = useParams();
  const cache = useQueryClient();
  const [ticks, setTicks] = useState<string[]>([]);
  const q = useQuery({ queryKey: ["application", id], queryFn: () => api.get<App>(`/admin/lawyer-applications/${id}`) });
  const info = useQuery({ queryKey: ["lawyer-form"], queryFn: () => api.get<FormInfo>("/lawyers/form"), staleTime: Infinity });
  if (!q.data || !info.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const x = q.data, d = x.details, f = info.data;
  const url = (file: AppFile) => `/api/admin/lawyer-applications/${x.id}/files/${file.id}`;
  const licence = x.files.filter((y) => y.kind === "LICENCE").at(-1);
  const decide = (decision: string) => async (form: FormData) => {
    await api.post(`/admin/lawyer-applications/${x.id}/decide`, { decision, note: form.get("note"), checks: ticks, council_note: form.get("council") || null });
    toast.success({ APPROVED: "Approved. The lawyer can now sign in.", MORE_NEEDED: "The lawyer will see what you asked for.", REJECTED: "The decision is recorded." }[decision]);
    await cache.invalidateQueries();
  };
  const rows = (list: [string, ReactNode][]) => <dl className="grid gap-x-4 border-y border-line py-1 sm:grid-cols-[190px_1fr]">{list.filter(([, v]) => v !== null && v !== undefined && v !== "").map(([k, v]) => <div key={k} className="contents"><dt className="py-0.5 text-soft">{k}</dt><dd className="py-0.5">{v}</dd></div>)}</dl>;
  const Hint = ({ ok, yes, no }: { ok: boolean; yes: string; no: string }) => <p className={clsx("flex items-center gap-1.5 font-medium", ok ? "text-neem-800" : "text-haldi-800")}>{ok ? <Check size={16} aria-hidden /> : <X size={16} aria-hidden />}{ok ? yes : no}</p>;
  return (
    <>
      <Link to="/admin/applications" className="text-indigo-700 underline">All applications</Link>
      <div className="mb-4 mt-1 flex flex-wrap items-center gap-2"><h1 className="text-[28px] font-semibold">{d.full_name}</h1><Badge tone={STATE[x.status]?.[1]}>{STATE[x.status]?.[0]}</Badge>{x.is_example && <Badge tone="warn">Invented example</Badge>}<span className="num text-soft">{x.reference}, sent {day(x.submitted_at)}</span></div>
      {x.decided_at && <Notice><strong>{STATE[x.status][0]}</strong> by {x.decided_by} on {day(x.decided_at)}. {x.note}{x.checks.council_note && <span className="block">Bar council check: {x.checks.council_note}</span>}</Notice>}
      <div className="grid gap-8 xl:grid-cols-[1.2fr_1fr]">
        <div>
          <Section title="Licence">{rows([["Bar council", d.bar_council], ["Licence number", <span className="num font-semibold">{d.licence_no}</span>], ["Enrolled on", day(d.enrolled_on)], ["Valid until", d.licence_valid_until ? day(d.licence_valid_until) : "Not given"], ["Courts", d.courts.map((c) => f.courts[c]).join(", ")], ["Bar association", d.bar_association]])}</Section>
          <Section title="Personal and contact">{rows([["Father's name", d.father_name], ["CNIC", <span className="num">{d.cnic}</span>], ["Mobile", <a className="num text-indigo-700 underline" href={`tel:${d.mobile}`}>{d.mobile}</a>], ["WhatsApp", d.whatsapp], ["Email", d.email], ["Office", d.office_address], ["District", d.district], ["Web pages", d.links], ["About", d.about]])}</Section>
          <Section title="Practice">{rows([["Years in practice", d.years_in_practice], ["Areas of law", d.practice_areas.map((a) => f.areas[a]).join(", ")], ["Languages", d.languages.map((l) => LANG_NAME[l] ?? l).join(", ")], ["Districts", d.districts_served.includes("ALL") ? "All of Sindh" : d.districts_served.join(", ")], ["Bonded labour work", d.bonded_labour_work], ["Cases at one time", d.capacity], ["Free of charge", d.free_of_charge && words(d.free_of_charge)], ["Can travel", d.can_travel && words(d.can_travel)]])}</Section>
          <Section title="Work experience"><ul>{d.experience.map((w, i) => <li key={i} className="border-t border-line py-2"><strong>{w.role}</strong>, {w.place}. <span className="num text-soft">{w.start}{w.end && ` to ${w.end}`}</span>{w.what && <p>{w.what}</p>}</li>)}</ul></Section>
          {d.education.length > 0 && <Section title="Education"><ul>{d.education.map((w, i) => <li key={i} className="border-t border-line py-2"><strong>{w.degree}</strong>, {w.place} <span className="num text-soft">{w.year}</span></li>)}</ul></Section>}
          <Section title="Referees"><ul>{d.referees.map((w, i) => <li key={i} className="border-t border-line py-2"><strong>{w.name}</strong>, {w.role}. <a className="num text-indigo-700 underline" href={`tel:${w.phone}`}>{w.phone}</a></li>)}</ul></Section>
          <Section title="Questions about trust">{rows([["Complaint at a bar council", d.complaint_before === "YES" ? <strong className="text-madder-800">Yes. {d.complaint_details}</strong> : "No"], ["Works for kiln, factory or land owners", d.works_for_owners === "YES" ? <strong className="text-madder-800">Yes. {d.owners_details}</strong> : "No"]])}</Section>
        </div>
        <div>
          <Section title="Papers">
            {licence && <figure className="mb-4">{licence.mime.startsWith("image/") ? <a href={url(licence)} target="_blank" rel="noreferrer"><img src={url(licence)} alt="Bar licence" className="max-h-[420px] w-full border border-line object-contain" /></a> : <a href={url(licence)} target="_blank" rel="noreferrer" className="flex items-center gap-2 text-indigo-700 underline"><FileText aria-hidden />Open the licence (PDF)</a>}
              {x.licence_reading && <figcaption className="mt-2 bg-mist p-3"><p className="text-soft">The computer read the photo and looked for the same details. This only helps you look. It decides nothing.</p><Hint ok={x.licence_reading.number_found} yes="The licence number is on the photo" no="The licence number was not found on the photo" /><Hint ok={x.licence_reading.name_found} yes="The name is on the photo" no="The name was not found on the photo" /><details><summary className="cursor-pointer text-indigo-700">Text on the photo</summary><pre dir="auto" className="whitespace-pre-wrap font-sans">{x.licence_reading.text || "Nothing could be read."}</pre></details></figcaption>}</figure>}
            <ul>{x.files.filter((y) => y !== licence).map((y) => <li key={y.id} className="border-t border-line py-1.5"><a href={url(y)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 text-indigo-700 underline"><FileText size={16} aria-hidden />{KIND[y.kind]}</a> <span className="text-soft">{y.name}, {Math.round(y.size / 1024)} KB</span></li>)}</ul>
            {!x.files.length && <p className="text-soft">No papers.</p>}
          </Section>
          {x.status === "SUBMITTED" && (
            <section className="rounded-xl border-2 border-indigo-900 bg-indigo-50 p-4">
              <h2 className="text-[19px] font-semibold">Your checks</h2>
              <p className="mb-2">Tick each one only when you have really done it.</p>
              <ul>{x.check_list.map((c) => <li key={c.code}><label className="flex gap-2 border-t border-indigo-200 py-2"><input type="checkbox" className="mt-1 size-4" checked={ticks.includes(c.code)} onChange={(e) => setTicks((o) => (e.target.checked ? [...o, c.code] : o.filter((y) => y !== c.code)))} />{c.label}</label></li>)}</ul>
              <div className="mt-3 flex flex-wrap gap-2">
                <FormDialog trigger={<Button look="solid" disabled={ticks.length < x.check_list.length}>Approve this lawyer</Button>} title={`Approve ${d.full_name}?`} note="The lawyer gets an account and can be chosen for cases." submit="Approve" onSubmit={decide("APPROVED")}><Field label="Bar council check: who did you ask, and when?">{(i) => <input id={i} name="council" type="text" className="field" required minLength={5} />}</Field><Field label="Note">{(i) => <textarea id={i} name="note" className="field" rows={2} required minLength={5} />}</Field></FormDialog>
                <FormDialog trigger={<Button>Ask for more</Button>} title="What is missing?" note="The lawyer sees this text and can change the application and send it again." submit="Ask" onSubmit={decide("MORE_NEEDED")}><Field label="Message to the lawyer">{(i) => <textarea id={i} name="note" className="field" rows={3} required minLength={5} />}</Field></FormDialog>
                <FormDialog trigger={<Button>Do not accept</Button>} title="Do not accept this lawyer" submit="Do not accept" look="danger" onSubmit={decide("REJECTED")}><Field label="Reason (the lawyer can read it)">{(i) => <textarea id={i} name="note" className="field" rows={3} required minLength={5} />}</Field></FormDialog>
              </div>
              {ticks.length < x.check_list.length && <p className="mt-2 text-soft">Approve opens after all {x.check_list.length} checks.</p>}
            </section>
          )}
        </div>
      </div>
    </>
  );
}

export interface LawyerCard { id: string; name: string; open_cases: number; active: boolean; application_id: string | null; district: string | null; districts: string[]; areas: string[]; languages: string[]; years: number | null; capacity: number | null; licence_no: string | null; bar_council: string | null; licence_valid_until: string | null; checked_by: string | null; checked_at: string | null; problem: string | null }
export function Lawyers() {
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["admin-lawyers"], queryFn: () => api.get<LawyerCard[]>("/admin/lawyers") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const reload = () => cache.invalidateQueries();
  return (
    <>
      <Title note="Only lawyers on this list can be given a case.">Our lawyers</Title>
      {!q.data.length ? <Empty>No lawyer has been approved yet.</Empty> : <ul className="border-t-4 border-double border-indigo-900">{q.data.map((l) => (
        <li key={l.id} className={clsx("grid gap-3 border-b border-line py-4 md:grid-cols-[1.3fr_1fr_auto]", !l.active && "opacity-60")}>
          <div><h2 className="text-[18px] font-semibold">{l.name}</h2><p className="text-soft">{l.district ?? "No district"}, {l.years ?? "?"} years. {l.languages.map((x) => LANG_NAME[x] ?? x).join(", ")}.</p><p>{l.areas.join(", ")}</p>{l.problem && <p className="mt-1 font-medium text-madder-800">{l.problem}</p>}</div>
          <div><p><span className="text-soft">Licence</span> <span className="num font-medium">{l.licence_no ?? "not on file"}</span></p><p><span className="text-soft">Valid until</span> {l.licence_valid_until ? day(l.licence_valid_until) : "not given"}</p><p><span className="text-soft">Cases</span> <span className="num">{l.open_cases} of {l.capacity ?? "?"}</span></p>{l.checked_by && <p className="text-[14px] text-soft">Checked by {l.checked_by}, {day(l.checked_at)}</p>}</div>
          <div className="flex flex-wrap items-start gap-2">
            {l.application_id && <Link to={`/admin/applications/${l.application_id}`} className="rounded border border-indigo-900/40 px-2 py-1 text-[13px] font-medium text-indigo-900 hover:bg-indigo-50">Full profile</Link>}
            {l.application_id && <FormDialog trigger={<Button small>Update licence</Button>} title={`Licence of ${l.name}`} submit="Save" onSubmit={async (f) => { await api.patch(`/admin/lawyers/${l.id}`, { licence_valid_until: f.get("until") || null, capacity: Number(f.get("cap")), note: f.get("note") }); toast.success("Saved."); await reload(); }}><Field label="Valid until">{(i) => <input id={i} name="until" type="date" className="field" defaultValue={l.licence_valid_until ?? ""} />}</Field><Field label="Cases at one time">{(i) => <input id={i} name="cap" type="number" min={1} max={50} className="field" defaultValue={l.capacity ?? 3} />}</Field><Field label="How you checked">{(i) => <input id={i} name="note" type="text" className="field" required minLength={5} />}</Field></FormDialog>}
            <Button small onClick={() => void api.patch(`/admin/users/${l.id}`, { active: !l.active }).then(async () => { toast.success(l.active ? "This lawyer can no longer sign in." : "This lawyer can sign in again."); await reload(); }).catch(problem)}>{l.active ? "Switch off" : "Switch on"}</Button>
          </div>
        </li>))}</ul>}
    </>
  );
}
