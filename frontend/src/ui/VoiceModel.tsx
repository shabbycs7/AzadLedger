import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useEffect } from "react";
import { api } from "../lib/api";
import { useMe } from "../Staff";
import { Badge, Button, problem, Section } from "./kit";

interface State { in_browser?: boolean; voice: boolean; voice_best: boolean; translate: boolean; running: boolean; what: string | null; done_mb: number; total_mb: number; sizes: { voice: number; translate: number }; error: string | null }

/** Fetches the models for voice to text and for English translation, with progress. No command line needed. */
export function VoiceModel() {
  const { can } = useMe();
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["voice-model"], queryFn: () => api.get<State>("/voice-model"), refetchInterval: (x) => (x.state.data?.running ? 1500 : false) });
  const v = q.data;
  const running = v?.running;
  useEffect(() => { if (running === false) void cache.invalidateQueries({ predicate: (x) => x.queryKey[0] !== "voice-model" }); }, [running, cache]);
  if (!v) return null;
  if (v.in_browser) return <Section title="Voice to text and translation" note="This is the public website. The large speech and translation models run only on the computer with the full app."><p className="max-w-[70ch] border-y border-line py-3"><strong>Voice to text is on</strong> for Urdu and English, in Google Chrome. The browser sends the sound to Google, which sends the words back. Translation into English is off here.</p></Section>;
  const pct = Math.min(100, Math.round((v.done_mb / Math.max(1, v.total_mb)) * 100));
  const get = (what: string) => void api.post(`/voice-model?what=${what}`).then(() => cache.invalidateQueries({ queryKey: ["voice-model"] })).catch(problem);
  const left = v.sizes.voice + v.sizes.translate;
  const row = (name: string, good: boolean, note: string, what: "voice" | "translate") => (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line py-2.5"><div><p className="flex items-center gap-2 font-semibold">{name} <Badge tone={good ? "good" : "warn"}>{good ? "On" : v.voice && what === "voice" ? "On, but not at its best" : "Off"}</Badge></p><p className="max-w-[60ch] text-soft">{note}</p></div>{!good && !v.running && can("admin.settings") && <Button onClick={() => get(what)}><Download size={16} aria-hidden />Download {v.sizes[what].toLocaleString("en")} MB</Button>}</div>
  );
  return (
    <Section title="Voice to text and translation" note="Both run on this computer. After one download they work without internet, and nobody's words leave this computer.">
      <div className="max-w-3xl border-b border-line">
        {row("Voice to text", v.voice_best, v.voice && !v.voice_best ? "A second model makes Urdu much more accurate and notices by itself which language is spoken." : "Lets people fill any box by speaking Urdu, Sindhi, Pashto or English.", "voice")}
        {row("Translation into English", v.translate, "Shows English under everything that is written or spoken in Urdu, Sindhi or Pashto. For non-commercial use only.", "translate")}
        {v.running && <div role="status" className="py-3"><p className="mb-1">{pct >= 99 ? "Unpacking. Almost done." : <>Downloading: <span className="num">{v.done_mb.toLocaleString("en")} of {v.total_mb.toLocaleString("en")} MB</span></>}</p><div className="h-3 rounded bg-line"><div className="h-full rounded bg-indigo-600" style={{ width: `${pct}%` }} /></div><p className="mt-1 text-soft">You can keep working. Do not close the app.</p></div>}
        {v.error && !v.running && <p role="alert" className="py-2 text-madder-800">{v.error}</p>}
        {v.sizes.voice > 0 && v.sizes.translate > 0 && !v.running && can("admin.settings") && <div className="py-3"><Button look="solid" onClick={() => get("all")}><Download size={16} aria-hidden />Download both, {left.toLocaleString("en")} MB</Button></div>}
      </div>
    </Section>
  );
}
