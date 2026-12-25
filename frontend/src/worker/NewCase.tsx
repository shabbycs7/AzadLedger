import clsx from "clsx";
import { Briefcase, Check, Home as HomeIcon, MessagesSquare, Phone, ScanText, Send, Sparkles, WalletCards } from "lucide-react";
import { type ComponentType, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError, tab } from "../lib/api";
import CheckScreen, { type Sent } from "./CheckScreen";
import type { Key } from "./i18n";
import Papers from "./Papers";
import { Bar, BIG, Err, Listen, message, Primary, Speak, useT } from "./shared";
import { Mic } from "../ui/Voice";
import WorkHistory from "./WorkHistory";

interface Fact { key: string; label: string; value: string; quote: string }
interface FieldText { text: string; help: string | null; options: { code: string; label: string }[] }
interface FormState { language: string; danger: boolean; errors: Record<string, string>; required: string[]; values: Record<string, string>; unsure: string[]; recorded: boolean; facts: Fact[]; fields: Record<string, FieldText> }
type Values = Record<string, string>;
type Icon = ComponentType<{ size?: number; className?: string; "aria-hidden"?: boolean }>;

/** One list to tick instead of five questions: the answer a tick stands for, and its opposite. */
const PROBLEMS: [string, string, string, Key][] = [["can_leave", "NO", "YES", "pLeave"], ["threats", "YES", "NO", "pThreat"], ["documents_held", "YES", "NO", "pPapers"], ["wages_withheld", "YES", "NO", "pWages"], ["children_work", "YES", "NO", "pChildren"]];
const UNSURE = "DONT_KNOW";
/** Where a line of the summary is changed in the form. */
const PLACE: Record<string, string> = { ...Object.fromEntries(PROBLEMS.map(([k]) => [k, "problems"])), leave_consequence: "problems", threat_when: "problems", documents_which: "problems", children_count: "problems", name_choice: "name", withheld_amount: "problems", has_cnic: "needs" };

