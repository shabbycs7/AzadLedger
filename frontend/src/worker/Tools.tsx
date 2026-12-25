import clsx from "clsx";
import { Camera, Copy, Download, ExternalLink, FilePlus2, MapPin, Phone } from "lucide-react";
import { useCallback, useEffect, useId, useState } from "react";
import { Link } from "react-router-dom";
import { api, qs, tab } from "../lib/api";
import type { Lang } from "../lib/types";
import type { Entry } from "../ui/Directory";
import { English } from "../ui/English";
import { Mic } from "../ui/Voice";
import { LANGS, NEEDS, needLabel } from "./i18n";
import { Bar, BIG, Err, message, Primary, shrink, useT } from "./shared";

/** The words of a paper: correct them by typing or speaking, copy them, or keep them as a Word file. */
export function TextBox({ value, onChange, rows = 8 }: { value: string; onChange: (v: string) => void; rows?: number }) {
  const { t } = useT();
  const id = useId();
  const [note, setNote] = useState("");
  const word = async () => {
    const res = await fetch("/api/text-to-word", { method: "POST", headers: { "Content-Type": "application/json", "X-Azad-Ledger": "1" }, body: JSON.stringify({ text: value }) });
    if (!res.ok) return setNote(t("tryAgain"));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = "paper-text.docx";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
  const small = "flex items-center gap-1.5 rounded-md bg-mist px-3 py-2 text-[16px] font-medium hover:bg-indigo-100 disabled:opacity-50";
  return (
    <div>
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2"><label htmlFor={id} className="text-[18px] font-semibold">{t("paperText")}</label><Mic id={id} big label={t("paperText")} /></div>
      <p className="mb-1 text-[16px] text-soft">{t("fixText")}</p>
      <textarea id={id} dir="auto" rows={rows} className="field text-[18px] leading-relaxed" value={value} onChange={(e) => onChange(e.target.value)} />
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" className={small} disabled={!value.trim()} onClick={() => void navigator.clipboard.writeText(value).then(() => setNote(t("copied")))}><Copy size={17} aria-hidden />{t("copy")}</button>
        <button type="button" className={small} disabled={!value.trim()} onClick={() => void word()}><Download size={17} aria-hidden />{t("wordFile")}</button>
        {note && <span role="status" className="self-center text-[16px] text-neem-800">{note}</span>}
      </div>
    </div>
  );
}

/** Photo in, words out. Nothing is stored, so it also helps people who do not want to open a case. */
export function ReadPaper() {
  const { t, lang } = useT();
  const [paper, setPaper] = useState<Lang>(lang);
  const [hand, setHand] = useState(false);
  const [src, setSrc] = useState("");
  const [text, setText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => () => URL.revokeObjectURL(src), [src]);
  const read = async (list: FileList | null) => {
    if (!list?.length) return;
    setBusy(true);
    setErr("");
    setText(null);
    try {
      const file = await shrink(list[0]);
      setSrc(file.type.startsWith("image/") ? URL.createObjectURL(file) : "");
      const f = new FormData();
      f.append("file", file);
      f.append("language", paper);
      f.append("handwritten", String(hand));
      const r = await api.post<{ text: string }>("/paper-to-text", f);
      setText(r.text);
      if (!r.text.trim()) setErr(t("nothingRead"));
    } catch (e) {
      setErr(message(e));
    }
    setBusy(false);
  };
  const pick = "rounded-lg border-2 px-3 py-2 text-[17px] font-semibold";
  return (
    <>
      <Bar />
      <main className="mx-auto max-w-2xl px-4 py-6">
        <h1 className="text-[28px] font-semibold">{t("readPaper")}</h1>
        <p className="mb-4 text-[17px] text-soft">{t("notStored")}</p>
        <p className="mb-1 text-[17px] font-medium">{t("paperLang")}</p>
        <div className="mb-3 grid grid-cols-4 gap-2" role="group" aria-label={t("paperLang")}>{LANGS.map((l) => <button key={l.code} type="button" lang={l.code} aria-pressed={paper === l.code} onClick={() => setPaper(l.code)} className={clsx(`lang-${l.code}`, pick, paper === l.code ? "border-indigo-900 bg-indigo-100" : "border-indigo-200 hover:bg-indigo-50")}>{l.name}</button>)}</div>
        <div className="mb-4 grid grid-cols-2 gap-2">{([[false, "printed"], [true, "handwritten"]] as const).map(([v, k]) => <button key={k} type="button" aria-pressed={hand === v} onClick={() => setHand(v)} className={clsx(pick, hand === v ? "border-indigo-900 bg-indigo-100" : "border-indigo-200 hover:bg-indigo-50")}>{t(k)}</button>)}</div>
        <label className={clsx(BIG, "cursor-pointer justify-center border-indigo-900 bg-indigo-900 py-5 text-[21px] text-white focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-indigo-600 hover:bg-indigo-700", busy && "pointer-events-none opacity-70")}><Camera aria-hidden />{busy ? t("reading") : t("addPhoto")}<input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" className="sr-only" disabled={busy} onChange={(e) => { void read(e.target.files); e.target.value = ""; }} /></label>
        <p className="mt-2 text-[16px] text-soft">{t("photoHint")}</p>
        <Err>{err}</Err>
        {src && <img src={src} alt="" className="mt-4 max-h-80 w-full rounded border border-line bg-mist object-contain" />}
        {text !== null && <div className="mt-4"><TextBox value={text} onChange={setText} rows={10} />{!busy && <English text={text} lang={paper} className="mt-3 text-[17px]" />}<Link to="/new" className={clsx(BIG, "mt-5 justify-center border-indigo-900 text-indigo-900 hover:bg-indigo-50")}><FilePlus2 aria-hidden />{t("toCase")}</Link></div>}
      </main>
    </>
  );
}

/** Real organisations with phone numbers, nearest first. No sign-in, nothing is recorded. */
export function HelpNear() {
  const { t, lang } = useT();
  const [district, setDistrict] = useState(() => tab.get("district") ?? "");
  const [need, setNeed] = useState("");
  const [data, setData] = useState<{ districts: string[]; items: Entry[] } | null>(null);
  const [err, setErr] = useState("");
  const [all, setAll] = useState(false);
  const load = useCallback(() => { setErr(""); api.get<{ districts: string[]; items: Entry[] }>(`/public/help${qs({ district, need })}`).then(setData).catch((e) => setErr(message(e))); }, [district, need]);
  useEffect(() => { load(); setAll(false); }, [load]);
  const link = "inline-flex items-center gap-1.5 rounded-md border-2 border-indigo-200 px-3 py-1.5 text-[17px] font-semibold text-indigo-900 hover:bg-indigo-50";
  const rows = data?.items ?? [];
  return (
    <>
      <Bar />
      <main className="mx-auto max-w-2xl px-4 py-6">
        <h1 className="text-[28px] font-semibold">{t("helpNear")}</h1>
        <p className="my-3 rounded-lg bg-haldi-100 px-4 py-3 text-[17px] font-medium text-haldi-800">{t("callSafe")}</p>
        <a href="tel:15" className="mb-4 flex items-center justify-between gap-3 rounded-lg border-2 border-madder-700 px-4 py-2.5 text-[18px] font-semibold text-madder-800 hover:bg-madder-50"><span>{t("dangerTitle")}</span><span className="num flex items-center gap-1.5"><Phone size={19} aria-hidden />15</span></a>
        <label className="block text-[18px] font-medium">{t("yourDistrict")}<select className="field mt-1 py-2.5 text-[18px]" value={district} onChange={(e) => { setDistrict(e.target.value); tab.set("district", e.target.value); }}><option value="">{t("allDistricts")}</option>{data?.districts.map((d) => <option key={d}>{d}</option>)}</select></label>
        <p className="mb-1 mt-4 text-[18px] font-medium">{t("whatHelp")}</p>
        <div className="flex flex-wrap gap-2" role="group" aria-label={t("whatHelp")}>{["", ...Object.keys(NEEDS)].map((k) => <button key={k} type="button" aria-pressed={need === k} onClick={() => setNeed(k)} className={clsx("rounded-md border-2 px-3 py-1.5 text-[17px] font-semibold", need === k ? "border-indigo-900 bg-indigo-900 text-white" : "border-indigo-200 hover:bg-indigo-50")}>{k ? needLabel(k, lang) : t("anyHelp")}</button>)}</div>
        <Err>{err}</Err>
        {err && <Primary onClick={load}>{t("tryAgain")}</Primary>}
        {data && !rows.length && <p className="mt-6 text-[18px]">{t("noneListed")}</p>}
        {lang !== "en" && rows.length > 0 && <p className="mt-5 text-[15px] text-soft">{t("official")}</p>}
        <ul className="mt-3">{(all ? rows : rows.slice(0, 12)).map((e) => (
          <li key={e.id} className="border-t-2 border-line py-4">
            <div dir="ltr" lang="en" className="lang-en text-start">
              <h2 className="text-[20px] font-semibold leading-snug">{e.name}</h2>
              <p className="text-[16px] text-soft">{[e.kind_name, e.office, e.district].filter(Boolean).join(", ")}</p>
              {e.about && <p className="mt-1 text-[17px]">{e.about}</p>}
              {e.who_for && <p className="text-[16px]"><strong>For:</strong> {e.who_for}</p>}
              {e.conditions && <p className="text-[16px]"><strong>Good to know:</strong> {e.conditions}</p>}
              {e.address && <p className="text-[16px]">{e.address}</p>}
              {e.caution && <p className="mt-1 text-[16px] text-haldi-800">{e.caution}</p>}
            </div>
            {e.km ? <p className="mt-1 text-[16px]">{t("kmAway", { n: e.km })}</p> : null}
            <div className="mt-2 flex flex-wrap gap-2">
              {e.phones.map((p) => <a key={p} href={`tel:${p.replace(/[^\d+]/g, "")}`} className={clsx(link, "num")}><Phone size={18} aria-hidden /><bdi dir="ltr">{p}</bdi></a>)}
              {e.map_url && <a href={e.map_url} target="_blank" rel="noreferrer" className={link}><MapPin size={18} aria-hidden />{t("map")}</a>}
            </div>
            {e.source_url && <a href={e.source_url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-[14px] text-soft underline"><ExternalLink size={13} aria-hidden />{t("readAt")}: <bdi>{e.source_name}</bdi></a>}
          </li>))}</ul>
        {!all && rows.length > 12 && <button type="button" onClick={() => setAll(true)} className={clsx(BIG, "justify-center border-indigo-900 text-indigo-900 hover:bg-indigo-50")}>{t("anyHelp")} (<span className="num">{rows.length}</span>)</button>}
        <p className="mt-6 text-[16px] text-soft">{t("publicInfo")}</p>
      </main>
    </>
  );
}
