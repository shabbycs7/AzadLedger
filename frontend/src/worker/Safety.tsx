import clsx from "clsx";
import { Check, MapPin, Phone, ShieldAlert, ShieldCheck } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, tab } from "../lib/api";
import { Mic } from "../ui/Voice";
import type { Key } from "./i18n";
import { Bar, BIG, Err, Listen, message, Primary, Speak, useT } from "./shared";

const THREATS = ["VIOLENCE", "LOCKED_IN", "TAKEN", "FOUND_OUT", "WITHDRAW", "FOLLOWED", "EVICTION", "OTHER"] as const;
const CONTACT = ["PHONE_CALL", "MESSAGE_ONLY", "DO_NOT_CONTACT"] as const;

/** The red button. It is on the first page and on the case page, because a frightened person must not have to look for it. */
export function DangerLink() {
  const { t } = useT();
  return (
    <Link to="/safety" className="mt-3 flex items-center justify-center gap-3 rounded-xl border-2 border-white bg-madder-700 px-4 py-3.5 text-white hover:bg-madder-800"><ShieldAlert size={32} aria-hidden className="shrink-0" /><span><span className="block text-[22px] font-semibold leading-snug">{t("danger")}</span><span className="block text-[16px] leading-snug">{t("dangerSub")}</span></span></Link>
  );
}

function Calls() {
  const { t } = useT();
  return (
    <>
      <a href="tel:15" className="flex items-center gap-4 rounded-xl bg-madder-700 px-4 py-4 text-white hover:bg-madder-800"><Phone size={34} aria-hidden className="shrink-0" /><span><span className="block text-[23px] font-semibold leading-snug">{t("dCall")}</span><span className="block text-[16px]">{t("dPolice")}</span></span></a>
      <a href="tel:1099" className="mt-2 flex items-center gap-4 rounded-xl border-2 border-indigo-200 px-4 py-2.5 hover:bg-indigo-50"><Phone size={24} aria-hidden className="shrink-0 text-indigo-700" /><span className="text-[18px]"><strong className="num">1099</strong> {t("dRights")}</span></a>
    </>
  );
}

interface Spot { lat: number; lng: number; metres: number }
const spotOf = (p: GeolocationPosition): Spot => ({ lat: p.coords.latitude, lng: p.coords.longitude, metres: Math.round(p.coords.accuracy) });

/** Asks first, and only then the browser asks too. Nothing is sent before the alert itself is sent. */
function Location({ spot, onSpot }: { spot: Spot | null; onSpot: (s: Spot | null) => void }) {
  const { t } = useT();
  const [state, setState] = useState<"ask" | "wait" | "yes" | "no" | "failed">("ask");
  const find = () => {
    setState("wait");
    if (!navigator.geolocation) return setState("failed");
    const ok = (p: GeolocationPosition) => { onSpot(spotOf(p)); setState("yes"); };
    // first the exact place; indoors a phone often cannot find that, so then the rough one
    navigator.geolocation.getCurrentPosition(ok, () => navigator.geolocation.getCurrentPosition(ok, () => setState("failed"), { timeout: 12_000, maximumAge: 300_000 }), { enableHighAccuracy: true, timeout: 12_000, maximumAge: 30_000 });
  };
  const again = <button type="button" onClick={() => { onSpot(null); setState("ask"); }} className="shrink-0 font-semibold text-indigo-700 underline">{t("locChange")}</button>;
  if (state === "yes" && spot) return <p role="status" className="mt-4 flex items-start gap-2 rounded-xl bg-neem-100 p-4 text-[17px] text-neem-800"><MapPin aria-hidden className="mt-0.5 shrink-0" /><span className="flex-1">{t("locOk", { m: spot.metres })}</span>{again}</p>;
  if (state === "no") return <p role="status" className="mt-4 flex items-start gap-2 rounded-xl bg-mist p-4 text-[17px]"><MapPin aria-hidden className="mt-0.5 shrink-0" /><span className="flex-1">{t("locOff")}</span>{again}</p>;
  return (
    <section className="mt-4 rounded-xl border-2 border-indigo-900 p-4">
      <h2 className="flex items-start gap-2 text-[21px] font-semibold"><MapPin aria-hidden className="mt-1 shrink-0 text-madder-700" />{t("locAsk")}</h2>
      <p className="mb-3 text-[16px] text-soft">{t("locWhy")}</p>
      {state === "wait" ? <p role="status" className="text-[18px] font-medium">{t("locGet")}</p> : (
        <div className="grid grid-cols-[2fr_1fr] gap-3">
          <Primary onClick={find}>{t("locYes")}</Primary>
          <button type="button" onClick={() => setState("no")} className={clsx(BIG, "justify-center border-indigo-200 hover:bg-indigo-50")}>{t("off")}</button>
        </div>
      )}
      {state === "failed" && <Err>{t("locFail")}</Err>}
    </section>
  );
}

