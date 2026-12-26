import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Download, Lock, LockOpen, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { ApiError } from "../lib/api";
import { api } from "../lib/api";
import { moment } from "../lib/format";
import { Button, Field, FormDialog, Loading, Notice, Problem, Section } from "../ui/kit";

interface State {
  lock: { on: boolean; since: string | null; by: string | null; reason: string | null }; can_control: boolean; password_needed: boolean; blocked_now: number; stopped_today: number; kinds: { label: string; count: number }[]; recent: { at: string; label: string; source: string }[];
  facts: { encrypted_fields: number; history_intact: boolean; private_link: boolean };
}

export default function Protection() {
  const cache = useQueryClient();
  const q = useQuery({ queryKey: ["protection"], queryFn: () => api.get<State>("/admin/protection"), refetchInterval: 30_000 });
  const [saved, setSaved] = useState<string | null>(null);
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const d = q.data;
  const again = () => cache.invalidateQueries();
  const password = d.password_needed ? <Field label="Your password">{(i) => <input id={i} name="password" type="password" autoComplete="current-password" className="field" required />}</Field> : null;
  const backup = async (f: FormData) => {
    const parts: string[] = [];
    for (let i = 0, n = 1; i < n; i++) {
      const r = await fetch("/api/admin/protection/backup", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-Azad-Ledger": "1" }, body: JSON.stringify({ part: i, password: f.get("password") }) });
      if (!r.ok) throw new ApiError(r.status, (await r.json().catch(() => null))?.detail ?? "The backup did not work. Please try again.");
      n = Number(r.headers.get("X-Parts"));
      parts.push(await r.text());
      setSaved(`${i + 1} of ${n}`);
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(parts, { type: "text/plain" }));
    a.download = `azad-ledger-locked-backup-${new Date().toISOString().slice(0, 10)}.txt`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
    setSaved(null);
    toast.success("The locked backup is in your downloads.");
  };
  const facts = [
    [d.facts.private_link ? "Without signing in, a visitor sees only the shared cases and what that visitor entered. What other people entered stays hidden." : "This copy runs on your own computer. Other devices cannot open it.", true],
    [`Names, phones, places, words, papers and notes are encrypted before they are saved (${d.facts.encrypted_fields} kinds of fields). A stolen database cannot be read without the key.`, true],
    ["An address that guesses passwords or secret codes, or sends attack text, is shut out for half an hour. Asking for help stays open for everybody.", true],
    [d.facts.history_intact ? "The history of changes is complete. Nobody has altered it." : "The history of changes was altered. Lock the system and look into it.", d.facts.history_intact],
  ] as const;
  return (
    <>
      <h1 className="text-[28px] font-semibold leading-tight">Protection</h1>
      <p className="mb-5 text-[16px] text-soft">What keeps the families' information safe, and what to do if somebody attacks.</p>
      {d.lock.on && <Notice tone="bad"><strong className="text-[18px]">The emergency lock is on{d.lock.since && ` since ${moment(d.lock.since)}`}.</strong> {d.lock.by === "Automatic" ? "The system locked itself." : `Locked by ${d.lock.by}.`} {d.lock.reason} No real case can be opened by anybody. Families can still send complaints and safety alerts.</Notice>}
      <div className="mb-8 grid grid-cols-2 gap-3 sm:max-w-xl">
        {([[d.stopped_today, "Suspicious requests in 24 hours"], [d.blocked_now, "Addresses blocked now"]] as const).map(([n, t]) => <div key={t} className="rounded-xl border-2 border-indigo-900 p-4"><div className="num text-[40px] font-semibold leading-none text-indigo-900">{n}</div><div className="mt-2 text-[17px] font-semibold">{t}</div></div>)}
      </div>
      <div className="grid gap-8 lg:grid-cols-2">
        <Section title="Always working"><ul>{facts.map(([x, ok]) => <li key={x} className="flex gap-2.5 border-t border-line py-2.5 text-[16px]"><Check size={20} aria-hidden className={ok ? "mt-0.5 shrink-0 text-neem-600" : "mt-0.5 shrink-0 text-madder-700"} />{x}</li>)}</ul></Section>
        <Section title="If somebody attacks">
          {!d.can_control && <Notice><Lock size={16} aria-hidden className="inline" /> Only the owner can use these two buttons. <Link to="/staff/owner" className="font-semibold text-indigo-700 underline">Sign in as the owner</Link></Notice>}
          <h3 className="mt-1 text-[17px] font-semibold">Emergency lock</h3>
          <p className="mb-2 text-soft">Ends every sign-in and closes every real case for everybody, until you open it again with your password. A wide attack switches it on by itself.</p>
          {d.lock.on ? (
            <FormDialog trigger={<Button look="solid" disabled={!d.can_control}><LockOpen size={17} aria-hidden />Open again</Button>} title="Open the system again" note="Do this only when you know that the attack is over." submit="Open again" onSubmit={async (f) => { await api.post("/admin/protection/unlock", { password: f.get("password") }); toast.success("The system is open again."); await again(); }}>{password}</FormDialog>
          ) : (
            <FormDialog trigger={<Button look="danger" disabled={!d.can_control}><Lock size={17} aria-hidden />Lock everything now</Button>} title="Lock everything now" note="You will be signed out too. Sign in again to open it." submit="Lock now" look="danger" onSubmit={async (f) => { await api.post("/admin/protection/lock", { reason: f.get("reason") }); toast.success("Locked."); await again(); }}><Field label="Why?">{(i) => <input id={i} name="reason" className="field" required minLength={3} maxLength={300} />}</Field></FormDialog>
          )}
          <h3 className="mt-6 text-[17px] font-semibold">Locked backup</h3>
          <p className="mb-2 text-soft">A copy of everything, encrypted. If an attacker deletes or changes the cases, they can be put back from it. Save one every week, and keep it away from KEEP_PRIVATE.json: the two together open it.</p>
          <FormDialog trigger={<Button disabled={!d.can_control}><Download size={17} aria-hidden />Download a locked backup</Button>} title="Download a locked backup" note={saved ? `Part ${saved}` : "This can take a minute."} submit="Download" onSubmit={backup}>{password}</FormDialog>
        </Section>
      </div>
      {d.kinds.length > 0 && <Section title="What was stopped today" className="mt-8"><ul className="max-w-xl">{d.kinds.map((k) => <li key={k.label} className="flex justify-between border-t border-line py-1.5"><span>{k.label}</span><span className="num">{k.count}</span></li>)}</ul>{d.recent.length > 0 && <details className="mt-2"><summary className="cursor-pointer text-indigo-700">Show the last ones</summary><ul>{d.recent.map((r, i) => <li key={i} className="border-t border-line py-1">{moment(r.at)}: {r.label} <span className="num text-soft">(address {r.source})</span></li>)}</ul></details>}</Section>}
      <p className="mt-8 flex max-w-2xl gap-2 text-soft"><ShieldCheck size={20} aria-hidden className="shrink-0" />No system in the world is impossible to break into. These steps make it hard, keep the information unreadable, and let you act fast.</p>
    </>
  );
}
