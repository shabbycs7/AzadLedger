import clsx from "clsx";
import { Banknote, BedDouble, BookOpen, Briefcase, Check, FilePlus2, FileText, HeartPulse, IdCard, type LucideIcon, MapPinned, Plus, Printer, ScanText, Scale, ScrollText, Search, ShieldCheck, UserPlus, UsersRound } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { Link, Navigate, Route, Routes } from "react-router-dom";
import { api, tab } from "../lib/api";
import type { Lang } from "../lib/types";
import { type Key, LANGS, NEEDS, needLabel, RIGHTS, translate } from "./i18n";
import NewCase from "./NewCase";
import { VoiceCtx } from "../ui/Voice";
import { HelpNear, ReadPaper } from "./Tools";
import { CheckIn, DangerLink, Safety } from "./Safety";
import { Bar, BIG, Ctx, Err, Listen, message, Primary, useT } from "./shared";

const HELP: Record<string, LucideIcon> = { LEGAL: Scale, CNIC: IdCard, BIRTH_CERTIFICATE: FileText, HEALTHCARE: HeartPulse, EDUCATION: BookOpen, SHELTER: BedDouble, FINANCIAL: Banknote, EMPLOYMENT: Briefcase };
const guess = (): Lang => (["ur", "sd", "ps"] as const).find((l) => navigator.language.toLowerCase().startsWith(l)) ?? "en";

