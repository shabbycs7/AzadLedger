import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { useState } from "react";
import { api } from "../lib/api";
import { useMe } from "../Staff";
import { Badge } from "../ui/kit";

export interface Match { id: string; name: string; why: string[]; take_care: string[]; can_choose: boolean; areas: string[]; years: number | null; licence_no: string | null; checked_by: string | null }

/** Lawyers whose licence was checked by a person, best fit first. A person always makes the choice. */
export function LawyerChoice({ caseId, required }: { caseId: string; required?: boolean }) {
  const { can } = useMe();
  const [sel, setSel] = useState("");
  const q = useQuery({ queryKey: ["matches", caseId], queryFn: () => api.get<Match[]>(`/cases/${caseId}/lawyer-matches`), enabled: can("referral.create") });
  if (!q.data) return null;
  return (
    <fieldset className="mb-4">
      <legend className="mb-1 font-medium">Which lawyer gets the case?</legend>
      <div className="max-h-72 overflow-y-auto rounded border border-line">
        {!required && <label className="flex items-center gap-2 border-b border-line px-3 py-2"><input type="radio" name="lawyer" value="" checked={sel === ""} onChange={() => setSel("")} />Decide later</label>}
        {q.data.map((m, n) => (
          <label key={m.id} className={clsx("flex gap-2 border-b border-line px-3 py-2 last:border-0", sel === m.id && "bg-indigo-50", !m.can_choose && "opacity-60")}>
            <input type="radio" name="lawyer" value={m.id} checked={sel === m.id} onChange={() => setSel(m.id)} disabled={!m.can_choose} required={required} className="mt-1" />
            <span><span className="font-semibold">{m.name}</span> {n === 0 && m.can_choose && <Badge tone="good">Best fit</Badge>}<span className="block">{m.why.join(". ")}{m.why.length > 0 && "."}</span>{m.take_care.length > 0 && <span className="block text-haldi-800">{m.take_care.join(". ")}</span>}{m.checked_by && <span className="block text-[13px] text-soft">Licence {m.licence_no}, checked by {m.checked_by}</span>}</span>
          </label>
        ))}
        {!q.data.length && <p className="px-3 py-2 text-soft">No approved lawyer yet. An administrator can approve applications.</p>}
      </div>
      <p className="mt-1 text-[13px] text-soft">The case goes to a lawyer only if the worker has agreed.</p>
    </fieldset>
  );
}
