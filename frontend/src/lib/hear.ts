/** Voice to text on the public link. The big speech models do not fit there, so the browser's own service listens (Chrome sends the sound to Google).
 *  On the computer that runs the full app this is not used: the models on that computer do the work and nothing leaves it. */
import { api } from "./api";
import type { Lang } from "./types";

/* eslint-disable @typescript-eslint/no-explicit-any */
const service = (): any => (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;
const CODES: Partial<Record<Lang, string[]>> = { ur: ["ur-PK", "ur-IN"], en: ["en-IN", "en-US"] };
/** On a phone only one program can use the microphone at a time, so there the words are written down but no recording is made. */
export const PHONE = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);

let asked: Promise<boolean> | null = null;
/** True when this copy of the app leaves the listening to the browser. */
export const byBrowser = (): Promise<boolean> => (asked ??= api.get<{ voice_in_browser?: boolean }>("/public/info").then((x) => Boolean(x.voice_in_browser)).catch(() => { asked = null; return false; }));

export type Trouble = "browser" | "language" | "microphone" | "nothing";
/** Why the browser cannot write down this language, or null if it can. */
export const cannot = (lang: Lang): Trouble | null => (!service() ? "browser" : !CODES[lang] ? "language" : null);

const tidy = (s: string) => s.replace(/₹\s?/g, "Rs ").replace(/\s+/g, " ").trim();
const join = (a: string, b: string) => tidy(`${a} ${b}`);

export interface Hearing { stop: () => Promise<{ text: string; trouble: Trouble | null }> }

/** Listens until stop() is called. onLive gets everything heard so far, while the person is still speaking. */
export function hear(lang: Lang, onLive: (text: string) => void, onEnd: () => void): Hearing {
  const codes = CODES[lang]!;
  let code = 0;
  let before = "";
  let now = "";
  let on = true;
  let quick = 0;
  let trouble: Trouble | null = null;
  let rec: any;
  let finished!: () => void;
  const over = new Promise<void>((r) => (finished = r));
  const start = () => {
    const began = Date.now();
    rec = new (service())();
    rec.lang = codes[code];
    rec.continuous = !PHONE;
    rec.interimResults = true;
    rec.onresult = (e: any) => {
      now = Array.from(e.results as ArrayLike<any>).map((r) => r[0].transcript).join(" ");
      onLive(join(before, now));
    };
    rec.onerror = (e: any) => {
      if (e.error === "no-speech" || e.error === "aborted") return;
      if (e.error === "language-not-supported" && code + 1 < codes.length) return void (code += 1);
      trouble = ["not-allowed", "audio-capture"].includes(e.error) ? "microphone" : e.error === "language-not-supported" ? "language" : e.error === "service-not-allowed" ? "browser" : "nothing";
      on = false;
    };
    rec.onend = () => {
      before = join(before, now);
      now = "";
      if (Date.now() - began < 500 && ++quick > 5) on = false; // it closes at once every time, so it does not work here
      if (on) return start(); // the service stops by itself after a pause; the person has not pressed stop yet
      finished();
      onEnd();
    };
    try {
      rec.start();
    } catch {
      on = false;
      trouble = "nothing";
      finished();
      onEnd();
    }
  };
  start();
  return {
    stop: async () => {
      on = false;
      try {
        rec.stop();
      } catch {
        /* already stopped */
      }
      await Promise.race([over, new Promise((r) => setTimeout(r, 4000))]);
      const text = join(before, now);
      return { text, trouble: text ? null : (trouble ?? "nothing") };
    },
  };
}
