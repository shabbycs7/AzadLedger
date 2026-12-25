import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, qs } from "../lib/api";
import { day, words } from "../lib/format";
import type { CaseRow } from "../lib/types";
import { Badge, Button, Empty, Loading, Problem } from "../ui/kit";

const DISTRICTS = ["Badin", "Dadu", "Ghotki", "Hyderabad", "Jacobabad", "Jamshoro", "Karachi", "Kashmore", "Khairpur", "Larkana", "Matiari", "Mirpur Khas", "Naushahro Feroze", "Qambar Shahdadkot", "Sanghar", "Shaheed Benazirabad", "Shikarpur", "Sujawal", "Sukkur", "Tando Allahyar", "Tando Muhammad Khan", "Tharparkar", "Thatta", "Umerkot"];
const STATUSES = ["SUBMITTED", "AI_PROCESSING", "AWAITING_HUMAN_REVIEW", "UNDER_INVESTIGATION", "APPROVED_FOR_LEGAL_REFERRAL", "REFERRED_TO_LEGAL", "IN_REHABILITATION", "CLOSED"];

export default function Cases() {
  const [p, setP] = useSearchParams();
  const go = useNavigate();
  const [q, setQ] = useState(p.get("q") ?? "");
  const get = (k: string) => p.get(k) ?? "";
  const set = (k: string, v: string) => {
    const n = new URLSearchParams(p);
    if (v) n.set(k, v);
    else n.delete(k);
    if (k !== "page") n.delete("page");
    setP(n, { replace: true });
  };
  const params = Object.fromEntries(["q", "status", "priority", "district", "work_type", "assigned", "sort", "page"].map((k) => [k, get(k)]));
  const list = useQuery({ queryKey: ["cases", params], queryFn: () => api.get<{ total: number; page: number; size: number; items: CaseRow[] }>(`/cases${qs(params)}`), placeholderData: keepPreviousData });
  const pick = (k: string, label: string, options: string[], show: (s: string) => string = words) => (
    <select aria-label={label} className="field w-auto" value={get(k)} onChange={(e) => set(k, e.target.value)}><option value="">{label}</option>{options.map((o) => <option key={o} value={o}>{show(o)}</option>)}</select>
  );
  const filtered = ["q", "status", "priority", "district", "work_type", "assigned"].some((k) => get(k));
  return (
    <>
      <h1 className="mb-4 text-[26px] font-semibold">Cases {list.data && <span className="num font-normal text-soft">{list.data.total}</span>}</h1>
      <div className="mb-4 flex flex-wrap gap-2">
        <form onSubmit={(e) => { e.preventDefault(); set("q", q.trim()); }} className="relative min-w-[220px] flex-1"><Search size={17} aria-hidden className="absolute start-2.5 top-3 text-soft" /><input className="field ps-9" placeholder="Case number, Azad Ledger Agent number, alias or district" aria-label="Search cases" value={q} onChange={(e) => setQ(e.target.value)} onBlur={() => set("q", q.trim())} /></form>
        {pick("status", "Any status", STATUSES)}
        {pick("priority", "Any priority", ["CRITICAL", "HIGH", "MEDIUM", "ROUTINE"])}
        {pick("district", "Any district", DISTRICTS, (s) => s)}
        {pick("work_type", "Any work", ["BRICK_KILN", "FARM", "FACTORY", "HOUSE", "FISHING", "OTHER"])}
        {pick("assigned", "Anyone", ["me", "nobody"], (s) => (s === "me" ? "Assigned to me" : "Not assigned"))}
        <select aria-label="Sort" className="field w-auto" value={get("sort") || "newest"} onChange={(e) => set("sort", e.target.value)}><option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="updated">Last changed</option><option value="priority">Highest priority</option></select>
        {filtered && <Button look="quiet" onClick={() => { setQ(""); setP({}); }}>Clear filters</Button>}
      </div>
      {list.isLoading ? <Loading /> : list.error || !list.data ? <Problem error={list.error} /> : !list.data.items.length ? <Empty>{filtered ? "No cases match these filters. Clear them to see everything." : "No complaints yet. New ones appear here as soon as a worker sends one."}</Empty> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[860px] border-y-4 border-double border-indigo-900">
            <thead><tr className="border-b border-indigo-900 text-start text-[14px]">{["Case", "Worker", "Reported", "Work and district", "Priority", "Status", "Assigned to"].map((h) => <th key={h} className="px-2 py-2 text-start font-semibold">{h}</th>)}</tr></thead>
            <tbody>
              {list.data.items.map((c) => (
                <tr key={c.id} onClick={() => go(`/ops/cases/${c.id}`)} className="cursor-pointer border-b border-line align-top hover:bg-indigo-50">
                  <td className="px-2 py-2"><a href={`/ops/cases/${c.id}`} onClick={(e) => { e.preventDefault(); e.stopPropagation(); go(`/ops/cases/${c.id}`); }} className="num font-semibold text-indigo-900 underline decoration-indigo-200 underline-offset-2">{c.reference}</a>{c.immediate_danger && <div className="font-semibold text-madder-700">Says in danger now</div>}</td>
                  <td className="px-2 py-2">{c.worker.display_name}<div className="num text-[13px] text-soft">{c.worker.ledger_id}</div></td>
                  <td className="px-2 py-2">{day(c.submitted_at)}</td>
                  <td className="px-2 py-2">{words(c.work_type)}<div className="text-[13px] text-soft">{c.district ?? "District not given"}</div></td>
                  <td className="px-2 py-2"><Badge code={c.priority} /></td>
                  <td className="px-2 py-2"><Badge code={c.status} /></td>
                  <td className="px-2 py-2">{c.assigned_to?.name ?? <span className="text-soft">Nobody</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {list.data && list.data.total > list.data.size && (
        <div className="mt-3 flex items-center justify-end gap-3"><Button disabled={list.data.page <= 1} onClick={() => set("page", String(list.data!.page - 1))}>Previous</Button><span className="num">Page {list.data.page} of {Math.ceil(list.data.total / list.data.size)}</span><Button disabled={list.data.page * list.data.size >= list.data.total} onClick={() => set("page", String(list.data!.page + 1))}>Next</Button></div>
      )}
    </>
  );
}