export default function NewCase() {
  const { lang, t } = useT();
  const assisted = useSearchParams()[0].get("with") === "staff";
  const [token, setToken] = useState<string | null>(() => tab.get("intake"));
  const [st, setSt] = useState<FormState | null>(null);
  const [v, setV] = useState<Values>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [view, setView] = useState<"form" | "check" | "done">("form");
  const [goTo, setGoTo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [kept, setKept] = useState(false); // an unfinished form was reopened
  const [noYear, setNoYear] = useState(false);
  const [done, setDone] = useState<Sent | null>(null);
  const [filled, setFilled] = useState<string[]>([]);
  const started = useRef(false);
  const line = useRef<Promise<unknown>>(Promise.resolve()); // saves go one after the other
  const spoken = useRef(false);

  const take = useCallback((s: FormState, all: boolean) => {
    const got = { ...s.values, ...Object.fromEntries(s.unsure.map((k) => [k, UNSURE])) };
    setSt(s);
    setV((o) => (all ? got : { ...got, ...Object.fromEntries(Object.entries(o).filter(([, x]) => x)) }));
  }, []);
  const fresh = useCallback(async () => {
    const r = await api.post<{ token: string }>("/intake/sessions", { language: lang, assisted });
    tab.set("intake", r.token);
    setToken(r.token);
    take(await api.get<FormState>("/intake/form", r.token), true);
    setErrors({});
    setFilled([]);
    setNoYear(false);
    spoken.current = false;
    setView("form");
  }, [lang, assisted, take]);
  /** The app may still be starting up, so try for a while before showing a problem. */
  const begin = async () => {
    setError("");
    for (let i = 0; ; i++) {
      try {
        await fresh();
        return setWaiting(false);
      } catch (e) {
        if (!(e instanceof ApiError && (e.status === 0 || e.status >= 500)) || i >= 10) {
          setWaiting(false);
          return setError(message(e));
        }
        setWaiting(true);
        await new Promise((r) => setTimeout(r, 2000));
      }
    }
  };
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const saved = tab.get("intake");
    void (async () => {
      if (saved) {
        try {
          let s = await api.get<FormState>("/intake/form", saved);
          if (s.language !== lang) {
            await api.post("/intake/language", { language: lang }, saved);
            s = await api.get<FormState>("/intake/form", saved);
          }
          take(s, true);
          setKept(Object.keys(s.values).length > 0 || s.recorded);
          setNoYear(Boolean(s.values.current_age || s.values.start_age || s.values.start_vs_flood));
          return;
        } catch (e) {
          if (!(e instanceof ApiError) || e.status !== 401) await new Promise((r) => setTimeout(r, 1500));
        }
      }
      await begin();
    })();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (view !== "form" || !goTo) return void window.scrollTo({ top: 0 });
    const box = document.getElementById(`f-${goTo}`);
    box?.scrollIntoView({ block: "center" });
    box?.querySelector<HTMLElement>("input, textarea, select, button")?.focus({ preventScroll: true });
    setGoTo("");
  }, [view, goTo]);

  const pack = (x: Values) => Object.fromEntries(Object.entries(x).map(([key, val]) => {
    const pick = Boolean(st?.fields[key]?.options.length);
    return [key, val === UNSURE ? { key, method: UNSURE } : pick ? { key, choice: key === "needs" ? val.split(",").filter(Boolean) : val || null, method: "CHOICE" } : { key, text: val, method: key === "story" && spoken.current ? "VOICE" : "TEXT" }];
  }));
  /** Saves what changed straight away, so nothing is lost and a wrong number is pointed out at once. */
  const save = (change: Values) => {
    setV((o) => ({ ...o, ...change }));
    line.current = line.current.then(async () => {
      try {
        const r = await api.post<FormState>("/intake/form", { answers: pack(change) }, token);
        setSt(r);
        setErrors((o) => ({ ...Object.fromEntries(Object.entries(o).filter(([k]) => !(k in change) && !(k === "problems" && PROBLEMS.some(([p]) => p in change)))), ...r.errors }));
        setError("");
      } catch (e) {
        setError(message(e));
      }
    });
  };
  const type = (k: string, val: string) => setV((o) => ({ ...o, [k]: val }));
  const finish = async () => {
    setBusy(true);
    setError("");
    try {
      await line.current;
      const r = await api.post<FormState>("/intake/form", { answers: pack(v), final: true }, token);
      setSt(r);
      setErrors(r.errors);
      if (Object.keys(r.errors).length) setGoTo(ORDER.find((k) => r.errors[k]) ?? "");
      else setView("check");
    } catch (e) {
      setError(message(e));
    }
    setBusy(false);
  };
  const accept = (f: Fact) => {
    line.current = line.current.then(async () => {
      try {
        await api.post("/intake/answer", { key: "story_facts", choice: [f.key], method: "CHOICE" }, token);
        const r = await api.get<FormState>("/intake/form", token);
        take(r, false);
        setErrors((o) => Object.fromEntries(Object.entries(o).filter(([k]) => !r.values[k] && !(k === "problems" && PROBLEMS.some(([p]) => r.values[p])))));
        setFilled((o) => [...o, PLACE[f.key] ?? f.key]);
      } catch (e) {
        setError(message(e));
      }
    });
  };

  if (view === "done" && done) return <Finished d={done} onAnother={() => { setDone(null); setSt(null); void begin(); }} />;
  if (view === "check" && token) return (
    <>
      <Bar />
      <main className="mx-auto max-w-2xl px-4 pb-16 pt-5">
        <button type="button" onClick={() => setView("form")} className="mb-3 text-[17px] font-semibold text-indigo-700 underline">{t("backToForm")}</button>
        <CheckScreen token={token} onEdit={(k) => { setGoTo(PLACE[k] ?? k); setView("form"); }} onSent={(d) => { tab.set("intake", ""); setDone(d); setView("done"); }} />
      </main>
    </>
  );
  if (!st) return <><Bar /><main className="mx-auto max-w-2xl px-4 py-8"><Err>{error}</Err>{error ? <Primary onClick={() => void begin()}>{t("tryAgain")}</Primary> : <p role="status" className="py-10 text-center text-[18px] text-soft">{waiting ? t("starting") : "…"}</p>}</main></>;

  const f = st.fields;
  const urgent = v.danger_now === "YES";
  const need = new Set(["danger_now", ...(urgent ? ["district", "safe_contact"] : ["story", "work_type", "district", "problems", "advance_taken", "safe_contact", "consent_legal"]), ...(["PHONE_CALL", "MESSAGE_ONLY"].includes(v.safe_contact) ? ["phone"] : []), ...(v.wage_amount && !urgent ? ["wage_unit"] : [])]);
  const say = (k: string) => { const e = errors[k]; return e ? t((e === "NUMBER" && k === "family_size" ? "eCOUNT" : `e${e}`) as Key) : ""; };
  const box = (k: string, label: string, children: ReactNode, hint?: string | null) => <Box key={k} id={k} label={label} star={need.has(k)} bad={say(k)} hint={hint} filled={filled.includes(k)}>{children}</Box>;
  const pick = (k: string, options = f[k].options) => <Pick name={k} value={v[k] ?? ""} options={options} onPick={(c) => save({ [k]: c })} bad={Boolean(errors[k])} />;
  const small = (k: string, o: { money?: boolean; mode?: "numeric" | "tel" | "text"; voice?: string } = {}) => (
    <div className="flex items-center gap-2">
      {o.money && <span className="text-[19px] font-semibold text-soft">Rs.</span>}
      <input id={`i-${k}`} type={o.mode === "tel" ? "tel" : "text"} dir={o.mode === "text" ? "auto" : "ltr"} data-voice={o.voice} inputMode={o.mode ?? "numeric"} aria-invalid={Boolean(errors[k])} aria-describedby={errors[k] ? `e-${k}` : undefined} maxLength={o.mode === "text" ? 120 : 40} autoComplete="off" value={v[k] ?? ""} onChange={(e) => type(k, e.target.value)} onBlur={(e) => e.target.value !== (st.values[k] ?? "") && save({ [k]: e.target.value })} className={clsx("field min-w-0 py-2.5 text-[20px]", errors[k] && "!border-madder-700 !border-2")} />
      <Mic id={`i-${k}`} big label={k} />
    </div>
  );
  const none = v.can_leave === "YES" && PROBLEMS.slice(1).every(([k]) => v[k] === "NO");
  const tick = (k: string, yes: string) => save({ ...(none ? Object.fromEntries(PROBLEMS.map(([p]) => [p, ""])) : {}), [k]: v[k] === yes || (k === "can_leave" && v[k] === "SOMETIMES") ? "" : yes });
  const needs = (v.needs ?? "").split(",").filter(Boolean);
  const yesNo = f.danger_now.options;
  return (
    <>
      <Bar />
      <main className="mx-auto max-w-3xl px-4 pb-16 pt-5">
        {assisted && <p className="mb-4 rounded-lg border-s-4 border-indigo-600 bg-indigo-50 px-4 py-2 text-[16px]">{t("assisted")}</p>}
        <h1 className={clsx("font-semibold", lang === "ur" ? "text-[28px]" : "text-[30px] leading-snug")}>{t("formTitle")}</h1>
        <p className="mb-4 text-[17px] text-soft">{t("formNote")}</p>
        {kept && <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-indigo-50 px-4 py-3 text-[17px]"><span className="font-medium">{t("keptCase")}</span><span className="flex gap-2"><button type="button" onClick={() => setKept(false)} className="rounded-md bg-indigo-900 px-3 py-1.5 font-semibold text-white">{t("goOn")}</button><button type="button" onClick={() => { setKept(false); setSt(null); void begin(); }} className="rounded-md border-2 border-indigo-900 px-3 py-1 font-semibold text-indigo-900">{t("startOver")}</button></span></div>}
        <div>
          <Part icon={MessagesSquare} title={t("step1")} agent={t("agent1")}>
            {box("danger_now", f.danger_now.text, pick("danger_now"))}
            {urgent && (
              <div className="mb-5 rounded-lg border-2 border-madder-700 p-4">
                <p className="text-[19px] font-semibold text-madder-800">{t("dangerTitle")}</p>
                <p className="text-[17px]">{t("dangerText")} {t("dangerShort")}</p>
                <a href="tel:15" className="mt-2 inline-flex items-center gap-2 rounded-md bg-madder-700 px-4 py-2 text-[19px] font-semibold text-white"><Phone size={20} aria-hidden /><span className="num">15</span></a>
              </div>
            )}
            {box("story", f.story.text, <>
              <Speak token={token!} onText={(x) => { spoken.current = true; if (x) save({ story: (v.story ?? "").trim() ? `${v.story.trim()}\n${x}` : x }); else setSt({ ...st, recorded: true }); }} />
              <textarea id="i-story" dir="auto" aria-label={f.story.text} aria-invalid={Boolean(errors.story)} className={clsx("field mt-3 min-h-[150px] text-[19px]", errors.story && "!border-madder-700 !border-2")} value={v.story ?? ""} maxLength={8000} onChange={(e) => type("story", e.target.value)} onBlur={(e) => e.target.value !== (st.values.story ?? "") && save({ story: e.target.value })} />
            </>, t("hello1"))}
            {st.facts.length > 0 && (
              <section aria-live="polite" className="mb-5 rounded-lg border-2 border-indigo-600 bg-indigo-50 p-3">
                <h3 className="flex items-start gap-2 text-[17px] font-semibold"><Sparkles size={20} aria-hidden className="mt-1 shrink-0 text-indigo-700" />{t("understood")}</h3>
                <ul>{st.facts.map((x) => (
                  <li key={x.key} className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-md bg-white px-3 py-2">
                    <div className="min-w-0"><p className="text-[17px]"><span className="text-soft">{x.label}: </span><bdi className="text-[19px] font-semibold">{x.value}</bdi></p><p className="text-[15px] leading-snug text-soft">{t("youSaid")}: “{x.quote}”</p></div>
                    <button type="button" onClick={() => accept(x)} className="flex items-center gap-1.5 rounded-md border-2 border-neem-600 px-3 py-1.5 text-[16px] font-semibold text-neem-800 hover:bg-neem-100"><Check size={18} aria-hidden />{t("fillIn")}</button>
                  </li>
                ))}</ul>
              </section>
            )}
          </Part>

          <Part icon={Briefcase} title={t("partWork")} agent={t("agent2")}>
            {box("work_type", f.work_type.text, pick("work_type"))}
            <div className="grid gap-x-6 sm:grid-cols-2">
              {box("district", f.district.text, <select aria-label={f.district.text} aria-invalid={Boolean(errors.district)} className={clsx("field py-2.5 text-[19px]", errors.district && "!border-madder-700 !border-2")} value={v.district ?? ""} onChange={(e) => save({ district: e.target.value })}><option value="">…</option>{f.district.options.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}</select>)}
              {box("family_size", f.family_size.text, small("family_size"))}
            </div>
            {box("problems", t("problemsQ"), (
              <div className="grid gap-2 sm:grid-cols-2" role="group" aria-label={t("problemsQ")}>
                {PROBLEMS.map(([k, yes, , label]) => <Tick key={k} on={v[k] === yes || (k === "can_leave" && v[k] === "SOMETIMES")} bad={Boolean(errors.problems)} onClick={() => tick(k, yes)}>{t(label)}</Tick>)}
                <Tick on={none} bad={Boolean(errors.problems)} onClick={() => save(Object.fromEntries(PROBLEMS.map(([k, , no]) => [k, none ? "" : no])))}>{t("pNone")}</Tick>
              </div>
            ))}
            {box("start_year", t("yearQ"), <>{small("start_year")}<label className="mt-2 flex items-center gap-2 text-[17px]"><input type="checkbox" className="size-5" checked={noYear} onChange={(e) => setNoYear(e.target.checked)} />{t("noYear")}</label></>, t("yearHint"))}
            {noYear && (
              <div className="mb-5 rounded-lg bg-mist/60 p-3">
                <div className="grid gap-x-6 sm:grid-cols-2">{box("current_age", f.current_age.text, small("current_age"))}{box("start_age", f.start_age.text, small("start_age"))}</div>
                {box("start_vs_flood", f.start_vs_flood.text, pick("start_vs_flood"))}
              </div>
            )}
            {(st.values.start_year || st.values.current_age || st.values.start_vs_flood) && <WorkHistory token={token!} version={st} short />}
          </Part>

          <Part icon={WalletCards} title={t("partMoney")} agent={t("agent1")}>
            {box("advance_taken", f.advance_taken.text, pick("advance_taken", [...yesNo, { code: UNSURE, label: t("dontKnow") }]))}
            <div className="grid gap-x-6 sm:grid-cols-2">
              {v.advance_taken !== "NO" && box("advance_amount", f.advance_amount.text, small("advance_amount", { money: true, voice: "amount" }), t("amountHint"))}
              {box("balance_claimed", f.balance_claimed.text, small("balance_claimed", { money: true, voice: "amount" }), t("amountHint"))}
              {box("wage_amount", f.wage_amount.text, small("wage_amount", { money: true, voice: "amount" }), t("amountHint"))}
              {v.wage_amount && box("wage_unit", t("perWhat"), <select aria-label={t("perWhat")} aria-invalid={Boolean(errors.wage_unit)} className={clsx("field py-2.5 text-[19px]", errors.wage_unit && "!border-madder-700 !border-2")} value={v.wage_unit ?? ""} onChange={(e) => save({ wage_unit: e.target.value })}><option value="">…</option>{f.wage_unit.options.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}</select>)}
            </div>
          </Part>

          <Part icon={ScanText} title={t("papersOpt")} agent={t("agent3")}><Papers token={token!} /></Part>

          <Part icon={Send} title={t("partContact")} agent={t("agent1")}>
            {box("needs", f.needs.text, <div className="grid gap-2 sm:grid-cols-2" role="group" aria-label={f.needs.text}>{f.needs.options.map((o) => <Tick key={o.code} on={needs.includes(o.code)} onClick={() => save({ needs: (needs.includes(o.code) ? needs.filter((x) => x !== o.code) : [...needs, o.code]).join(",") })}>{o.label}</Tick>)}</div>)}
            {box("safe_contact", f.safe_contact.text, pick("safe_contact"))}
            <div className="grid gap-x-6 sm:grid-cols-2">
              {["PHONE_CALL", "MESSAGE_ONLY"].includes(v.safe_contact) && box("phone", f.phone.text, small("phone", { mode: "tel", voice: "digits" }), "0300 1234567")}
              {box("name", t("nameQ"), <>{small("name", { mode: "text" })}{v.name && <label className="mt-2 flex items-center gap-2 text-[17px]"><input type="checkbox" className="size-5" checked={v.name_choice === "REAL_NAME"} onChange={(e) => save({ name_choice: e.target.checked ? "REAL_NAME" : "NICKNAME" })} />{t("nameReal")}</label>}</>)}
            </div>
            {box("consent_legal", f.consent_legal.text, pick("consent_legal"), f.consent_legal.help)}
            {v.consent_legal === "YES" && (v.name || v.phone) && box("consent_identity", f.consent_identity.text, pick("consent_identity"))}
          </Part>

          {Object.keys(errors).length > 0 && (
            <div role="alert" className="mb-4 rounded-lg bg-madder-100 px-4 py-3 text-madder-800">
              <p className="text-[18px] font-semibold">{t("fixThese")}</p>
              <ul className="list-disc ps-6 text-[17px]">{ORDER.filter((k) => errors[k]).map((k) => <li key={k}><button type="button" className="text-start underline" onClick={() => setGoTo(k)}>{k === "problems" ? t("problemsQ") : k === "wage_unit" ? t("perWhat") : f[k].text}</button></li>)}</ul>
            </div>
          )}
          <Err>{error}</Err>
          <Primary className="py-5 text-[22px]" disabled={busy} onClick={() => void finish()}><Check aria-hidden />{t("toCheck")}</Primary>
          <p className="mt-2 text-center text-[16px] text-soft">{t("checkText")}</p>
        </div>
      </main>
    </>
  );
}
const ORDER = ["danger_now", "story", "work_type", "district", "family_size", "problems", "start_year", "current_age", "start_age", "start_vs_flood", "advance_taken", "advance_amount", "balance_claimed", "wage_amount", "wage_unit", "needs", "safe_contact", "phone", "name", "consent_legal", "consent_identity"];

