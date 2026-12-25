import clsx from "clsx";
import { AlertTriangle, Camera, Check, FileText, IdCard, Image as Picture, NotebookPen, PenLine, Plus, Printer, Receipt, Scale, Trash2, WalletCards, X } from "lucide-react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { api, fileUrl } from "../lib/api";
import type { Key } from "./i18n";
import { Mic } from "../ui/Voice";
import { BIG, Err, message, Primary, shrink, useT } from "./shared";
import { TextBox } from "./Tools";

interface Row { line: number; date: string | null; date_text: string | null; kind: string; label: string; money: string; description: string; doubt?: boolean; typed?: boolean; worker_says?: "RIGHT" | "WRONG"; paper?: number }
interface Paper { text: string; text_corrected: boolean; id: string; kind: string; handwritten: boolean | null; image: boolean; read: boolean; needs_person: boolean; rows: Row[]; issues: string[]; page: number | null; pages: number | null }
interface Compared { topic: string; title: string; you: string | null; paper: string; same: boolean | null; note: string }
interface All { papers: Paper[]; in_order: Row[]; missing_pages: string[]; compared: Compared[] }

const KINDS = [["LEDGER", NotebookPen], ["RECEIPT", Receipt], ["WAGE_RECORD", WalletCards], ["IDENTITY", IdCard], ["PHOTO", Picture], ["OTHER", FileText]] as const;
const when = (r: Row) => (r.date ? r.date.split("-").reverse().join("/") : r.date_text);

/** Step 3. The Evidence Agent reads each paper while it is still in the worker's hand, and the worker says if it was read right. */
export default function Papers({ token }: { token: string }) {
  const { t } = useT();
  const [all, setAll] = useState<All | null>(null);
  const [kind, setKind] = useState("LEDGER");
  const [hand, setHand] = useState(false);
  const [adding, setAdding] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");
  const load = useCallback(() => api.get<All>("/intake/evidence", token).then((d) => { setAll(d); return d; }), [token]);
  useEffect(() => { load().then((d) => setAdding(!d.papers.length)).catch((e) => setErr(message(e))); }, [load]);

  const add = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    setErr("");
    setNote("");
    try {
      for (const file of Array.from(files)) {
        const f = new FormData();
        f.append("file", await shrink(file));
        f.append("kind", kind);
        f.append("handwritten", String(hand));
        const r = await api.post<{ note: string | null }>("/intake/upload", f, token);
        if (r.note) setNote(r.note);
      }
      await load();
      setAdding(false);
    } catch (e) {
      setErr(message(e));
    }
    setBusy(false);
  };
  const act = async (work: Promise<unknown>) => {
    setErr("");
    try {
      await work;
      await load();
      return true;
    } catch (e) {
      setErr(message(e));
      return false;
    }
  };

  const n = all?.papers.length ?? 0;
  return (
    <div>
      {n > 0 && all!.papers.map((p, i) => <PaperCard key={p.id} p={p} n={i + 1} token={token} act={act} />)}
      {note && <p role="status" className="mb-4 rounded-lg bg-haldi-100 px-4 py-2 text-[17px] text-haldi-800">{note}</p>}
      {all?.missing_pages.map((m) => <p key={m} className="mb-4 flex gap-2 rounded-lg bg-haldi-100 px-4 py-3 text-[18px] font-medium text-haldi-800"><AlertTriangle aria-hidden className="mt-1 shrink-0" />{m}</p>)}

      {adding ? (
        <div className="rounded-xl border-2 border-indigo-200 p-4">
          <h3 className="mb-2 text-[20px] font-semibold">{t("whichPaper")}</h3>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3" role="group" aria-label={t("whichPaper")}>
            {KINDS.map(([k, Icon]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)} className={clsx("flex min-h-[84px] flex-col items-center justify-center gap-1 rounded-lg border-2 px-2 py-2 text-center text-[16px] font-semibold leading-tight", kind === k ? "border-indigo-900 bg-indigo-100" : "border-indigo-200 hover:bg-indigo-50")}><Icon size={26} aria-hidden className="text-indigo-700" />{t(`k${k}` as Key)}</button>)}
          </div>
          {kind !== "PHOTO" && kind !== "IDENTITY" && (
            <div className="mt-3 grid grid-cols-2 gap-2">
              {([[false, "printed", Printer], [true, "handwritten", PenLine]] as const).map(([v, k, Icon]) => <button key={k} type="button" aria-pressed={hand === v} onClick={() => setHand(v)} className={clsx("flex items-center justify-center gap-2 rounded-lg border-2 px-2 py-2.5 text-[17px] font-semibold", hand === v ? "border-indigo-900 bg-indigo-100" : "border-indigo-200 hover:bg-indigo-50")}><Icon size={20} aria-hidden />{t(k)}</button>)}
            </div>
          )}
          <label className={clsx(BIG, "mt-4 cursor-pointer justify-center border-indigo-900 bg-indigo-900 py-5 text-[21px] text-white focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-indigo-600 hover:bg-indigo-700", busy && "pointer-events-none opacity-70")}>
            <Camera aria-hidden />{busy ? t("reading") : t("addPhoto")}
            <input type="file" multiple accept="image/jpeg,image/png,image/webp,application/pdf" className="sr-only" onChange={(e) => { void add(e.target.files); e.target.value = ""; }} disabled={busy} />
          </label>
          <p className="mt-2 text-[16px] text-soft">{t("photoHint")}</p>
        </div>
      ) : (
        <button type="button" onClick={() => setAdding(true)} className={clsx(BIG, "justify-center border-indigo-900 text-indigo-900 hover:bg-indigo-50")}><Plus aria-hidden />{t("addPhoto")}</button>
      )}
      <Err>{err}</Err>

      {all && all.compared.length > 0 && (
        <section className="mt-6">
          <h3 className="mb-2 flex items-center gap-2 text-[20px] font-semibold"><Scale aria-hidden size={22} className="text-indigo-700" />{t("compareTitle")}</h3>
          {all.compared.map((c) => (
            <div key={c.topic} className={clsx("mb-3 rounded-lg border-s-4 bg-white p-3", c.same === false ? "border-haldi-600 bg-haldi-100/40" : c.same ? "border-neem-600 bg-neem-100/40" : "border-indigo-600 bg-indigo-50")}>
              <p className="text-[18px] font-semibold">{c.title}</p>
              <div className="grid grid-cols-2 gap-3 text-[17px]">{c.you && <p><span className="block text-soft">{t("youTold")}</span><bdi className="text-[21px] font-semibold">{c.you}</bdi></p>}<p><span className="block text-soft">{t("paperSays")}</span><bdi className="text-[21px] font-semibold">{c.paper}</bdi></p></div>
              <p className="mt-1 text-[17px]">{c.note}</p>
            </div>
          ))}
        </section>
      )}
      {n > 1 && all!.in_order.length > 0 && (
        <section className="mt-6"><h3 className="mb-2 text-[20px] font-semibold">{t("inOrder")}</h3>
          <Table rows={all!.in_order} showPaper />
        </section>
      )}
      {!n && <p className="mb-3 mt-2 text-[17px] text-soft">{t("noPapersOk")}</p>}
    </div>
  );
}

