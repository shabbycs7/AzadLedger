import clsx from "clsx";
import { useEffect, useState } from "react";
import { api } from "../lib/api";

interface Item { english: string; language: string; numbers_match: boolean }
interface Answer { ready: boolean; item: Item | null }

/** Words in Arabic script (Urdu, Sindhi, Pashto), not just one name inside an English sentence. */
export const foreign = (s?: string | null) => { const n = (s?.match(/[\u0620-\u064a\u066e-\u06d3\u06fa-\u06ff\u0750-\u077f]/g) ?? []).length; return n >= 2 && n > 0.3 * (s!.match(/\p{L}/gu) ?? []).length; };

/** The script to show a text in: people often write or speak another language than the one on their screen. */
export const langOf = (s: string, hint: string) => (!foreign(s) ? (hint === "en" ? "en" : hint) : /[ٻڀٺٽڦڄڃڊڍڏڌڙڪڳڱڻ۾۽]/.test(s) ? "sd" : /[ټځڅډړږښګڼېۍ]/.test(s) ? "ps" : hint === "en" ? "ur" : hint);

const kept = new Map<string, Promise<Answer>>();
let queue: { text: string; lang?: string; done: (a: Answer) => void; fail: (e: unknown) => void }[] = [];
let timer = 0;
/** Asks for a few texts at a time, so the first ones appear while the rest are still being translated. */
function flush() {
  timer = 0;
  const all = queue;
  queue = [];
  for (let i = 0; i < all.length; i += 3) {
    const some = all.slice(i, i + 3);
    api.post<{ ready: boolean; items: (Item | null)[] }>("/translate", { texts: some.map((x) => x.text), language: some[0].lang ?? null })
      .then((r) => some.forEach((x, k) => x.done({ ready: r.ready, item: r.items[k] })))
      .catch((e) => some.forEach((x) => x.fail(e)));
  }
}
function ask(text: string, lang?: string): Promise<Answer> {
  const key = `${lang ?? ""}|${text}`;
  const old = kept.get(key);
  if (old) return old;
  const p = new Promise<Answer>((done, fail) => { queue.push({ text, lang, done, fail }); if (!timer) timer = window.setTimeout(flush, 60); });
  kept.set(key, p);
  p.then((a) => { if (!a.item) kept.delete(key); }).catch(() => kept.delete(key));
  return p;
}

/** The English of a text in another language, under the original. Translated on this computer and marked as such. */
export function English({ text, lang, quiet, className }: { text?: string | null; lang?: string; quiet?: boolean; className?: string }) {
  const [a, setA] = useState<Answer | "wait" | "failed">("wait");
  const needed = foreign(text);
  useEffect(() => {
    if (!needed) return;
    let here = true;
    setA("wait");
    ask(text!, lang && lang !== "en" ? lang : undefined).then((x) => here && setA(x)).catch(() => here && setA("failed"));
    return () => { here = false; };
  }, [text, lang, needed]);
  if (!needed) return null;
  if (a === "wait") return <p lang="en" dir="ltr" className={clsx("lang-en text-[14px] text-soft", className)} role="status">Translating…</p>;
  if (a === "failed" || !a.item) return quiet ? null : <p lang="en" dir="ltr" className={clsx("lang-en text-[14px] text-haldi-800", className)}>{a !== "failed" && !a.ready ? "English translation is not switched on yet. The administrator can turn it on in the Admin dashboard, under Settings and voice." : "This could not be translated by computer. A person has to translate it."}</p>;
  return (
    <div lang="en" dir="ltr" className={clsx("lang-en mt-1 border-s-4 border-neem-600 ps-2.5 text-start text-[15px] text-ink", className)}>
      <span className="text-[13px] font-semibold text-neem-800">In English: </span><span className="whitespace-pre-wrap">{a.item.english}</span>
      <span className="ms-1 text-[12.5px] text-soft">(computer translation{!a.item.numbers_match && <strong className="text-haldi-800">, compare the numbers with the original</strong>})</span>
    </div>
  );
}

/** Any text a person wrote: as it is, with the English under it when it is in another language. */
export const Words = ({ children, lang, className }: { children?: string | null; lang?: string; className?: string }) => <><bdi className={clsx("whitespace-pre-wrap", foreign(children) && "text-[17px]", className)}>{children}</bdi><English text={children} lang={lang} quiet /></>;