function Part({ icon: I, title, agent, children }: { icon: Icon; title: string; agent: string; children: ReactNode }) {
  return (
    <section className="mb-6 rounded-xl border-2 border-indigo-200 px-4 pb-2 pt-3 sm:px-5">
      <h2 className="mb-4 flex flex-wrap items-center gap-x-2.5 border-b-4 border-double border-indigo-900 pb-2 text-[22px] font-semibold"><I size={24} aria-hidden className="text-indigo-700" />{title}<span className="text-[15px] font-normal text-soft">{agent}</span></h2>
      {children}
    </section>
  );
}

function Box({ id, label, star, bad, hint, filled, children }: { id: string; label: string; star: boolean; bad: string; hint?: string | null; filled: boolean; children: ReactNode }) {
  const { t } = useT();
  return (
    <div id={`f-${id}`} className="mb-5">
      <div className="mb-1.5 flex items-start justify-between gap-3"><p className="text-[19px] font-semibold leading-snug">{label}{star && <span className="ms-1 text-madder-700" title={t("needed")}>*<span className="sr-only"> {t("needed")}</span></span>}</p><Listen text={label} /></div>
      {hint && <p className="mb-1.5 text-[16px] text-soft">{hint}</p>}
      {children}
      {filled && !bad && <p className="mt-1 text-[15px] text-neem-800">{t("filledIn")}</p>}
      {bad && <p id={`e-${id}`} role="alert" className="mt-1.5 text-[17px] font-medium text-madder-800">{bad}</p>}
    </div>
  );
}