/** After the alert: the newer position is sent about twice a minute while the page is open. */
function LiveLocation({ token }: { token: string }) {
  const { t } = useT();
  const [on, setOn] = useState(true);
  const last = useRef(0);
  useEffect(() => {
    if (!on) return;
    const id = navigator.geolocation.watchPosition((p) => {
      if (Date.now() - last.current < 25_000) return;
      last.current = Date.now();
      void api.post("/safety/alert/location", { token, position: spotOf(p) }).catch(() => {});
    }, () => {}, { enableHighAccuracy: true, maximumAge: 15_000 });
    return () => navigator.geolocation.clearWatch(id);
  }, [on, token]);
  if (!on) return null;
  return <p className="mt-4 flex flex-wrap items-start gap-2 rounded-xl bg-indigo-50 p-4 text-[17px]"><MapPin aria-hidden className="mt-0.5 shrink-0 text-indigo-700" /><span className="flex-1">{t("locLive")}</span><button type="button" onClick={() => { setOn(false); void api.post("/safety/alert/location", { token, position: null }).catch(() => {}); }} className="font-semibold text-madder-800 underline">{t("locStop")}</button></p>;
}

export function Safety() {
  const { t, lang } = useT();
  const id = useId();
  const [now, setNow] = useState<boolean | null>(null);
  const [ticked, setTicked] = useState<string[]>([]);
  const [words, setWords] = useState("");
  const [place, setPlace] = useState("");
  const [district, setDistrict] = useState(() => tab.get("district") ?? "");
  const [districts, setDistricts] = useState<string[]>([]);
  useEffect(() => { void api.get<{ districts: string[] }>("/public/help").then((x) => setDistricts(x.districts)).catch(() => {}); }, []);
  const [spot, setSpot] = useState<Spot | null>(null);
  const recording = useRef<File | null>(null);
  const [how, setHow] = useState<string>("");
  const [phone, setPhone] = useState("");
  const [time, setTime] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [sent, setSent] = useState<{ reference: string; with_case: boolean; token: string } | null>(null);
  useEffect(() => { window.scrollTo(0, 0); }, [sent]);
  const send = async () => {
    if (now === null) return setErr(t("dChoose"));
    setBusy(true);
    setErr("");
    try {
      const done = await api.post<{ reference: string; with_case: boolean; token: string }>("/safety/alert", { position: spot, language: lang, danger_now: now, threats: ticked, words, place, phone, safe_time: time, safe_contact: how || "DO_NOT_CONTACT", district: district || null }, tab.get("case") || null);
      if (recording.current) {
        const f = new FormData();
        f.append("token", done.token);
        f.append("file", recording.current);
        await api.post("/safety/alert/voice", f).catch(() => {}); // the alert itself has arrived already
      }
      setSent(done);
    } catch (e) {
      setErr(message(e));
    }
    setBusy(false);
  };
  if (sent)
    return (
      <>
        <Bar />
        <main className="mx-auto max-w-2xl px-4 py-6">
          <div role="status" className="rounded-xl bg-neem-100 p-4 text-neem-800"><h1 className="flex items-center gap-2 text-[26px] font-semibold"><Check size={30} aria-hidden className="shrink-0" />{t("dSent")}</h1><p className="mt-1 text-[18px]">{t("dSentSub")}</p><p className="num mt-2 text-[20px] font-semibold">{sent.reference}</p></div>
          {sent.with_case && <p className="mt-4 flex gap-2 text-[18px]"><ShieldCheck aria-hidden className="mt-1 shrink-0 text-neem-600" />{t("dSealed")}</p>}
          {spot && <LiveLocation token={sent.token} />}
          <div className="mt-5"><Calls /></div>
          <h2 className="mb-1 mt-7 text-[21px] font-semibold">{t("dUntil")}</h2>
          <ul className="list-disc ps-6 text-[18px]">{(["dTip1", "dTip2", "dTip3"] as const).map((k) => <li key={k} className="mb-1">{t(k)}</li>)}</ul>
        </main>
      </>
    );
  const pick = (on: boolean) => clsx(BIG, "justify-center", on ? "border-indigo-900 bg-indigo-900 text-white" : "border-indigo-200 hover:bg-indigo-50");
  const h = "mb-2 mt-7 text-[20px] font-semibold";
  return (
    <>
      <Bar />
      <main className="mx-auto max-w-2xl px-4 py-6">
        <h1 className="mb-3 text-[28px] font-semibold">{t("danger")}</h1>
        <Calls />
        <div className="mt-4 flex items-start gap-2 rounded-lg bg-haldi-100 p-3 text-[17px] text-haldi-800"><p className="flex-1">{t("dHonest")}</p><Listen text={`${t("dCall")}. ${t("dHonest")}`} /></div>
        <Location spot={spot} onSpot={setSpot} />
        <h2 id={`${id}n`} className={h}>{t("dNow")}<span className="text-madder-700" aria-hidden> *</span></h2>
        <div className="grid grid-cols-2 gap-3" role="group" aria-labelledby={`${id}n`}>
          <button type="button" aria-pressed={now === true} onClick={() => { setNow(true); setErr(""); }} className={clsx(BIG, "justify-center", now === true ? "border-madder-700 bg-madder-700 text-white" : "border-madder-700 text-madder-800 hover:bg-madder-50")}>{t("on")}</button>
          <button type="button" aria-pressed={now === false} onClick={() => { setNow(false); setErr(""); }} className={pick(now === false)}>{t("off")}</button>
        </div>
        <h2 id={`${id}t`} className={h}>{t("dWhat")}</h2>
        <div className="grid gap-2 sm:grid-cols-2" role="group" aria-labelledby={`${id}t`}>
          {THREATS.map((k) => {
            const on = ticked.includes(k);
            return <button key={k} type="button" aria-pressed={on} onClick={() => setTicked(on ? ticked.filter((x) => x !== k) : [...ticked, k])} className={clsx("flex items-center gap-3 rounded-md border-2 px-3 py-2.5 text-start text-[18px]", on ? "border-indigo-900 bg-indigo-50 font-semibold" : "border-indigo-200 hover:bg-indigo-50")}><span aria-hidden className={clsx("grid size-6 shrink-0 place-items-center rounded border-2", on ? "border-indigo-900 bg-indigo-900 text-white" : "border-indigo-200")}>{on && <Check size={17} />}</span>{t(`t${k}` as Key)}</button>;
          })}
        </div>
        <label htmlFor={`${id}w`} className="mb-2 mt-7 block text-[20px] font-semibold">{t("dWords")}</label>
        <div className="mb-3"><Speak keep={(f) => { recording.current = f; }} onText={(x) => { if (x) setWords((w) => (w.trim() ? `${w.trim()}\n${x}` : x)); }} /></div>
        <textarea id={`${id}w`} dir="auto" rows={3} maxLength={3000} className="field text-[18px]" value={words} onChange={(e) => setWords(e.target.value)} />
        <div className="mb-1 mt-6 flex flex-wrap items-center justify-between gap-2"><label htmlFor={`${id}p`} className="text-[20px] font-semibold">{t("dWhere")}</label><Mic id={`${id}p`} big label={t("dWhere")} /></div>
        <p className="mb-1 text-[16px] text-soft">{t("dWhereSub")}</p>
        <textarea id={`${id}p`} dir="auto" rows={2} maxLength={500} className="field text-[18px]" value={place} onChange={(e) => setPlace(e.target.value)} />
        {districts.length > 0 && <label className="mt-3 block text-[18px] font-medium">{t("yourDistrict")}<select className="field mt-1 py-2 text-[18px]" value={district} onChange={(e) => setDistrict(e.target.value)}><option value="" />{districts.map((d) => <option key={d} value={d}>{d}</option>)}</select></label>}
        <h2 id={`${id}h`} className={h}>{t("dHow")}</h2>
        <div className="grid gap-2 sm:grid-cols-3" role="group" aria-labelledby={`${id}h`}>{CONTACT.map((k) => <button key={k} type="button" aria-pressed={how === k} onClick={() => setHow(k)} className={clsx("rounded-md border-2 px-3 py-2.5 text-[17px]", how === k ? "border-indigo-900 bg-indigo-900 font-semibold text-white" : "border-indigo-200 hover:bg-indigo-50")}>{t(`c${k}` as Key)}</button>)}</div>
        {(how === "PHONE_CALL" || how === "MESSAGE_ONLY") && (
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <label className="block text-[18px] font-medium">{t("dPhone")}<input className="field num mt-1 text-[20px]" dir="ltr" inputMode="tel" autoComplete="off" maxLength={40} value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
            <label className="block text-[18px] font-medium">{t("dTime")}<input className="field mt-1 text-[18px]" dir="auto" autoComplete="off" maxLength={120} value={time} onChange={(e) => setTime(e.target.value)} /></label>
          </div>
        )}
        <div className="mt-7"><Err>{err}</Err><Primary onClick={() => void send()} disabled={busy}>{t("dSend")}</Primary></div>
      </main>
    </>
  );
}

