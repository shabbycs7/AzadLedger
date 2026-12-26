import clsx from "clsx";
import { Mic as MicIcon, Square } from "lucide-react";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../lib/api";
import { byBrowser, cannot, hear, type Hearing } from "../lib/hear";
import type { Lang } from "../lib/types";

/** Which language people speak into the boxes, and (for people without a staff session) the token of the form they have open. */
interface Setup { silent?: boolean; lang: Lang; setLang: (l: Lang) => void; token?: string | null | (() => string | null); text: { speak: string; stop: string; wait: string; off: string; noMic: string; onlyTwo: string; chrome: string; again: string } }
const EN = { speak: "Speak", stop: "Stop", wait: "Writing…", off: "Voice to text is not switched on yet. The administrator can turn it on in Settings.", noMic: "The microphone does not work here. Please type.", onlyTwo: "On this website only Urdu and English can be turned into text.", chrome: "Voice to text needs Google Chrome here. Please open this page in Chrome.", again: "No words were heard. Please speak again, closer to the microphone, or type." };
export const VoiceCtx = createContext<Setup>({ lang: "en", setLang: () => {}, text: EN });
export const VOICE_LANGS: [Lang, string][] = [["en", "English"], ["ur", "اردو"], ["sd", "سنڌي"], ["ps", "پښتو"]];

const saved = (): Lang => {
  try {
    return (window.localStorage.getItem("al-voice") as Lang) || "en";
  } catch {
    return "en";
  }
};
export function useVoiceSetup(token?: string | null): Setup {
  const [lang, set] = useState<Lang>(saved);
  const setLang = (l: Lang) => {
    set(l);
    try {
      window.localStorage.setItem("al-voice", l);
    } catch {
      /* not remembered, still works */
    }
  };
  return { lang, setLang, token, text: EN };
}

const SPEAKABLE = new Set(["text", "search", "number", "tel", "date"]);
const boxOf = (id: string) => document.getElementById(id) as HTMLInputElement | HTMLTextAreaElement | null;
const canSpeak = (el: Element | null) => el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement && SPEAKABLE.has(el.type) && !el.readOnly);
const wants = (el: HTMLInputElement | HTMLTextAreaElement) => (el instanceof HTMLTextAreaElement ? "text" : el.dataset.voice ?? ({ number: "amount", tel: "digits", date: "date" }[el.type] ?? "text"));

/** Puts the words in the box as if they were typed, so every form keeps working the way it did. */
function write(el: HTMLInputElement | HTMLTextAreaElement, value: string) {
  const long = el instanceof HTMLTextAreaElement;
  const next = long && el.value.trim() ? `${el.value.trimEnd()}\n${value}` : value;
  Object.getOwnPropertyDescriptor(long ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype, "value")!.set!.call(el, next);
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.focus();
}