const Pick = ({ name, value, options, onPick, bad }: { name: string; value: string; options: { code: string; label: string }[]; onPick: (c: string) => void; bad: boolean }) => (
  <div className="flex flex-wrap gap-2" role="radiogroup">{options.map((o) => { const on = value === o.code; return <label key={o.code} className={clsx("flex cursor-pointer items-center gap-2 rounded-lg border-2 px-3.5 py-2 text-[18px] focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-indigo-600", on ? "border-indigo-900 bg-indigo-100 font-semibold" : bad ? "border-madder-700 hover:bg-madder-50" : "border-indigo-200 hover:border-indigo-600")}><input type="radio" name={name} className="size-5" checked={on} onChange={() => onPick(o.code)} />{o.label}</label>; })}</div>
);

const Tick = ({ on, bad, onClick, children }: { on: boolean; bad?: boolean; onClick: () => void; children: ReactNode }) => (
  <label className={clsx("flex cursor-pointer items-center gap-2.5 rounded-lg border-2 px-3.5 py-2 text-[18px] leading-snug focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-indigo-600", on ? "border-indigo-900 bg-indigo-100 font-semibold" : bad ? "border-madder-700" : "border-indigo-200 hover:border-indigo-600")}><input type="checkbox" className="size-5 shrink-0" checked={on} onChange={onClick} />{children}</label>
);

