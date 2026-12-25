import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LawyerChoice } from "./LawyerChoice";
import clsx from "clsx";
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api } from "../lib/api";
import { ago, moment } from "../lib/format";
import type { Review } from "../lib/types";
import { useMe } from "../Staff";
import { Badge, Button, Empty, Field, FormDialog, Loading, Problem } from "../ui/kit";

export function DecideButtons({ r, onDone }: { r: Review; onDone: () => void }) {
  const { can } = useMe();
  if (r.type === "EXTERNAL_SUBMISSION") return can("referral.read_all") ? <Link className="text-indigo-700 underline" to={`/legal/referrals/${r.context.referral_id}`}>Decide in the legal dashboard</Link> : <span className="text-soft">Decided by the legal coordinator</span>;
  if (!can("review.decide")) return <span className="text-soft">Waiting for a supervisor</span>;
  if (r.type === "CASE_APPROVAL") return <VerifyCase r={r} onDone={onDone} />;
  const send = (decision: string) => async (f: FormData) => {
    await api.post(`/reviews/${r.id}/decide`, { decision, comment: f.get("comment") });
    toast.success("Your decision is recorded.");
    onDone();
  };
  const words = { URGENT_SAFETY: ["Safety action taken", "Record what was done and whether the worker is safe."], QUALITY_CHECK: ["Mark as checked", "Say what you checked or corrected."] }[r.type] ?? ["Approve", ""];
  return (
    <div className="flex flex-wrap gap-2">
      <FormDialog trigger={<Button look="solid" small>{words[0]}</Button>} title={words[0]} note={words[1]} submit={words[0]} onSubmit={send("APPROVED")}><Field label="Comment">{(id) => <textarea id={id} name="comment" className="field" rows={3} required minLength={3} autoFocus />}</Field></FormDialog>
    </div>
  );
}

/** The human check. All points must be ticked, and in the same step the person chooses the lawyer who gets the verified case. */
function VerifyCase({ r, onDone }: { r: Review; onDone: () => void }) {
  const checks = useQuery({ queryKey: ["case-checks"], queryFn: () => api.get<{ code: string; label: string }[]>("/case-checks"), staleTime: Infinity });
  const send = (decision: string) => async (f: FormData) => {
    const lawyer = f.get("lawyer");
    await api.post(`/reviews/${r.id}/decide`, { decision, comment: f.get("comment"), checked: f.getAll("check"), lawyer_id: lawyer || null });
    toast.success(decision !== "APPROVED" ? "Sent back for more work." : lawyer ? "Verified. The case is on its way to the lawyer." : "Verified. Choose a lawyer when you are ready.");
    onDone();
    setTimeout(onDone, 1500); // the workflow needs a moment to finish in the background
  };
  return (
    <div className="flex flex-wrap gap-2">
      <FormDialog wide trigger={<Button look="solid" small>Verify the case</Button>} title={`Verify case ${r.reference}`} note="Tick what you have really done. Verifying means the case may move on. It does not mean every claim is proven." submit="Verify and continue" onSubmit={send("APPROVED")}>
        <fieldset className="mb-4 border-y border-line">{checks.data?.map((c) => <label key={c.code} className="flex gap-2 border-t border-line py-2 first:border-0"><input type="checkbox" name="check" value={c.code} required className="mt-1 size-4" />{c.label}</label>)}</fieldset>
        <LawyerChoice caseId={r.case_id} />
        <Field label="Your comment">{(id) => <textarea id={id} name="comment" className="field" rows={2} required minLength={5} />}</Field>
      </FormDialog>
      <FormDialog trigger={<Button small>Needs more work</Button>} title="Send back for more work" note="The complaint stays open. Say what is missing." submit="Send back" onSubmit={send("CHANGES_REQUESTED")}><Field label="What is needed">{(id) => <textarea id={id} name="comment" className="field" rows={3} required minLength={3} autoFocus />}</Field></FormDialog>
    </div>
  );
}

export default function Reviews() {
  const cache = useQueryClient();
  const [status, setStatus] = useState("PENDING");
  const q = useQuery({ queryKey: ["reviews", status], queryFn: () => api.get<Review[]>(`/reviews?status=${status}`) });
  return (
    <>
      <h1 className="text-[26px] font-semibold">To decide</h1>
      <p className="mb-4 max-w-[70ch] text-soft">The agents prepare. People decide. Nothing on this page happens until someone here approves it.</p>
      <div className="mb-4 flex gap-1" role="group" aria-label="Show">{[["PENDING", "Waiting"], ["APPROVED", "Approved"], ["CHANGES_REQUESTED", "Sent back"]].map(([k, l]) => <button key={k} type="button" aria-pressed={status === k} onClick={() => setStatus(k)} className={clsx("rounded px-3 py-1.5 font-medium", status === k ? "bg-indigo-900 text-white" : "bg-mist hover:bg-indigo-100")}>{l}</button>)}</div>
      {q.isLoading ? <Loading /> : q.error ? <Problem error={q.error} /> : !q.data?.length ? <Empty>{status === "PENDING" ? "Nothing is waiting for a decision." : "Nothing here yet."}</Empty> : (
        <ul className="border-y border-line">
          {q.data.map((r) => (
            <li key={r.id} className={clsx("grid gap-3 border-b border-line px-3 py-4 last:border-0 md:grid-cols-[1fr_auto] md:items-center", r.type === "URGENT_SAFETY" && status === "PENDING" && "border-s-4 border-s-madder-700 bg-madder-50")}>
              <div>
                <div className="flex flex-wrap items-center gap-2"><Link to={`/ops/cases/${r.case_id}`} className="num font-semibold text-indigo-900 underline underline-offset-2">{r.reference}</Link><Badge code={r.priority} /><span className="font-semibold">{r.title}</span></div>
                <p className="max-w-[80ch]">{r.reason}</p>
                <p className="text-[14px] text-soft">Asked by {r.requested_by}, {ago(r.created_at)}{r.decided_by && `. Decided by ${r.decided_by.name}, ${moment(r.decided_at)}: “${r.comment}”`}</p>
              </div>
              {status === "PENDING" && <DecideButtons r={r} onDone={() => cache.invalidateQueries()} />}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
