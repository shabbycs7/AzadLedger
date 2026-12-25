import clsx from "clsx";
import { CalendarClock, ChevronDown } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useT } from "./shared";

interface Ev { code: string; text: string; detail: string; when: string; source: string; sure: string; status: string; marker: boolean }
interface Line { when: string; known: boolean; fits: boolean; sure: string; clues: string[]; events: Ev[] }

/** What the Work History Agent has worked out so far. It is rebuilt after every answer, so the worker can watch it grow. */
export default function WorkHistory({ token, version, short }: { token: string; version: unknown; short?: boolean }) {
  const { t } = useT();
  const [d, setD] = useState<Line | null>(null);
  useEffect(() => { api.get<Line>("/intake/timeline", token).then(setD).catch(() => {}); }, [token, version]);
  if (!d) return null;
  const list = (
      <ol className="px-4 py-3">
        {d.events.filter((e) => d.known || e.code !== "WORK_STARTED").map((e, i, all) => (
          <li key={e.code} className="relative flex gap-3 pb-4 last:pb-1">
            {i < all.length - 1 && <span aria-hidden className="absolute start-[7px] top-6 h-[calc(100%-1rem)] w-0.5 bg-indigo-200" />}
            <span aria-hidden className={clsx("mt-2 size-4 shrink-0 rounded-full border-2", e.marker ? "border-indigo-200 bg-white" : "border-indigo-900 bg-indigo-900")} />
            <div className="min-w-0 flex-1">
              <p className={clsx("text-[18px] leading-snug", !e.marker && "font-semibold")}>{e.text}{e.detail && <span className="font-normal"> ({e.detail})</span>}</p>
              <p className="text-[18px]"><bdi>{e.when}</bdi></p>
              <dl className="mt-0.5 grid grid-cols-[auto_1fr] gap-x-2 text-[15px]">
                <dt className="text-soft">{t("source")}</dt><dd>{e.source}</dd>
                <dt className="text-soft">{t("howSure")}</dt><dd>{e.sure}</dd>
                <dt className="text-soft">{t("checked")}</dt><dd>{e.marker ? t("knownFact") : t("notYet")}</dd>
              </dl>
            </div>
          </li>
        ))}
      </ol>
  );
  return (
    <section aria-live="polite" className="rounded-xl border-2 border-indigo-200 bg-white">
      <div className="border-b-4 border-double border-indigo-900 px-4 py-3">
        <h2 className="flex items-center gap-2 text-[18px] font-semibold"><CalendarClock size={22} aria-hidden className="text-indigo-700" />{t("soFar")}</h2>
        <p className="mt-1 text-[22px] font-semibold leading-snug"><span className="text-soft">{t("beganWhen")}: </span><bdi>{d.known ? d.when : t("notRemembered")}</bdi></p>
        <p className="text-[16px] text-soft">{d.sure}</p>
        {d.clues.length > 0 && <p className="mt-2 text-[16px]"><span className="text-soft">{t("basedOn")}: </span>{d.clues.map((c, i) => <span key={c} className="me-1.5 inline-block"><bdi className="rounded bg-indigo-100 px-1.5">{c}</bdi>{i < d.clues.length - 1 && " "}</span>)}</p>}
      </div>
      {short ? <details className="group"><summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-[17px] font-semibold text-indigo-700">{t("seeSteps")} <ChevronDown aria-hidden className="group-open:rotate-180" /></summary>{list}</details> : list}
      <p className="border-t border-line px-4 py-2 text-[15px] text-soft">{t("approxNote")} {t("reviewerNotes")}: {t("notesLater")}.</p>
    </section>
  );
}