function Finished({ d, onAnother }: { d: Sent; onAnother: () => void }) {
  const { t } = useT();
  return (
    <>
      <Bar />
      <main className="mx-auto max-w-2xl px-4 py-6">
        <h1 className="flex items-center gap-2 text-[30px] font-semibold"><Check className="text-neem-600" size={34} aria-hidden />{t("doneTitle")}</h1>
        <p className="mt-1 text-[18px]">{t("doneText")}</p>
        <dl className="my-5 border-y-4 border-double border-indigo-900 py-3">
          {([["caseNumber", d.reference], ["secret", d.secret_code], ["wsId", d.ledger_id]] as const).map(([k, v], i) => (
            <div key={k} className="flex flex-wrap items-baseline justify-between gap-x-4 py-1.5"><dt className="text-[18px]">{t(k)}</dt><dd className={clsx("num select-all font-sans font-semibold", i < 2 ? "text-[32px]" : "text-[18px]")}>{v}</dd></div>
          ))}
        </dl>
        <p className="rounded-lg bg-madder-100 px-4 py-3 text-[17px] font-medium text-madder-800">{t("keepSafe")}</p>
        <p className="mt-4 text-[17px]">{t("whatNext")}</p>
        {d.danger && <p className="mt-3 text-[17px] font-semibold">{t("dangerText")}</p>}
        <div className="mt-6 grid gap-3">
          <Primary onClick={onAnother}><MessagesSquare aria-hidden />{t("another")}</Primary>
          <Link to="/" className={clsx(BIG, "justify-center border-indigo-200 hover:bg-indigo-50")}><HomeIcon aria-hidden />{t("home")}</Link>
          {d.assisted && <Link to="/ops" className={clsx(BIG, "justify-center border-indigo-200 hover:bg-indigo-50")}>{t("toDashboard")}</Link>}
        </div>
      </main>
    </>
  );
}
