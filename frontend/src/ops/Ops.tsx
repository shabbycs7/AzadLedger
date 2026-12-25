import clsx from "clsx";
import { Archive, BookOpenText, Bot, CalendarClock, ChevronDown, ClipboardCheck, FilePlus2, FolderOpen, HeartHandshake, History, type LucideIcon, Sun } from "lucide-react";
import { Link, NavLink, Navigate, Route, Routes } from "react-router-dom";
import Knowledge from "../legal/Knowledge";
import { useMe } from "../Staff";
import TopBar from "../ui/TopBar";
import Directory from "../ui/Directory";
import { AgentsPage, AuditPage } from "./Admin";
import CasePage from "./CasePage";
import Cases from "./Cases";
import FollowUps from "./FollowUps";
import Originals from "./Originals";
import Overview from "./Overview";
import Reviews from "./Reviews";

type Item = { to: string; end?: boolean; label: string; icon: LucideIcon; show: boolean };

export default function Ops() {
  const { can } = useMe();
  const main: Item[] = [{ to: "/ops", end: true, label: "Today", icon: Sun, show: true }, { to: "/ops/cases", label: "All cases", icon: FolderOpen, show: true }, { to: "/ops/reviews", label: "To decide", icon: ClipboardCheck, show: true }, { to: "/ops/followups", label: "Follow-ups", icon: CalendarClock, show: true }, { to: "/ops/help", label: "NGOs, jobs, shelters", icon: HeartHandshake, show: can("directory.read") }, { to: "/ops/originals", label: "Original files", icon: Archive, show: true }, { to: "/ops/law", label: "Law library", icon: BookOpenText, show: can("kb.read") }];
  const more: Item[] = [{ to: "/ops/agents", label: "What the agents did", icon: Bot, show: can("audit.read") }, { to: "/ops/audit", label: "History of changes", icon: History, show: can("audit.read") }].filter((l) => l.show);
  const link = (l: Item) => <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => clsx("flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-md px-3 py-2.5 text-[16px] font-medium", isActive ? "bg-indigo-100 text-indigo-900" : "hover:bg-mist")}><l.icon size={20} aria-hidden className="text-indigo-700" />{l.label}</NavLink>;
  return (
    <div className="min-h-screen">
      <TopBar here="ops" />
      <div className="mx-auto max-w-[1480px] lg:grid lg:grid-cols-[232px_1fr]">
        <aside className="border-line px-3 py-4 lg:min-h-[calc(100vh-90px)] lg:border-e">
          <Link to="/new?with=staff" className="mb-3 flex items-center justify-center gap-2 rounded-md bg-madder-700 px-3 py-3 text-[17px] font-semibold text-white hover:bg-madder-800"><FilePlus2 size={21} aria-hidden />Add a case</Link>
          <nav aria-label="Main" className="flex gap-1 overflow-x-auto lg:block">
            {main.filter((l) => l.show).map(link)}
            {more.length > 0 && <details className="group shrink-0 lg:mt-3 lg:border-t lg:border-line lg:pt-3"><summary className="flex cursor-pointer list-none items-center justify-between gap-2 rounded-md px-3 py-2 text-soft hover:bg-mist">More<ChevronDown size={17} aria-hidden className="group-open:rotate-180" /></summary>{more.map(link)}</details>}
          </nav>
        </aside>
        <main className="min-w-0 px-4 py-5 lg:px-8">
          <Routes>
            <Route index element={<Overview />} />
            <Route path="cases" element={<Cases />} />
            <Route path="cases/:id" element={<CasePage />} />
            <Route path="reviews" element={<Reviews />} />
            <Route path="law" element={<Knowledge />} />
            {can("audit.read") && <Route path="agents" element={<AgentsPage />} />}
            {can("audit.read") && <Route path="audit" element={<AuditPage />} />}
            <Route path="followups" element={<FollowUps />} />
            <Route path="help" element={<Directory mode="all" />} />
            <Route path="originals" element={<Originals />} />
            <Route path="*" element={<Navigate to="/ops" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
