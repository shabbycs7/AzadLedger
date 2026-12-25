import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { api, qs } from "../lib/api";
import type { Provision } from "../lib/types";
import { useMe } from "../Staff";
import { Button, Field, FormDialog, Loading, Notice, problem, Problem, Section } from "../ui/kit";
import { ProvisionList } from "../ui/reports";

interface Answer { answered: boolean; answer: string; sources: Provision[]; not_citable: Provision[]; needs_checking?: string[]; notice: string; method: string }

export default function Knowledge() {
  const { can } = useMe();
  const cache = useQueryClient();
  const [act, setAct] = useState("");
  const [ans, setAns] = useState<(Answer & { q: string }) | null>(null);
  const [busy, setBusy] = useState(false);
  const kb = useQuery({ queryKey: ["kb", act], queryFn: () => api.get<{ items: Provision[]; acts: { code: string; name: string; count: number }[] }>(`/kb${qs({ act })}`) });
  const ask = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = String(new FormData(e.currentTarget).get("q")).trim();
    if (!q) return;
    setBusy(true);
    try {
      setAns({ ...(await api.post<Answer>("/kb/ask", { question: q })), q });
    } catch (x) {
      problem(x);
    }
    setBusy(false);
  };
  return (
    <>
      <h1 className="text-[26px] font-semibold">Legal knowledge</h1>
      <p className="mb-4 max-w-[75ch] text-soft">Answers come only from the records below, with their source. If nothing fits, the system says so.</p>
      <form onSubmit={ask} className="mb-2 flex max-w-3xl gap-2"><input name="q" className="field text-[17px]" placeholder="Ask about the law, in English or Urdu" aria-label="Your question" /><Button look="solid" type="submit" busy={busy}>Ask</Button></form>
      <p className="mb-6 text-soft">For example: Does a worker have to repay peshgi? Who can file a complaint about child labour?</p>
      {ans && (
        <Section title={ans.q}>
          {ans.answered ? <><ProvisionList items={ans.sources} />{ans.method !== "retrieval" && <Notice><p className="whitespace-pre-wrap">{ans.answer}</p></Notice>}</> : <Notice tone="warn">{ans.answer}</Notice>}
          {ans.not_citable.map((x) => <Notice key={x.id} tone="bad"><strong>{x.act_name}</strong><p>{x.status_note}</p></Notice>)}
          <p className="text-soft">{ans.notice}</p>
        </Section>
      )}
      <Section title="All records" action={<select aria-label="Law" className="field w-auto max-w-[70vw]" value={act} onChange={(e) => setAct(e.target.value)}><option value="">All laws and procedures</option>{kb.data?.acts.map((a) => <option key={a.code} value={a.code}>{a.name} ({a.count})</option>)}</select>}>
        {!kb.data ? kb.error ? <Problem error={kb.error} /> : <Loading /> : <ProvisionList items={kb.data.items} />}
      </Section>
      {can("kb.manage") && kb.data && (
        <FormDialog trigger={<Button>Record a source check</Button>} title="Record a source check" note="Use this after comparing a record with the official document." submit="Save check" onSubmit={async (f) => { await api.post(`/kb/${f.get("id")}/check`, { status: f.get("s"), note: f.get("n") }); toast.success("Check recorded."); await cache.invalidateQueries({ queryKey: ["kb"] }); }}>
          <Field label="Record">{(i) => <select id={i} name="id" className="field">{kb.data!.items.map((x) => <option key={x.id} value={x.id}>{x.citation}</option>)}</select>}</Field>
          <Field label="Result">{(i) => <select id={i} name="s" className="field"><option value="CHECKED_OFFICIAL_SOURCE">Matches the official source</option><option value="SECONDARY_SOURCE_ONLY">Still needs checking</option><option value="NOT_CITABLE">Do not cite</option></select>}</Field>
          <Field label="What you compared it with">{(i) => <textarea id={i} name="n" className="field" rows={3} required minLength={10} />}</Field>
        </FormDialog>
      )}
    </>
  );
}