/** A microphone for any box. Nothing is recorded for later: the words go straight into the box. */
export function Mic({ id, big, label }: { id: string; big?: boolean; label?: string }) {
  const { lang, token, text, silent } = useContext(VoiceCtx);
  const rec = useRef<MediaRecorder | null>(null);
  const [show, setShow] = useState(false);
  const [mode, setMode] = useState<"idle" | "rec" | "send">("idle");
  const [note, setNote] = useState("");
  const ear = useRef<Hearing | null>(null);
  useEffect(() => { setShow(canSpeak(boxOf(id))); }, [id]);
  useEffect(() => () => { rec.current?.stream.getTracks().forEach((x) => x.stop()); void ear.current?.stop(); }, []);
  if (!show || silent) return null; // the lawyers' form is filled by typing only
  /** On the public link the browser listens. A number box still gets its number from the same rules as everywhere else. */
  const written = async () => {
    const e = ear.current;
    if (!e) return;
    ear.current = null;
    setMode("send");
    const { text: words, trouble } = await e.stop();
    const el = boxOf(id);
    setNote(words ? "" : trouble === "language" ? text.onlyTwo : trouble === "browser" ? text.chrome : trouble === "microphone" ? text.noMic : text.again);
    if (el && words) {
      try {
        const res = wants(el) === "text" ? { value: words, note: null } : await api.post<{ value: string | null; note: string | null }>("/speech/field", { text: words, want: wants(el) }, typeof token === "function" ? token() : token);
        if (res.value) write(el, res.value);
        setNote(res.note ?? "");
      } catch (x) {
        setNote(x instanceof ApiError ? x.message : text.again);
      }
    }
    setMode("idle");
  };
  const toggle = async () => {
    if (mode === "rec") return ear.current ? void written() : rec.current?.stop();
    setNote("");
    if (await byBrowser()) {
      const no = cannot(lang);
      if (no) return setNote(no === "language" ? text.onlyTwo : text.chrome);
      ear.current = hear(lang, setNote, () => void written());
      return setMode("rec");
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      return setNote(text.noMic);
    }
    const type = ["audio/webm", "audio/mp4", "audio/ogg"].find((m) => MediaRecorder.isTypeSupported(m));
    const r = new MediaRecorder(stream, { mimeType: type, audioBitsPerSecond: 32000 });
    const parts: Blob[] = [];
    r.ondataavailable = (e) => parts.push(e.data);
    r.onstop = async () => {
      stream.getTracks().forEach((x) => x.stop());
      const el = boxOf(id);
      if (!el) return setMode("idle");
      setMode("send");
      try {
        const f = new FormData();
        f.append("file", new File(parts, "voice", { type }));
        f.append("language", lang);
        f.append("want", wants(el));
        const res = await api.post<{ value: string | null; note: string | null }>("/speech", f, typeof token === "function" ? token() : token);
        if (res.value) write(el, res.value);
        setNote(res.note ?? "");
      } catch (e) {
        setNote(e instanceof ApiError && e.message === "VOICE_OFF" ? text.off : e instanceof ApiError ? e.message : text.noMic);
      }
      setMode("idle");
    };
    rec.current = r;
    r.start();
    setMode("rec");
  };
  const Icon = mode === "rec" ? Square : MicIcon;
  return (
    <span className={clsx("inline-flex flex-wrap items-center gap-2", big ? "text-[16px]" : "text-[13px]")}>
      <button type="button" onClick={() => void toggle()} disabled={mode === "send"} aria-label={label ? `${mode === "rec" ? text.stop : text.speak}: ${label}` : undefined} className={clsx("inline-flex items-center gap-1 rounded-full border font-medium disabled:opacity-60", big ? "border-2 px-3 py-1" : "px-2 py-0.5", mode === "rec" ? "border-madder-700 bg-madder-700 text-white" : "border-madder-700/50 text-madder-800 hover:bg-madder-50")}>
        <Icon size={big ? 18 : 14} aria-hidden fill={mode === "rec" ? "currentColor" : "none"} />{mode === "rec" ? text.stop : mode === "send" ? text.wait : text.speak}
      </button>
      {note && <span role="status" className="text-haldi-800">{note}</span>}
    </span>
  );
}

export function VoiceLanguage({ dark }: { dark?: boolean }) {
  const { lang, setLang } = useContext(VoiceCtx);
  return (
    <label className={clsx("flex items-center gap-1.5 text-[14px]", dark ? "text-indigo-100" : "text-soft")} title="The language you speak when you press a microphone"><MicIcon size={16} aria-hidden /><span className="sr-only sm:not-sr-only">Speak in</span>
      <select value={lang} onChange={(e) => setLang(e.target.value as Lang)} className={clsx("rounded border px-1.5 py-1.5 text-[15px]", dark ? "border-white/40 bg-indigo-900 text-white" : "border-indigo-900/40 bg-white text-ink")}>{VOICE_LANGS.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
    </label>
  );
}
