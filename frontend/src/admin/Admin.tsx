import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { BadgeCheck, Bot, Briefcase, Building2, History, type LucideIcon, Mic, Scale, Settings, ShieldCheck, Sun, UserPlus, Users } from "lucide-react";
import { Link, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { api } from "../lib/api";
import { day } from "../lib/format";
import { AgentsPage, AuditPage, SystemPage, UsersPage } from "../ops/Admin";
import Directory from "../ui/Directory";
import { Loading, Notice, Problem, Section } from "../ui/kit";
import TopBar from "../ui/TopBar";
import { VoiceModel } from "../ui/VoiceModel";
import Protection from "./Protection";
import { Application, Applications, Lawyers } from "./Lawyers";

const LINKS: { to: string; end?: boolean; label: string; icon: LucideIcon }[] = [
  { to: "/admin", end: true, label: "Today", icon: Sun }, { to: "/admin/applications", label: "Lawyers who applied", icon: UserPlus }, { to: "/admin/lawyers", label: "Our lawyers", icon: Scale }, { to: "/admin/ngos", label: "NGOs and shelters", icon: Building2 }, { to: "/admin/services", label: "Jobs and services", icon: Briefcase },
  { to: "/admin/users", label: "Staff accounts", icon: Users }, { to: "/admin/protection", label: "Protection", icon: ShieldCheck }, { to: "/admin/settings", label: "Settings and voice", icon: Settings }, { to: "/admin/agents", label: "What the agents did", icon: Bot }, { to: "/admin/audit", label: "History of changes", icon: History },
];

export default function Admin() {
  return (
    <div className="min-h-screen">
      <TopBar here="admin" />
      <div className="mx-auto max-w-[1480px] lg:grid lg:grid-cols-[230px_1fr]">
        <aside className="border-line px-3 py-4 lg:min-h-[calc(100vh-90px)] lg:border-e"><nav aria-label="Admin" className="flex gap-1 overflow-x-auto lg:block">{LINKS.map((l) => <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => clsx("flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-md px-3 py-2.5 text-[16px] font-medium", isActive ? "bg-indigo-100 text-indigo-900" : "hover:bg-mist")}><l.icon size={20} aria-hidden className="text-indigo-700" />{l.label}</NavLink>)}</nav></aside>
        <main className="min-w-0 px-4 py-5 lg:px-8">
          <Routes>
            <Route index element={<Today />} />
            <Route path="applications" element={<Applications />} />
            <Route path="applications/:id" element={<Application />} />
            <Route path="lawyers" element={<Lawyers />} />
            <Route path="ngos" element={<Directory mode="orgs" manage />} />
            <Route path="services" element={<Directory mode="services" manage />} />
            <Route path="users" element={<UsersPage />} />
            <Route path="protection" element={<Protection />} />
            <Route path="settings" element={<><VoiceModel /><SystemPage /></>} />
            <Route path="agents" element={<AgentsPage />} />
            <Route path="audit" element={<AuditPage />} />
            <Route path="*" element={<Navigate to="/admin" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

interface Now { applications_waiting: number; lawyers: number; licences_ending: { name: string; until: string }[]; organisations: number; offices: number; never_contacted: number; partners: number; services: number; districts_without: string[]; staff: number; voice: { ready: boolean; running: boolean }; reads_papers: boolean }
function Today() {
  const q = useQuery({ queryKey: ["admin-now"], queryFn: () => api.get<Now>("/admin/overview") });
  if (!q.data) return q.error ? <Problem error={q.error} /> : <Loading />;
  const d = q.data;
  const tiles: [number, string, string, string, LucideIcon, boolean][] = [
    [d.applications_waiting, "Lawyers waiting", "Check the licence, then decide", "/admin/applications", UserPlus, true], [d.lawyers, "Lawyers approved", "Licence checked by a person", "/admin/lawyers", BadgeCheck, false],
    [d.organisations, "NGOs and shelters", `${d.offices} offices across Sindh`, "/admin/ngos", Building2, false], [d.services, "Jobs and services", "Training, money, papers, health", "/admin/services", Briefcase, false],
  ];
  return (
    <>
      <h1 className="text-[28px] font-semibold leading-tight">Today</h1>
      <p className="mb-5 text-[16px] text-soft">You decide which lawyers may help and which organisations families are sent to.</p>
      <div className="mb-8 grid grid-cols-2 gap-3 xl:grid-cols-4">{tiles.map(([n, t, x, to, Icon, hot]) => <Link key={t} to={to} className={clsx("rounded-xl border-2 p-4", n && hot ? "border-madder-700 bg-madder-50 hover:bg-madder-100" : "border-indigo-900 hover:bg-indigo-50")}><div className="flex items-center justify-between"><span className={clsx("num text-[40px] font-semibold leading-none", n && hot ? "text-madder-700" : "text-indigo-900")}>{n}</span><Icon size={28} aria-hidden className={n && hot ? "text-madder-700" : "text-indigo-700"} /></div><div className="mt-2 text-[18px] font-semibold">{t}</div><div className="leading-snug text-soft">{x}</div></Link>)}</div>
      {!d.voice.ready && <Notice tone="warn"><span className="flex flex-wrap items-center justify-between gap-2"><span className="flex items-center gap-2"><Mic size={18} aria-hidden />{d.voice.running ? "Voice to text is being downloaded." : "Voice to text is off. Turn it on once and every form can be filled by speaking."}</span><Link to="/admin/settings" className="font-semibold text-indigo-700 underline">Open settings</Link></span></Notice>}
      {!d.reads_papers && <Notice tone="warn">Papers cannot be read by computer on this machine. Staff read them by hand.</Notice>}
      <div className="grid gap-8 lg:grid-cols-2">
        <Section title="Organisations to call" note="Every entry comes from a public page. A person must call before a family is sent there.">
          <p className="text-[17px]"><strong className="num">{d.never_contacted}</strong> not contacted yet. <strong className="num">{d.partners}</strong> work with us.</p>
          <Link to="/admin/ngos" className="mt-2 inline-block font-medium text-indigo-700 underline">Open the list by district</Link>
        </Section>
        <Section title="Districts without a listed office">{d.districts_without.length ? <ul className="flex flex-wrap gap-2">{d.districts_without.map((x) => <li key={x}><Link to={`/admin/ngos?district=${encodeURIComponent(x)}`} className="block rounded bg-haldi-100 px-2 py-1 text-haldi-800 hover:underline">{x}</Link></li>)}</ul> : <p>Every district has at least one.</p>}</Section>
        <Section title="Licences that end soon">{d.licences_ending.length ? <ul>{d.licences_ending.map((x) => <li key={x.name} className="flex justify-between border-t border-line py-1.5"><span>{x.name}</span><span className="num">{day(x.until)}</span></li>)}</ul> : <p className="text-soft">None in the next 60 days.</p>}</Section>
      </div>
    </>
  );
}