/** A timer the family sets. If nobody presses "I am safe" in time, people are told. */
export function CheckIn({ token, now, onChange }: { token: string; now: { every_hours: number; next_due: string } | null; onChange: () => void }) {
  const { t } = useT();
  const [err, setErr] = useState("");
  const call = async (path: string, body: unknown = {}) => {
    setErr("");
    try {
      await api.post(path, body, token);
      onChange();
    } catch (e) {
      setErr(message(e));
    }
  };
  const until = now && new Date(now.next_due).toLocaleString("en-GB", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  return (
    <section className={clsx("mb-7 mt-3 rounded-xl border-2 p-4", now ? "border-neem-600 bg-neem-100/40" : "border-indigo-200")}>
      <h2 className="flex items-center gap-2 text-[20px] font-semibold"><ShieldCheck aria-hidden className="shrink-0 text-neem-600" />{t("safeTitle")}</h2>
      {now ? (
        <>
          <p className="mb-3 text-[17px]"><bdi>{t("nextPress", { d: until! })}</bdi></p>
          <button type="button" onClick={() => void call("/worker/safe")} className="flex w-full items-center justify-center gap-2 rounded-xl bg-neem-800 px-4 py-4 text-[23px] font-semibold text-white hover:bg-neem-600"><Check size={28} aria-hidden />{t("iAmSafe")}</button>
          <button type="button" onClick={() => void call("/worker/check-in", { every_hours: 0 })} className="mt-3 text-[16px] font-medium text-indigo-700 underline">{t("timerOff")}</button>
        </>
      ) : (
        <><p className="mb-3 text-[17px] text-soft">{t("safeSub")}</p><div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{[6, 12, 24, 72].map((n) => <button key={n} type="button" onClick={() => void call("/worker/check-in", { every_hours: n })} className="rounded-md border-2 border-indigo-200 px-2 py-2 text-[17px] font-medium hover:bg-indigo-50">{t("everyHours", { n })}</button>)}</div></>
      )}
      <Err>{err}</Err>
    </section>
  );
}
