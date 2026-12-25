import clsx from "clsx";
import { ExternalLink } from "lucide-react";
import { day, rs, words } from "../lib/format";
import type { DebtResults, Provision } from "../lib/types";
import { Badge, Section } from "./kit";

/** Worker's figures, document figures and arithmetic, side by side. No verdict. */
export function DebtReport({ r, differences }: { r: DebtResults; differences: string[] }) {
  const cols: [string, string, [string, string | null][]][] = [
    ["What the worker reports", "", [["First advance", r.worker_reported.first_advance], ["Debt claimed now", r.worker_reported.claimed_debt]]],
    ["What the records show", `${r.from_documents.rows_checked} of ${r.from_documents.rows} rows checked by a person`, [["First advance", r.from_documents.first_advance], ["Last balance written", r.from_documents.last_written_balance]]],
    ["What the entries add up to", "Exact arithmetic, no AI", [["All entries", r.calculated.balance_all_rows], ["Checked entries only", r.calculated.balance_checked_rows]]],
  ];
  return (
    <>
      <div className="mb-6 grid gap-px border-y-4 border-double border-indigo-900 bg-line md:grid-cols-3">
        {cols.map(([t, note, rows]) => <div key={t} className="bg-white p-3"><h3 className="font-semibold">{t}</h3><p className="min-h-[1.4em] text-[14px] text-soft">{note}</p>{rows.map(([l, v]) => <div key={l} className="mt-2 flex items-baseline justify-between gap-2"><span>{l}</span><span className={clsx("num font-semibold", v === null ? "text-soft" : "text-[20px]")}>{rs(v)}</span></div>)}</div>)}
      </div>
      <div className="grid gap-8 lg:grid-cols-2">
        <Section title="Differences to look into">{differences.length ? <ul>{differences.map((d) => <li key={d} className="border-t border-line py-2">{d}</li>)}</ul> : <p className="text-soft">No differences found in the figures available.</p>}</Section>
        <Section title="Not recorded">{r.missing.length ? <ul>{r.missing.map((d) => <li key={d} className="border-t border-line py-2">{d}</li>)}</ul> : <p className="text-soft">Nothing obvious is missing.</p>}</Section>
      </div>
      {r.timeline.length > 0 && (
        <Section title="Entry by entry" note={`How it is calculated: ${r.method}`}>
          <div className="overflow-x-auto"><table className="w-full min-w-[640px]"><thead><tr className="border-b border-indigo-900 text-[14px]">{["Date", "Entry", "Amount", "Adds up to", "Record says", "Gap"].map((h, i) => <th key={h} className={clsx("py-1 font-semibold", i > 1 ? "text-end" : "text-start")}>{h}</th>)}</tr></thead><tbody>
            {r.timeline.map((x, i) => { const gap = x.gap !== null && Number(x.gap) !== 0; return <tr key={i} className={clsx("border-b border-line", gap && "bg-haldi-100/50")}><td className="num py-1.5">{x.date ? day(x.date) : "No date"}</td><td className="py-1.5"><bdi>{x.kind === "STATED_BALANCE" ? "Balance written in the record" : x.label.toLowerCase().startsWith(words(x.kind).toLowerCase()) ? x.label : `${words(x.kind)}: ${x.label}`}</bdi>{!x.checked && <span className="text-[13px] text-soft"> (not checked)</span>}</td><td className="num py-1.5 text-end">{x.kind === "STATED_BALANCE" ? "" : rs(x.amount)}</td><td className="num py-1.5 text-end">{rs(x.calculated)}</td><td className="num py-1.5 text-end">{x.stated === null ? "" : rs(x.stated)}</td><td className="num py-1.5 text-end font-semibold">{gap ? rs(x.gap) : ""}</td></tr>; })}
          </tbody></table></div>
        </Section>
      )}
      <p className="mb-8 text-soft">{r.notice}{r.provisional && " Some figures have not been checked by a person yet."}</p>
    </>
  );
}

const KB: Record<string, [string, "good" | "warn" | "bad"]> = { CHECKED_OFFICIAL_SOURCE: ["Summarised from official source", "good"], SECONDARY_SOURCE_ONLY: ["Compare with official text", "warn"], NOT_CITABLE: ["Do not cite", "bad"] };
export function ProvisionList({ items }: { items: Provision[] }) {
  return (
    <>
      {[...new Set(items.map((p) => p.act_name))].map((act) => (
        <div key={act} className="mb-5">
          <h3 className="border-b-2 border-ink pb-1 font-semibold">{act}</h3>
          <ul>{items.filter((p) => p.act_name === act).map((p) => <Item key={p.id} p={p} />)}</ul>
        </div>
      ))}
    </>
  );
}

function Item({ p }: { p: Provision }) {
  return (
        <li className="border-b border-line py-2.5">
          <div className="flex flex-wrap items-baseline justify-between gap-2"><h4 className="font-semibold">{p.section.charAt(0).toUpperCase() + p.section.slice(1)}: {p.heading}</h4><Badge tone={KB[p.status][1]}>{KB[p.status][0]}</Badge></div>
          <p className="mt-1 max-w-[80ch]">{p.summary}</p>
          {p.why.length > 0 && <p className="mt-1 text-[14px]">Why it is listed: {p.why.join("; ").toLowerCase()}.</p>}
          {p.exact_text && <details className="mt-1"><summary className="cursor-pointer text-indigo-700">Official wording</summary><blockquote className="doc mt-1 whitespace-pre-wrap border-s-4 border-indigo-900 ps-3">{p.exact_text}</blockquote></details>}
          <details className="mt-1 text-[14px]"><summary className="cursor-pointer text-indigo-700">Source details</summary>
            <dl className="mt-1 grid gap-x-3 sm:grid-cols-[150px_1fr]">{([["Issued by", p.issuing_authority], ["Applies in", p.jurisdiction], ["In force from", p.effective_date ? day(p.effective_date) : "not established"], ["Version", p.document_version], ["Amendments", p.amendment_history], ["Last checked", day(p.last_verified_on)], ["Wording", p.text_status === "OFFICIAL_TEXT_IMPORTED" ? `Official text, copied ${day(p.retrieved_at)}` : "Plain-language summary, not the wording of the law"], ["Note", p.status_note]] as const).map(([k, v]) => v && <div key={k} className="contents"><dt className="text-soft">{k}</dt><dd>{v}</dd></div>)}</dl>
            {[p.source_url, ...p.alt_source_urls].map((u) => <a key={u} href={u} target="_blank" rel="noreferrer noopener" className="me-3 inline-flex items-center gap-1 break-all text-indigo-700 underline"><ExternalLink size={13} aria-hidden />{new URL(u).hostname}</a>)}
          </details>
        </li>
  );
}
