import clsx from "clsx";
import { Check, ChevronDown, CircleHelp, Pencil } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Key } from "./i18n";
import { Err, Listen, message, Primary, useT } from "./shared";
import { Mic } from "../ui/Voice";
import WorkHistory from "./WorkHistory";

export interface Sent { reference: string; secret_code: string; ledger_id: string; danger: boolean; assisted: boolean }
interface Line { key: string; step: number; label: string; value: string; corrected: boolean; unknown: boolean; from_story: boolean }
interface Data { narrative: string[]; story: string | null; lines: Line[]; missing: { key: string; label: string }[]; files: number; recordings: number; external_ai_available: boolean }

/** Everything the worker is about to send, in plain words. Nothing leaves this page until they press the button. */
export default function CheckScreen({ token, onEdit, onSent }: { token: string; onEdit: (k: string) => void; onSent: (d: Sent) => void }) {
  const { t } = useT();
  const [data, setData] = useState<Data | null>(null);
  const [note, setNote] = useState("");
  const [ai, setAi] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get<Data>("/intake/summary", token).then(setData).catch((e) => setErr(message(e))); }, [token]);
  const send = async () => {
    setBusy(true);
    setErr("");
    try {
      onSent(await api.post("/intake/submit", { confirmed: true, correction_note: note || null, external_ai: ai }, token));
    } catch (e) {
      setErr(message(e));
      setBusy(false);
    }
  };
  if (!data) return <>{err ? <Err>{err}</Err> : <p role="status" className="py-10 text-center text-soft">…</p>}</>;
  return (
    <>
      <h1 className="text-[28px] font-semibold leading-snug">{t("checkTitle")}</h1>
      <p className="text-[17px] text-soft">{t("checkText")}</p>

      <section className="mt-5 rounded-xl border-2 border-indigo-900 p-4">
        <div className="flex items-center justify-between gap-2"><h2 className="text-[20px] font-semibold">{t("inShort")}</h2><Listen label text={data.narrative.join(" ")} /></div>
        <div className="mt-2 text-[20px] leading-relaxed">{data.narrative.length ? data.narrative.map((s) => <p key={s} className="mb-1">{s}</p>) : <p className="text-soft">…</p>}</div>
        {data.story && <div className="mt-3 border-t border-line pt-3"><h3 className="text-[17px] font-semibold text-soft">{t("yourWords")}</h3><p className="whitespace-pre-wrap text-[18px]">{data.story}</p><button type="button" onClick={() => onEdit("story")} className="mt-1 flex items-center gap-1 text-[16px] font-semibold text-indigo-700 underline"><Pencil size={16} aria-hidden />{t("change")}</button></div>}
      </section>

      {data.missing.length > 0 && (
        <section className="mt-5 rounded-xl bg-haldi-100/60 p-4">
          <h2 className="flex items-center gap-2 text-[20px] font-semibold text-haldi-800"><CircleHelp aria-hidden />{t("stillMissing")}</h2>
          <p className="text-[17px]">{t("missingOk")}</p>
          <ul className="mt-2 grid gap-2 sm:grid-cols-2">{data.missing.map((m) => <li key={m.key}><button type="button" onClick={() => onEdit(m.key)} className="flex w-full items-center justify-between gap-2 rounded-lg border-2 border-haldi-600/40 bg-white px-3 py-2 text-start text-[17px] font-medium hover:border-haldi-600"><span>{m.label}</span><span className="shrink-0 text-[15px] font-semibold text-indigo-700 underline">{t("answerNow")}</span></button></li>)}</ul>
        </section>
      )}

      <div className="mt-5"><WorkHistory token={token} version={data} short /></div>

      <details className="group mt-5 rounded-xl border-2 border-indigo-200">
        <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-[19px] font-semibold">{t("allAnswers")} <span className="flex items-center gap-2 text-soft"><span className="num">{data.lines.length}</span><ChevronDown aria-hidden className="group-open:rotate-180" /></span></summary>
        {[1, 2, 4].map((step) => {
          const list = data.lines.filter((l) => l.step === step && l.key !== "story");
          return list.length ? (
            <div key={step} className="px-4 pb-2"><h3 className="border-b-2 border-indigo-900 pb-1 text-[17px] font-semibold">{t(`step${step}` as Key)}</h3><ul className="divide-y divide-line">{list.map((l) => (
              <li key={l.key}><button type="button" onClick={() => onEdit(l.key)} className="grid w-full grid-cols-[2fr_3fr_auto] items-baseline gap-3 py-2 text-start text-[17px] hover:bg-indigo-50"><span className="text-soft">{l.label}</span><span className={clsx("font-semibold", l.unknown && "text-soft")}><bdi>{l.value}</bdi>{l.corrected && <span className="ms-2 rounded bg-indigo-100 px-1.5 text-[14px] font-normal">{t("changed")}</span>}</span><Pencil size={16} aria-label={t("change")} className="text-indigo-700" /></button></li>
            ))}</ul></div>
          ) : null;
        })}
        <p className="px-4 pb-3 text-[17px]">{t("filesLine", { a: data.files, b: data.recordings })}</p>
      </details>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-2"><label htmlFor="more-words" className="text-[18px] font-medium">{t("addNote")}</label><Mic id="more-words" big label={t("addNote")} /></div><textarea id="more-words" className="field mt-1 min-h-[80px] text-[18px] font-normal" value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000} />
      {data.external_ai_available && <label className="mt-3 flex items-start gap-3 text-[16px]"><input type="checkbox" className="mt-2 size-5" checked={ai} onChange={(e) => setAi(e.target.checked)} />{t("aiConsent")}</label>}
      <Err>{err}</Err>
      <Primary className="mt-5 py-5 text-[22px]" onClick={send} disabled={busy}><Check aria-hidden />{busy ? t("sending") : t("send")}</Primary>
    </>
  );
}
