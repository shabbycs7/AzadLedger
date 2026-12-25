import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { FileAudio, FileText, Image as Picture, Scale, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, qs } from "../lib/api";
import { day, moment } from "../lib/format";
import { useMe } from "../Staff";
import { Badge, Button, Empty, Loading, Notice, problem, Problem } from "../ui/kit";

interface File0 { id: string; group: "PAPER" | "VOICE" | "LEGAL"; title: string; mime: string; size: number; sha256: string; at: string; case_id: string; reference: string; url: string; by: string; has_text: boolean; state?: string }
const size = (n: number) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

/** Every file exactly as it was received, from all cases, in one list. */
export default function Originals() {
  const { can } = useMe();
  const [group, setGroup] = useState("");
  const [text, setText] = useState("");
  const [check, setCheck] = useState<{ files: number; problems: File0[]; at: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const q = useQuery({ queryKey: ["originals", group, text], queryFn: () => api.get<{ items: File0[]; total: { files: number; bytes: number; cases: number; groups: Record<string, number> }; where: string }>(`/originals${qs({ group, q: text })}`), placeholderData: (x) => x });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const d = q.data;
  const run = async () => { setBusy(true); try { setCheck(await api.post("/originals/check")); } catch (e) { problem(e); } setBusy(false); };
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h1 className="text-[26px] font-semibold">Original files</h1><p className="mb-4 max-w-[80ch] text-soft">Every photo, recording and document exactly as it arrived. Reading, correcting or translating a file never changes the original. <span className="num">{d.total.files}</span> files from <span className="num">{d.total.cases}</span> cases, <span className="num">{size(d.total.bytes)}</span>. Kept in {d.where.charAt(0).toLowerCase() + d.where.slice(1)}.</p></div>
        {can("originals.check") && <Button look="solid" className="py-2" busy={busy} onClick={() => void run()}><ShieldCheck size={17} aria-hidden />Check that nothing has changed</Button>}
      </div>
      {check && (check.problems.length ? <Notice tone="bad"><strong>{check.problems.length} of {check.files} files are not as they were received.</strong><ul className="list-disc ps-5">{check.problems.map((p) => <li key={p.id}>{p.title}, case <Link className="underline" to={`/ops/cases/${p.case_id}?tab=evidence`}>{p.reference}</Link>: {p.state === "MISSING" ? "the file is missing" : "the file was changed"}</li>)}</ul></Notice> : <Notice>All {check.files} files are exactly as they were received. Checked {moment(check.at)}.</Notice>)}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <input type="search" className="field max-w-64" placeholder="Case number, type or fingerprint" aria-label="Search files" value={text} onChange={(e) => setText(e.target.value)} />
        <div className="flex flex-wrap gap-1" role="group" aria-label="Show">{([["", "All", d.total.files], ["PAPER", "Papers and photos", d.total.groups.PAPER], ["VOICE", "Recordings", d.total.groups.VOICE], ["LEGAL", "Legal documents", d.total.groups.LEGAL]] as const).map(([k, n, c]) => <button key={k} type="button" aria-pressed={group === k} onClick={() => setGroup(k)} className={clsx("rounded px-3 py-1.5", group === k ? "bg-indigo-900 font-semibold text-white" : "bg-mist hover:bg-indigo-100")}>{n} <span className="num">{c}</span></button>)}</div>
      </div>
      {!d.items.length ? <Empty>No files here.</Empty> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[820px] border-y-4 border-double border-indigo-900"><thead><tr className="border-b border-indigo-900 text-[14px]">{["File", "Case", "Received", "Size", "Fingerprint (SHA-256)", ""].map((h) => <th key={h} className="px-2 py-2 text-start font-semibold">{h}</th>)}</tr></thead><tbody>
          {d.items.map((f) => { const Icon = f.group === "VOICE" ? FileAudio : f.group === "LEGAL" ? Scale : f.mime.startsWith("image/") ? Picture : FileText; return (
            <tr key={f.id} className="border-b border-line align-top last:border-0">
              <td className="px-2 py-2"><a href={f.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 font-medium text-indigo-700 underline"><Icon size={17} aria-hidden />{f.title}</a><div className="text-[13px] text-soft">From: {f.by.toLowerCase()} {f.has_text && <Badge>Text ready</Badge>}</div></td>
              <td className="px-2 py-2"><Link to={`/ops/cases/${f.case_id}?tab=evidence`} className="num text-indigo-700 underline">{f.reference}</Link></td><td className="num whitespace-nowrap px-2 py-2">{day(f.at)}</td><td className="num whitespace-nowrap px-2 py-2">{size(f.size)}</td><td className="num break-all px-2 py-2 text-[13px] text-soft" title={f.sha256}>{f.sha256.slice(0, 24)}…</td>
              <td className="px-2 py-2">{can("case.write") && f.group !== "LEGAL" && <a href={`/api/cases/${f.case_id}/originals.zip`} className="whitespace-nowrap text-indigo-700 underline">All of this case</a>}</td>
            </tr>); })}
        </tbody></table></div>
      )}
    </>
  );
}
