import * as Dialog from "@radix-ui/react-dialog";
import * as RTabs from "@radix-ui/react-tabs";
import clsx from "clsx";
import { AlertTriangle, Check, CircleDashed, CircleHelp, Clock, Flame, Scale, X } from "lucide-react";
import { type ButtonHTMLAttributes, type FormEvent, type ReactNode, useEffect, useId, useState } from "react";
import { toast } from "sonner";
import { ApiError } from "../lib/api";
import { words } from "../lib/format";
import { English, langOf } from "./English";
import { Mic } from "./Voice";

type Tone = "neutral" | "info" | "good" | "warn" | "bad";
const TONE: Record<Tone, string> = {
  neutral: "bg-mist text-ink", info: "bg-indigo-100 text-indigo-900", good: "bg-neem-100 text-neem-800", warn: "bg-haldi-100 text-haldi-800", bad: "bg-madder-100 text-madder-800",
};
const STATUS_TONE: Record<string, Tone> = {
  CRITICAL: "bad", HIGH: "warn", OVERDUE: "bad", ESCALATION_RECOMMENDED: "bad", CONFLICTING: "warn", DISPROVED: "neutral", SUPPORTED: "good", PARTIALLY_SUPPORTED: "info", UNVERIFIED: "neutral",
  AWAITING_HUMAN_REVIEW: "warn", APPROVED_FOR_LEGAL_REFERRAL: "info", REFERRED_TO_LEGAL: "info", IN_REHABILITATION: "good", UNDER_INVESTIGATION: "info", NEW_REFERRAL: "warn", AWAITING_LAWYER_ACKNOWLEDGEMENT: "warn", ADDITIONAL_INFORMATION_REQUIRED: "warn",
  UNDER_LEGAL_REVIEW: "info", DRAFTING_IN_PROGRESS: "info", READY_FOR_HUMAN_APPROVAL: "warn", FOLLOW_UP_REQUIRED: "warn", REASSIGNED: "info", COURT_PROCEEDINGS: "info", SUBMITTED_TO_COMPETENT_AUTHORITY: "good", RESOLVED: "good",
  DONE: "good", IN_PROGRESS: "info", WAITING_ON_SERVICE: "warn", APPROVED: "good", DRAFT: "neutral", CONFIRMED_SUBMITTED: "good", APPROVED_FOR_SUBMISSION: "info", PROPOSED: "warn", FAILED: "bad", SUCCEEDED: "good", NEEDS_MANUAL_READING: "warn",
  CONFIRMED: "good", CORRECTED: "good", UNREVIEWED: "warn", REJECTED: "neutral", OPEN: "warn", CLARIFIED: "good", CORROBORATED: "good", HUMAN_CONFIRMED: "good", DOCUMENT_SUPPORTED: "info", DISPUTED: "warn", RECOMMENDED: "bad", ACTIONED: "good",
};
const ICON: Record<string, typeof Check> = { CRITICAL: Flame, HIGH: AlertTriangle, OVERDUE: Clock, ESCALATION_RECOMMENDED: AlertTriangle, CONFLICTING: Scale, SUPPORTED: Check, UNVERIFIED: CircleHelp, PARTIALLY_SUPPORTED: CircleDashed, DISPROVED: X };

export function Badge({ code, tone, children }: { code?: string | null; tone?: Tone; children?: ReactNode }) {
  const Icon = code ? ICON[code] : undefined;
  return (
    <span className={clsx("inline-flex items-center gap-1 whitespace-nowrap rounded-[3px] px-1.5 py-0.5 text-[13px] font-medium leading-tight", TONE[tone ?? STATUS_TONE[code ?? ""] ?? "neutral"])}>
      {Icon && <Icon size={13} aria-hidden />}
      {children ?? words(code)}
    </span>
  );
}

