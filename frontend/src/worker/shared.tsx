import clsx from "clsx";
import { LogOut, Mic, Square, Volume2 } from "lucide-react";
import { createContext, type ReactNode, useContext, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, tab } from "../lib/api";
import { byBrowser, cannot, hear, type Hearing, PHONE, type Trouble } from "../lib/hear";
import type { Lang } from "../lib/types";
import { VOICE_LANGS, VoiceCtx } from "../ui/Voice";
import type { Key } from "./i18n";

export type T = (k: Key, v?: Record<string, string | number>) => string;
export const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: T }>({ lang: "en", setLang: () => {}, t: (k) => k });
export const useT = () => useContext(Ctx);

export const BIG = "flex w-full items-center gap-3 rounded-lg border-2 px-4 py-3 text-start text-[19px] font-semibold";
export const Primary = ({ children, className, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement>) => <button type="button" {...p} className={clsx(BIG, "justify-center border-indigo-900 bg-indigo-900 text-white hover:bg-indigo-700 disabled:opacity-50", className)}>{children}</button>;
export const Err = ({ children }: { children: ReactNode }) => (children ? <p role="alert" className="my-3 rounded-lg bg-madder-100 px-4 py-3 font-medium text-madder-800">{children}</p> : null);
export const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Please try again.");

/** Closes the page fast and leaves nothing behind in this tab. */
const leave = () => {
  tab.clear();
  void fetch("/api/public/leave", { method: "POST", keepalive: true, credentials: "same-origin" }).catch(() => {}); // this browser also forgets what was entered in it
  window.location.replace("https://www.google.com/search?q=weather");
};

export function Bar({ children, wide }: { children?: ReactNode; wide?: boolean }) {
  const { t } = useT();
  return (
    <header className="on-indigo bg-indigo-900 text-white">
      <div className={clsx("mx-auto flex items-center justify-between gap-2 px-4 py-2", wide ? "max-w-6xl" : "max-w-2xl")}>
        <Link to="/" className="flex items-center gap-2 rounded font-sans text-[17px] font-semibold"><img src="/icon.svg" alt="" width={28} height={28} className="rounded ring-1 ring-white/40" />Azad Ledger Agent</Link>
        <button type="button" onClick={leave} className="flex items-center gap-1.5 rounded-md bg-madder-700 px-3 py-1.5 font-semibold hover:bg-madder-800"><LogOut size={18} aria-hidden className="rtl:-scale-x-100" />{t("exit")}</button>
      </div>
      {children}
      <div className="ajrak" aria-hidden />
    </header>
  );
}

/** Reads a text aloud with a voice that is already on the phone or computer. Shown only if there is one for this language. */
export function Listen({ text, label }: { text: string; label?: boolean }) {
  const { lang, t } = useT();
  const [voice, setVoice] = useState<SpeechSynthesisVoice | null>(null);
  useEffect(() => {
    const synth = window.speechSynthesis;
    if (!synth) return;
    const pick = () => setVoice(synth.getVoices().find((v) => v.lang.toLowerCase().startsWith(lang)) ?? null);
    pick();
    synth.addEventListener?.("voiceschanged", pick);
    return () => synth.removeEventListener?.("voiceschanged", pick);
  }, [lang]);
  if (!voice) return null;
  const say = () => {
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice;
    u.lang = voice.lang;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(u);
  };
  return <button type="button" onClick={say} aria-label={t("listen")} className="flex shrink-0 items-center gap-2 rounded-full border-2 border-indigo-200 bg-white p-2 text-[16px] font-semibold text-indigo-700 hover:bg-indigo-50"><Volume2 size={22} aria-hidden />{label && t("listen")}</button>;
}

/** Records the voice and hands back the draft text. On the full app this computer writes the words down; on the public link the browser does. */
export function Speak({ token, small, onText, keep }: { token?: string; small?: boolean; onText: (text: string | null) => void; keep?: (recording: File) => void }) {
  const { t } = useT();
  const { lang: say, setLang: setSay } = useContext(VoiceCtx);
  const rec = useRef<MediaRecorder | null>(null);
  const ear = useRef<Hearing | null>(null);
  const [online, setOnline] = useState(false);
  const [mode, setMode] = useState<"idle" | "rec" | "send">("idle");
  const [secs, setSecs] = useState(0);
  const [note, setNote] = useState("");
  const [live, setLive] = useState("");
  useEffect(() => { void byBrowser().then(setOnline); }, []);
  useEffect(() => {
    if (mode !== "rec") return;
    const i = setInterval(() => setSecs((s) => s + 1), 1000);
    return () => clearInterval(i);
  }, [mode]);
  useEffect(() => () => { rec.current?.stream.getTracks().forEach((x) => x.stop()); void ear.current?.stop(); }, []);

  const send = async (parts: Blob[], type: string | undefined, heard?: string) => {
    const f = new FormData();
    const file = new File(parts, "voice", { type });
    f.append("file", file);
    if (keep) { // no form is open yet: the page keeps the recording and sends it together with the alert
      keep(file);
      if (online) return { transcript: heard || null };
      f.append("language", say);
      return api.post<{ text: string | null }>("/speech", f).then((x) => ({ transcript: x.text }));
    }
    if (heard) f.append("heard", heard);
    return api.post<{ transcript: string | null }>("/intake/voice", f, token);
  };
  const why = (trouble: Trouble | null, saved: boolean) => t(trouble === "language" ? "voiceOnlyTwo" : trouble === "browser" ? "voiceChrome" : trouble === "microphone" ? "noMic" : saved && !trouble ? "voiceSaved" : "voiceNone");

  const finish = async (parts: Blob[], type?: string) => {
    setMode("send");
    const e = ear.current;
    ear.current = null;
    const got = e ? await e.stop() : { text: "", trouble: online ? cannot(say) : null };
    setLive("");
    try {
      const res = parts.length ? await send(parts, type, got.text) : { transcript: got.text || null };
      const text = res.transcript ?? (got.text || null);
      setNote(text ? t("voiceText") : why(got.trouble, parts.length > 0));
      onText(text);
    } catch (x) {
      // the words are more important than the recording: keep them even if the recording could not be sent
      setNote(got.text ? t("voiceText") : message(x));
      if (got.text) onText(got.text);
    }
    setMode("idle");
  };

  const toggle = async () => {
    if (mode === "rec") return rec.current?.state === "recording" ? rec.current.stop() : void finish([]);
    setNote("");
    setLive("");
    setSecs(0);
    const listen = online && !cannot(say);
    if (!(listen && PHONE)) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const type = ["audio/webm", "audio/mp4", "audio/ogg"].find((m) => MediaRecorder.isTypeSupported(m));
        const r = new MediaRecorder(stream, { mimeType: type, audioBitsPerSecond: 32000 });
        const parts: Blob[] = [];
        r.ondataavailable = (e) => parts.push(e.data);
        r.onstop = () => { stream.getTracks().forEach((x) => x.stop()); void finish(parts, type); };
        rec.current = r;
        r.start();
      } catch {
        return setNote(t("noMic"));
      }
    } else rec.current = null;
    if (listen) ear.current = hear(say, setLive, () => { if (PHONE && ear.current) void finish([]); });
    setMode("rec");
  };
  const Icon = mode === "rec" ? Square : Mic;
  return (
    <div className={clsx(small && "contents")}>
      {online && !small && (
        <div role="radiogroup" aria-label={t("iSpeak")} className="mb-2 flex flex-wrap items-center gap-2"><span className="text-[17px] font-medium">{t("iSpeak")}:</span>
          {VOICE_LANGS.map(([k, name]) => <button key={k} type="button" role="radio" aria-checked={say === k} disabled={mode !== "idle"} onClick={() => setSay(k)} lang={k} className={clsx("rounded-full border-2 px-3.5 py-1 text-[17px] font-semibold disabled:opacity-60", say === k ? "border-indigo-900 bg-indigo-900 text-white" : "border-indigo-200 bg-white text-indigo-900 hover:bg-indigo-50")}>{name}</button>)}
        </div>
      )}
      <button type="button" onClick={() => void toggle()} disabled={mode === "send"} className={clsx(small ? "flex shrink-0 items-center gap-2 rounded-lg border-2 px-4 text-[18px] font-semibold" : clsx(BIG, "justify-center py-5 text-[22px]"), mode === "rec" ? "border-madder-700 bg-madder-700 text-white" : "border-madder-700 text-madder-800 hover:bg-madder-50 disabled:opacity-60")}>
        <Icon aria-hidden fill={mode === "rec" ? "currentColor" : "none"} size={small ? 22 : 28} />{mode === "rec" ? <>{t("stop")} <span className="num">{Math.floor(secs / 60)}:{String(secs % 60).padStart(2, "0")}</span></> : t("speak")}
      </button>
      {!small && mode === "idle" && !note && <p className="mt-1.5 text-center text-[16px] text-soft">{t("speakHint")}{online && <> {t("voiceGoogle")}</>}</p>}
      {live && <p dir="auto" aria-live="polite" className="mt-2 rounded-lg border-2 border-indigo-200 bg-white px-4 py-2 text-[19px]">{live}</p>}
      {(mode === "send" || note) && <p role="status" className={clsx("mt-2 rounded-lg bg-indigo-50 px-4 py-2 text-[17px]", small && "order-last w-full")}>{mode === "send" ? t("writingDown") : note}</p>}
    </div>
  );
}

/** Shrinks photos on the phone: less data to send, and location tags inside the photo are dropped. */
export async function shrink(file: File): Promise<File> {
  if (!file.type.startsWith("image/")) return file;
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const f = Math.min(1, 2400 / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * f);
    c.height = Math.round(bmp.height * f);
    c.getContext("2d")!.drawImage(bmp, 0, 0, c.width, c.height);
    const blob = await new Promise<Blob | null>((r) => c.toBlob(r, "image/jpeg", 0.9));
    return blob ? new File([blob], "photo.jpg", { type: "image/jpeg" }) : file;
  } catch {
    return file;
  }
}