/** One line on the paper is one line here: the entry, with the balance written beside it underneath. */
function Table({ rows, showPaper, onCheck }: { rows: Row[]; showPaper?: boolean; onCheck?: (line: number, says: "RIGHT" | "WRONG") => void }) {
  const { t } = useT();
  const lines: Row[][] = [];
  for (const r of rows) {
    const same = lines.find((l) => l[0].line === r.line && l[0].paper === r.paper);
    if (same) same.push(r);
    else lines.push([r]);
  }
  return (
    <ul className="border-y-4 border-double border-indigo-900">
      {lines.map((l) => {
        const r = l.find((x) => x.kind !== "STATED_BALANCE") ?? l[0];
        const balance = l.find((x) => x !== r);
        return (
          <li key={`${r.paper ?? 0}-${r.line}`} className={clsx("grid grid-cols-[1fr_auto] items-start gap-x-3 gap-y-1.5 border-b border-line py-2.5 last:border-0", r.worker_says === "WRONG" && "opacity-60")}>
            <div className="min-w-0">
              <p className="text-[19px] font-semibold leading-snug">{r.label}{showPaper && <span className="text-[15px] font-normal text-soft"> ({t("paperN", { n: r.paper! })})</span>}</p>
              <span className="num text-[16px] text-soft">{when(r) ?? t("noDate")}</span>
            </div>
            <div className="text-end">
              <span className={clsx("num text-[21px] font-semibold", r.worker_says === "WRONG" && "line-through")}>{r.money}</span>
              {balance && <span className="block text-[15px] text-soft">{balance.label}: <span className="num">{balance.money}</span></span>}
              {l.some((x) => x.doubt) && !r.worker_says && <span className="block text-[15px] font-medium text-haldi-800">{t("unclearNo")}</span>}
            </div>
            {onCheck && (
              <div className="col-span-2 flex gap-2">
                {(["RIGHT", "WRONG"] as const).map((s) => { const on = r.worker_says === s; const Icon = s === "RIGHT" ? Check : X; return <button key={s} type="button" aria-pressed={on} onClick={() => onCheck(r.line, s)} className={clsx("flex items-center gap-1 rounded-md border-2 px-3 py-1 text-[16px] font-semibold", on ? (s === "RIGHT" ? "border-neem-600 bg-neem-600 text-white" : "border-madder-700 bg-madder-700 text-white") : "border-indigo-200 hover:bg-indigo-50")}><Icon size={18} aria-hidden />{t(s === "RIGHT" ? "yesRight" : "notRight")}</button>; })}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function PaperCard({ p, n, token, act }: { p: Paper; n: number; token: string; act: (w: Promise<unknown>) => Promise<boolean> }) {
  const { t } = useT();
  const [src, setSrc] = useState("");
  const [big, setBig] = useState(false);
  const [typing, setTyping] = useState(false);
  const [words, setWords] = useState<string | null>(null);
  const [said, setSaid] = useState("");
  useEffect(() => {
    if (!p.image) return;
    let url = "";
    fileUrl(`/intake/evidence/${p.id}/file`, token).then((u) => { url = u; setSrc(u); }).catch(() => {});
    return () => URL.revokeObjectURL(url);
  }, [p.id, p.image, token]);
  const money = !["PHOTO", "IDENTITY"].includes(p.kind);
  const typeRow = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (await act(api.post(`/intake/evidence/${p.id}/row`, { kind: f.get("kind"), amount: f.get("amount"), date: f.get("date") || null }, token))) setTyping(false);
  };
  return (
    <article className="mb-5 overflow-hidden rounded-xl border-2 border-indigo-200">
      <div className="flex items-center justify-between gap-2 bg-indigo-50 px-4 py-2">
        <h3 className="text-[19px] font-semibold">{t("paperN", { n })}: {t(`k${p.kind}` as Key)}</h3>
        <button type="button" onClick={() => act(api.del(`/intake/evidence/${p.id}`, token))} className="flex items-center gap-1 rounded px-2 py-1 text-[16px] font-semibold text-madder-800 hover:bg-madder-50"><Trash2 size={18} aria-hidden />{t("remove")}</button>
      </div>
      <div className="p-4">
        {src && <button type="button" onClick={() => setBig(!big)} aria-expanded={big} className="mb-2 block w-full"><img src={src} alt={t("paperN", { n })} className={clsx("w-full rounded border border-line bg-mist object-contain", big ? "max-h-none" : "max-h-56")} /></button>}
        <p className="mb-3 flex flex-wrap gap-x-4 text-[15px] text-soft"><span>{t("originalKept")}</span>{money && <span className="font-medium text-haldi-800">{t("notChecked")}</span>}</p>
        {!money && <p className="text-[17px]">{t("addedKeep")}</p>}
        {p.issues.length > 0 && <div className="mb-3 rounded-lg bg-haldi-100/60 px-3 py-2"><p className="flex items-center gap-2 text-[17px] font-semibold text-haldi-800"><AlertTriangle size={18} aria-hidden />{t("lookAt")}</p><ul className="list-disc ps-6 text-[17px]">{p.issues.map((x) => <li key={x}>{x}</li>)}</ul></div>}
        {money && <details className="mb-3 rounded-lg border-2 border-indigo-200 p-3" open={Boolean(p.text) && !p.rows.length}><summary className="cursor-pointer text-[18px] font-semibold text-indigo-900">{t("paperText")}</summary><div className="mt-2"><TextBox value={words ?? p.text} onChange={(v) => { setWords(v); setSaid(""); }} rows={7} />{words !== null && words !== p.text && <Primary className="mt-3 py-2.5" disabled={!words.trim()} onClick={() => void act(api.post(`/intake/evidence/${p.id}/text`, { text: words }, token)).then((ok) => { if (ok) { setWords(null); setSaid(t("textSaved")); } })}>{t("sendText")}</Primary>}{said && <p role="status" className="mt-2 text-[16px] text-neem-800">{said}</p>}</div></details>}
        {p.rows.length > 0 && <><h4 className="text-[18px] font-semibold">{t("whatIRead")}</h4><p className="mb-1 text-[16px] text-soft">{t("isRowRight")}</p><Table rows={p.rows} onCheck={(line, says) => void act(api.post(`/intake/evidence/${p.id}/row`, { line, says }, token))} /></>}
        {money && (typing ? (
          <form onSubmit={typeRow} className="mt-3 grid gap-3 rounded-lg bg-indigo-50 p-3 text-[17px] sm:grid-cols-3">
            <label>{t("rDate")}<input id={`d-${p.id}`} name="date" type="text" className="field num mt-1" dir="ltr" placeholder="12/03/2018" autoComplete="off" /><Mic id={`d-${p.id}`} label={t("rDate")} /></label>
            <label>{t("rWhat")}<select name="kind" className="field mt-1">{(["ADVANCE", "REPAYMENT", "DEDUCTION", "WAGE_CREDIT", "INTEREST_OR_CHARGE", "STATED_BALANCE"] as const).map((k) => <option key={k} value={k}>{t(`t${k}` as Key)}</option>)}</select></label>
            <label>{t("rAmount")}<input id={`a-${p.id}`} name="amount" type="text" data-voice="amount" className="field num mt-1" dir="ltr" required autoComplete="off" /><Mic id={`a-${p.id}`} label={t("rAmount")} /></label>
            <div className="flex gap-2 sm:col-span-3"><Primary type="submit" className="w-auto py-2">{t("add")}</Primary><button type="button" onClick={() => setTyping(false)} className="px-3 font-semibold text-indigo-700 underline">{t("close")}</button></div>
          </form>
        ) : <button type="button" onClick={() => setTyping(true)} className="mt-3 flex items-center gap-2 rounded-md bg-mist px-3 py-2 text-[17px] font-medium hover:bg-indigo-100"><PenLine size={18} aria-hidden />{t("typeRow")}</button>)}
      </div>
    </article>
  );
}