const BTN = { solid: "bg-indigo-900 text-white hover:bg-indigo-700 border-transparent", line: "bg-white text-indigo-900 border-indigo-900/40 hover:bg-indigo-50", quiet: "bg-transparent text-indigo-700 border-transparent hover:bg-indigo-100", danger: "bg-madder-700 text-white hover:bg-madder-800 border-transparent" };
export function Button({ look = "line", small, busy, className, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { look?: keyof typeof BTN; small?: boolean; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={rest.disabled || busy} className={clsx("inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded border font-medium disabled:opacity-50", small ? "px-2 py-1 text-[13px]" : "px-3 py-1.5", BTN[look], className)}>
      {busy ? "Working…" : children}
    </button>
  );
}

type Input = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;
/** What is wrong with a box, in plain words. The browser decides, from required, min, max, minlength, type and pattern. */
function wrongWith(el: Input): string {
  const v = el.validity;
  const i = el as HTMLInputElement;
  if (v.valueMissing) return i.type === "checkbox" ? "Please tick this." : el.tagName === "SELECT" ? "Please choose one." : "Please fill this in.";
  if (v.badInput) return i.type === "date" ? "Please write a full date." : "Please write a number.";
  if (v.rangeUnderflow) return `This must be ${i.min} or more.`;
  if (v.rangeOverflow) return `This must be ${i.max} or less.`;
  if (v.tooShort) return `Please write at least ${i.minLength} letters.`;
  if (v.typeMismatch) return i.type === "email" ? "Please write a full email address, for example name@example.org." : "Please check this.";
  return v.patternMismatch ? i.title || "Please check this." : v.stepMismatch ? "Please write a whole number." : "Please check this.";
}

/** One box with its name, a red star if it must be filled in, and what is wrong with it. A form with something missing cannot be sent. */
export function Field({ label, hint, star, children }: { label: string; hint?: string; star?: boolean; children: (id: string) => ReactNode }) {
  const id = useId();
  const [needed, setNeeded] = useState(false);
  const [bad, setBad] = useState("");
  useEffect(() => { setNeeded(Boolean((document.getElementById(id) as HTMLInputElement | null)?.required)); });
  const check = (e: { target: EventTarget }) => { const el = e.target as Input; if (bad) setBad(el.validity.valid ? "" : wrongWith(el)); };
  return (
    <div className="mb-3" onInvalidCapture={(e) => {
      const el = e.target as Input;
      e.preventDefault();
      setBad(wrongWith(el));
      if (el.form?.querySelector(":invalid:not(fieldset)") === el) el.focus();
    }} onInput={check} onChange={check}>
      <div className="mb-1 flex flex-wrap items-center justify-between gap-x-3 gap-y-1"><label htmlFor={id} className="font-medium">{label}{(needed || star) && <span className="ms-0.5 text-madder-700">*<span className="sr-only"> needed</span></span>}</label><Mic id={id} label={label} /></div>
      {children(id)}
      {bad && <p role="alert" className="mt-1 text-[14px] font-medium text-madder-800">{bad}</p>}
      {hint && <p className="mt-1 text-[13px] text-soft">{hint}</p>}
    </div>
  );
}

export const problem = (e: unknown) => toast.error(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");

/** Dialog with a form. `onSubmit` returns a promise; the dialog closes only when it succeeds. */
export function FormDialog({ trigger, title, note, submit, look = "solid", wide, onSubmit, children }: { trigger: ReactNode; title: string; note?: ReactNode; submit: string; look?: keyof typeof BTN; wide?: boolean; onSubmit: (f: FormData) => Promise<unknown>; children?: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const go = async (ev: FormEvent<HTMLFormElement>) => {
    ev.preventDefault();
    setBusy(true);
    try {
      await onSubmit(new FormData(ev.currentTarget));
      setOpen(false);
    } catch (e) {
      problem(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>{trigger}</Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-indigo-950/50" />
        <Dialog.Content className={clsx("fixed left-1/2 top-1/2 z-50 max-h-[90vh] w-[94vw] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-md bg-white p-5", wide ? "max-w-2xl" : "max-w-md")} aria-describedby={undefined}>
          <Dialog.Title className="pe-8 text-lg font-semibold leading-snug">{title}</Dialog.Title>
          {note && <div className="mt-1 text-soft">{note}</div>}
          <form onSubmit={go} className="mt-4">
            {children}
            <div className="mt-4 flex justify-end gap-2">
              <Dialog.Close asChild><Button>Cancel</Button></Dialog.Close>
              <Button look={look} type="submit" busy={busy}>{submit}</Button>
            </div>
          </form>
          <Dialog.Close className="absolute end-3 top-3 rounded p-1 text-soft hover:bg-mist" aria-label="Close"><X size={18} /></Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function Tabs({ items, value, onChange }: { items: { id: string; label: string; count?: number; warn?: boolean; body: ReactNode }[]; value: string; onChange: (v: string) => void }) {
  return (
    <RTabs.Root value={value} onValueChange={onChange}>
      <RTabs.List className="flex gap-1 overflow-x-auto border-b border-line" aria-label="Case sections">
        {items.map((t) => (
          <RTabs.Trigger key={t.id} value={t.id} className="-mb-px shrink-0 border-b-[3px] border-transparent px-3 py-2 font-medium text-soft hover:text-ink data-[state=active]:border-madder-700 data-[state=active]:text-ink">
            {t.label}
            {t.count !== undefined && <span className={clsx("num ms-1.5 rounded-sm px-1 text-[13px]", t.warn && t.count ? "bg-haldi-100 text-haldi-800" : "bg-mist")}>{t.count}</span>}
          </RTabs.Trigger>
        ))}
      </RTabs.List>
      {items.map((t) => <RTabs.Content key={t.id} value={t.id} className="pt-5 focus-visible:outline-none">{t.body}</RTabs.Content>)}
    </RTabs.Root>
  );
}

export function Section({ title, note, action, children, className }: { title: string; note?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={clsx("mb-8", className)}>
      <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 className="text-[17px] font-semibold leading-snug">{title}</h2>
          {note && <p className="max-w-[75ch] text-soft">{note}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="border-y border-line py-5 text-soft">{children}</p>;
export const Loading = () => <p className="p-6 text-soft" role="status">Loading…</p>;
export const Problem = ({ error }: { error: unknown }) => <p className="m-4 border-s-4 border-madder-700 bg-madder-50 p-3" role="alert">{error instanceof ApiError ? error.message : "This could not be loaded. Refresh the page to try again."}</p>;
export const Notice = ({ tone = "info", children }: { tone?: "info" | "warn" | "bad"; children: ReactNode }) => (
  <div className={clsx("mb-4 border-s-4 p-3", tone === "bad" ? "border-madder-700 bg-madder-50" : tone === "warn" ? "border-haldi-600 bg-haldi-100/50" : "border-indigo-600 bg-indigo-50")}>{children}</div>
);

/** Renders the small markdown subset used in drafts (headings, lists, tables, right-to-left lines), without ever injecting HTML. */
export function Doc({ text }: { text: string }) {
  const inline = (s: string) => s.split(/(\*\*.+?\*\*|\*[^*]+?\*)/).map((p, i) => (p.startsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : p.startsWith("*") && p.length > 2 ? <em key={i}>{p.slice(1, -1)}</em> : p));
  const out: ReactNode[] = [];
  let list: string[] = [];
  let grid: string[] = [];
  const flush = () => {
    if (grid.length) {
      const rows = grid.filter((g) => !/^\|[-|: ]+\|?$/.test(g.trim())).map((g) => g.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
      out.push(<div key={`t${out.length}`} className="my-3 overflow-x-auto"><table><thead><tr>{rows[0].map((c, i) => <th key={i}>{inline(c)}</th>)}</tr></thead><tbody>{rows.slice(1).map((row, k) => <tr key={k}>{row.map((c, i) => <td key={i} dir="auto" className={/^[0-9a-f]{64}$/.test(c) ? "break-all" : undefined}>{inline(c)}</td>)}</tr>)}</tbody></table></div>);
    }
    grid = [];
    if (list.length) out.push(<ul key={`l${out.length}`}>{list.map((x, i) => <li key={i}>{inline(x)}</li>)}</ul>);
    list = [];
  };
  text.split("\n").forEach((line, i) => {
    if (line.startsWith("|")) {
      if (list.length) flush();
      return void grid.push(line);
    }
    if (line.startsWith("- ")) {
      if (grid.length) flush();
      return void list.push(line.slice(2));
    }
    flush();
    const own = /^@(ur|sd|ps|en) (.*)/.exec(line);
    if (own) return void out.push(<Original key={i} bare lang={own[1]} className="my-2">{own[2]}</Original>);
    const num = /^(\d+)\. (.+)/.exec(line);
    if (num) return void out.push(<p key={i} className="flex gap-3"><span className="num shrink-0">{num[1]}.</span><span>{inline(num[2])}</span></p>);
    if (line.startsWith("## ")) out.push(<h2 key={i}>{inline(line.slice(3))}</h2>);
    else if (line.startsWith("# ")) out.push(<h1 key={i}>{inline(line.slice(2))}</h1>);
    else if (line.startsWith("> ")) out.push(<p key={i} className="border-s-4 border-madder-700 bg-madder-50 px-3 py-2 font-sans text-[14px]">{line.slice(2)}</p>);
    else if (line.trim()) out.push(<p key={i}>{inline(line)}</p>);
  });
  flush();
  return <div className="doc">{out}</div>;
}

/** Words exactly as they were given, in their own script, with the English under them. `bare` leaves the English out. */
export const Original = ({ lang: hint, children, className, bare }: { lang: string; children: ReactNode; className?: string; bare?: boolean }) => {
  const lang = typeof children === "string" ? langOf(children, hint) : hint;
  return <div className={className}><div lang={lang} dir={lang === "en" ? "ltr" : "rtl"} className={clsx(`lang-${lang}`, "text-[17px]")}>{children}</div>{!bare && lang !== "en" && typeof children === "string" && <English text={children} lang={lang} className="mt-2" />}</div>;
};