export default function Portal() {
  const [lang, setLangState] = useState<Lang>(() => (tab.get("lang") as Lang) || guess());
  const [say, setSay] = useState<Lang>(() => (tab.get("say") as Lang) || lang);
  const setLang = useCallback((l: Lang) => {
    tab.set("lang", l);
    setLangState(l);
    tab.set("say", l);
    setSay(l);
  }, []);
  const value = useMemo(() => ({ lang, setLang, t: translate(lang) }), [lang, setLang]);
  // every box in the portal takes speech in the language of the screen; NewCase adds its own token
  // The spoken language can be chosen apart from the screen: many people read the English screen and speak Urdu.
  const speakIn = useCallback((l: Lang) => { tab.set("say", l); setSay(l); }, []);
  const voice = useMemo(() => { const t = translate(lang); return { lang: say, setLang: speakIn, token: () => tab.get("intake") || null, text: { speak: t("speak"), stop: t("stopShort"), wait: t("waitShort"), off: t("voiceOff"), noMic: t("noMic"), onlyTwo: t("voiceOnlyTwo"), chrome: t("voiceChrome"), again: t("voiceNone") } }; }, [lang, say, speakIn]);
  useEffect(() => {
    if (lang === "ur") void import("@fontsource/noto-nastaliq-urdu/arabic-400.css");
    if (lang === "sd" || lang === "ps") void import("@fontsource/noto-naskh-arabic/arabic-400.css");
    if (lang === "sd" || lang === "ps") void import("@fontsource/noto-naskh-arabic/arabic-600.css");
    document.documentElement.lang = lang;
    return () => {
      document.documentElement.lang = "en";
    };
  }, [lang]);
  return (
    <Ctx.Provider value={value}>
      <VoiceCtx.Provider value={voice}>
      <div dir={lang === "en" ? "ltr" : "rtl"} className={clsx("min-h-screen bg-white", `lang-${lang}`)}>
        <Routes>
          <Route index element={<Welcome />} />
          <Route path="new" element={<NewCase />} />
          <Route path="track" element={<Track />} />
          <Route path="rights" element={<Rights />} />
          <Route path="help" element={<HelpNear />} />
          <Route path="safety" element={<Safety />} />
          <Route path="read" element={<ReadPaper />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
      </VoiceCtx.Provider>
    </Ctx.Provider>
  );
}

function Welcome() {
  const { lang, setLang, t } = useT();
  const tile = (to: string, icon: ReactNode, title: Key, sub: Key) => (
    <Link to={to} className="flex items-center gap-3 rounded-xl border-2 border-indigo-200 px-4 py-4 hover:border-indigo-600 hover:bg-indigo-50"><span className="text-indigo-700">{icon}</span><span><span className="block text-[20px] font-semibold leading-snug">{t(title)}</span><span className="block text-[16px] leading-snug text-soft">{t(sub)}</span></span></Link>
  );
  return (
    <>
      <Bar>
        <div className="mx-auto max-w-2xl px-4 pb-8 pt-3">
          <section className="mb-4" aria-label={t("forStaff")}>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{([["/ops", "ngoDash", UsersRound], ["/legal", "legalDash", ScrollText], ["/admin", "adminDash", ShieldCheck], ["/lawyers", "lawyerJoin", UserPlus]] as const).map(([to, k, Icon]) => <Link key={to} to={to} className="flex items-center justify-center gap-1.5 rounded-lg border border-white/30 bg-white/10 px-2.5 py-2 text-center text-[15px] font-semibold text-white hover:bg-white/20"><Icon size={18} aria-hidden className="shrink-0" /><span>{t(k)}</span></Link>)}</div>
          </section>
          <div className="mb-7 grid grid-cols-4 gap-2" role="group" aria-label="Language">
            {LANGS.map((l) => (
              <button key={l.code} type="button" lang={l.code} aria-pressed={lang === l.code} onClick={() => setLang(l.code)} className={clsx(`lang-${l.code}`, "rounded-md border-2 py-1.5 text-[18px]", lang === l.code ? "border-white bg-white font-semibold text-indigo-900" : "border-white/40 hover:border-white")}>{l.name}</button>
            ))}
          </div>
          <h1 className={clsx("text-balance font-semibold", lang === "ur" ? "text-[30px]" : "text-[36px] leading-tight")}>{t("tagline")}</h1>
          <p className="mt-2 text-[19px] text-indigo-100">{t("intro")}</p>
          <Link to="/new" className="mt-5 flex items-center justify-center gap-3 rounded-xl bg-white px-4 py-5 text-indigo-900 hover:bg-indigo-100"><FilePlus2 size={38} aria-hidden className="shrink-0 text-madder-700" /><span><span className="block text-[25px] font-semibold leading-snug">{t("start")}</span><span className="block text-[17px] leading-snug text-soft">{t("startSub")}</span></span></Link>
          <DangerLink />
        </div>
      </Bar>
      <main className="mx-auto max-w-2xl px-4 py-6">
        <div className="grid gap-3 sm:grid-cols-2">{tile("/track", <Search aria-hidden size={28} />, "track", "trackSub")}{tile("/help", <MapPinned aria-hidden size={28} />, "helpNear", "helpNearSub")}{tile("/read", <ScanText aria-hidden size={28} />, "readPaper", "readPaperSub")}{tile("/rights", <Scale aria-hidden size={28} />, "rights", "rightsSub")}</div>
        <h2 className="mb-3 mt-9 text-[22px] font-semibold">{t("howTitle")}</h2>
        <ol>
          {([1, 2, 3, 4] as const).map((n) => (
            <li key={n} className="relative flex gap-4 pb-5 last:pb-0">
              {n < 4 && <span aria-hidden className="absolute start-[19px] top-10 h-[calc(100%-2.5rem)] w-0.5 bg-indigo-200" />}
              <span className="num grid size-10 shrink-0 place-items-center rounded-full bg-indigo-900 text-[19px] font-semibold text-white">{n}</span>
              <div><h3 className="text-[19px] font-semibold leading-snug">{t(`step${n}`)}</h3><p className="text-[17px] text-soft">{t(`how${n}`)}</p></div>
            </li>
          ))}
        </ol>
        <p className="mt-6 text-[17px]">{t("whatNext")}</p>
      </main>
    </>
  );
}

// ------------------------------------------------------------------ tracking

interface Mine { reference: string; step: number; closed: boolean; submitted_at: string; legal: string | null; asked_for_lawyer: boolean; requested: string[]; check_in: { every_hours: number; next_due: string } | null; consent_requests: { filing_id: string; recipient: string; procedure: string }[]; consents: Record<string, boolean>; support: { category: string; status: string }[]; next_check_in: string | null }
interface MyStory { language: Lang; lines: string[]; said: string | null; added: string | null; district: string | null }

function Track() {
  const { t, lang } = useT();
  const [token, setToken] = useState<string | null>(() => tab.get("case"));
  const [ref, setRef] = useState("");
  const [code, setCode] = useState("");
  const [mine, setMine] = useState<Mine | null>(null);
  const [story, setStory] = useState<MyStory | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback((tok: string) => api.get<Mine>("/worker/case", tok).then(setMine).catch(() => { tab.set("case", ""); setToken(null); }), []);
  useEffect(() => { if (token) void load(token); }, [token, load]);
  const change = async (path: string, body: unknown) => {
    setErr("");
    try {
      await api.post(path, body, token);
      await load(token!);
    } catch (e) {
      setErr(message(e));
    }
  };
  if (!token || !mine)
    return (
      <>
        <Bar />
        <main className="mx-auto max-w-2xl px-4 py-6">
          <h1 className="mb-4 text-[28px] font-semibold">{t("track")}</h1>
          <Err>{err}</Err>
          <form onSubmit={async (e) => { e.preventDefault(); setErr(""); try { const r = await api.post("/worker/login", { reference: ref, code }); tab.set("case", r.token); setToken(r.token); } catch (x) { setErr(message(x)); } }}>
            <label className="block text-[18px] font-medium">{t("caseNumber")}<input className="field num mt-1 py-3 text-[24px] uppercase" dir="ltr" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="C26-XXXXXX" autoComplete="off" required /></label>
            <label className="mt-4 block text-[18px] font-medium">{t("secret")}<input className="field num mt-1 py-3 text-[24px] uppercase" dir="ltr" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" required /></label>
            <Primary type="submit" className="mt-5">{t("open")}</Primary>
          </form>
        </main>
      </>
    );
  const steps: Key[] = ["s1", "s2", "s3", "s4", "s5"];
  return (
    <>
      <Bar />
      <main className="mx-auto max-w-2xl px-4 py-6">
        <p className="num font-sans text-[18px] font-semibold">{mine.reference}</p>
        <h1 className="mb-1 text-[26px] font-semibold">{t("progress")}</h1>
        <p className="mb-4 text-[17px] text-soft">{mine.next_check_in && !mine.closed && t("nextCheck", { d: mine.next_check_in.split("-").reverse().join("/") })}</p>
        <Err>{err}</Err>
        {!mine.closed && <><DangerLink /><CheckIn token={token} now={mine.check_in} onChange={() => void load(token)} /></>}
        {mine.consent_requests.map((c) => (
          <section key={c.filing_id} className="mb-6 rounded-lg border-2 border-indigo-900 p-4">
            <p className="text-[19px] font-semibold">{t("sendAsk")}</p>
            <p className="my-2 text-[18px]"><bdi>{c.recipient}</bdi> (<bdi>{c.procedure}</bdi>)</p>
            <div className="grid grid-cols-2 gap-3">
              <Primary onClick={() => change("/worker/consent", { scope: "EXTERNAL_SUBMISSION", granted: true, filing_id: c.filing_id })}>{t("agree")}</Primary>
              <button type="button" className={clsx(BIG, "justify-center border-indigo-200")} onClick={() => change("/worker/consent", { scope: "EXTERNAL_SUBMISSION", granted: false, filing_id: c.filing_id })}>{t("refuse")}</button>
            </div>
          </section>
        ))}
        <ol>
          {steps.map((s, i) => {
            const n = i + 1;
            const past = n < mine.step || (n === 5 && mine.closed);
            const here = n === mine.step && !past;
            return (
              <li key={s} aria-current={here ? "step" : undefined} className="relative flex gap-3 pb-6 last:pb-0">
                {n < 5 && <span aria-hidden className={clsx("absolute start-[15px] top-8 h-[calc(100%-2rem)] w-0.5", n < mine.step ? "bg-indigo-900" : "bg-line")} />}
                <span className={clsx("grid size-8 shrink-0 place-items-center rounded-full border-2", past ? "border-indigo-900 bg-indigo-900 text-white" : here ? "border-madder-700 bg-white" : "border-line")}>{past ? <Check size={18} aria-hidden /> : here ? <span className="size-3 rounded-full bg-madder-700" /> : null}</span>
                <span className={clsx("text-[19px]", here ? "font-semibold" : !past && "text-soft")}>{t(s)}{s === "s3" && mine.legal && <span className="block text-[16px] font-normal text-soft">{t(`legal${mine.legal}` as Key)}</span>}</span>
              </li>
            );
          })}
        </ol>
        <section className="mt-7 rounded-xl border-2 border-indigo-200 p-4">
          {!story ? <><button type="button" className="flex items-center gap-2 text-[19px] font-semibold text-indigo-900 underline underline-offset-4" onClick={() => void api.get<MyStory>("/worker/summary", token).then((x) => { if (x.language === "ur") void import("@fontsource/noto-nastaliq-urdu/arabic-400.css"); else if (x.language !== "en") void import("@fontsource/noto-naskh-arabic/arabic-400.css"); setStory(x); if (x.district) tab.set("district", x.district); }).catch((e) => setErr(message(e)))}><FileText aria-hidden />{t("showMine")}</button><p className="mt-1 text-[16px] text-soft">{t("onlyAlone")}</p></> : (
            <div lang={story.language} dir={story.language === "en" ? "ltr" : "rtl"} className={`lang-${story.language}`}>
              <div className="flex items-center justify-between gap-2"><h2 className="text-[20px] font-semibold">{t("inShort")}</h2><Listen label text={story.lines.join(" ")} /></div>
              {story.lines.map((x) => <p key={x} className="mb-1 text-[19px]">{x}</p>)}
              {story.said && <div className="mt-3 border-t border-line pt-3"><h3 className="text-[17px] font-semibold text-soft">{t("yourWords")}</h3><p className="whitespace-pre-wrap text-[18px]">{story.said}</p></div>}
              <div className="no-print mt-3 flex gap-2"><button type="button" onClick={() => window.print()} className="flex items-center gap-1.5 rounded-md bg-mist px-3 py-2 text-[16px] font-medium hover:bg-indigo-100"><Printer size={17} aria-hidden />{t("printIt")}</button><button type="button" onClick={() => setStory(null)} className="rounded-md bg-mist px-3 py-2 text-[16px] font-medium hover:bg-indigo-100">{t("close")}</button></div>
            </div>)}
        </section>
        <Link to="/help" className="mt-3 flex items-center gap-3 rounded-xl border-2 border-indigo-200 px-4 py-3 hover:bg-indigo-50"><MapPinned aria-hidden className="text-indigo-700" /><span><span className="block text-[19px] font-semibold">{t("helpNear")}</span><span className="block text-[16px] text-soft">{t("helpNearSub")}</span></span></Link>
        {!mine.closed && (
          <>
            <h2 className="mb-2 mt-8 text-[21px] font-semibold">{t("askHelp")}</h2>
            <div className="grid grid-cols-2 gap-2">
              {Object.keys(NEEDS).map((k) => {
                const on = mine.requested.includes(k);
                const Icon = HELP[k] ?? Plus;
                return <button key={k} type="button" disabled={on} onClick={() => change("/worker/request", { need: k })} className={clsx("flex items-center gap-2 rounded-md border-2 px-3 py-2 text-start text-[17px]", on ? "border-transparent bg-neem-100 text-neem-800" : "border-indigo-200 hover:bg-indigo-50")}>{on ? <Check size={20} aria-hidden /> : <Icon size={20} aria-hidden />}<span>{needLabel(k, lang)}{on && <span className="sr-only"> ({t("asked")})</span>}</span></button>;
              })}
            </div>
            <h2 className="mb-2 mt-8 text-[21px] font-semibold">{t("yourChoice")}</h2>
            {([["SHARE_WITH_LEGAL_TEAM", "mayLawyer"], ["SHARE_IDENTITY_WITH_LAWYER", "mayName"]] as const).map(([scope, k]) => (
              <div key={scope} className="flex items-center justify-between gap-3 border-t border-line py-3 text-[17px]">
                <span>{t(k)}</span>
                <span className="flex shrink-0 overflow-hidden rounded-md border-2 border-indigo-900" role="group" aria-label={t(k)}>
                  {[true, false].map((v) => <button key={String(v)} type="button" aria-pressed={mine.consents[scope] === v} onClick={() => change("/worker/consent", { scope, granted: v })} className={clsx("px-4 py-1.5 font-semibold", mine.consents[scope] === v ? "bg-indigo-900 text-white" : "hover:bg-indigo-50")}>{t(v ? "on" : "off")}</button>)}
                </span>
              </div>
            ))}
          </>
        )}
      </main>
    </>
  );
}

function Rights() {
  const { t, lang } = useT();
  return (
    <>
      <Bar />
      <main className="mx-auto max-w-2xl px-4 py-6">
        <h1 className="mb-1 text-[28px] font-semibold">{t("rights")}</h1>
        <p className="text-[17px] text-soft">{t("lawNote")}</p>
        <ul className="mt-5">
          {RIGHTS.map((r) => (
            <li key={r.cite} className="flex items-start justify-between gap-3 border-t border-line py-4">
              <div><p className="text-[20px] font-semibold leading-snug" style={lang === "ur" ? { lineHeight: 2 } : undefined}>{r.text[lang]}</p><p dir="ltr" className="mt-1 text-start font-sans text-[14px] text-soft rtl:text-end">{r.cite}</p></div>
              <Listen text={r.text[lang]} />
            </li>
          ))}
        </ul>
        <Link to="/new" className={clsx(BIG, "mt-5 justify-center border-indigo-900 bg-indigo-900 text-white")}><Plus aria-hidden />{t("start")}</Link>
      </main>
    </>
  );
}
