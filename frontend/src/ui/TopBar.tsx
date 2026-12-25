import clsx from "clsx";
import { LogOut } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useMe } from "../Staff";
import Bell from "./Bell";
import { problem } from "./kit";
import { VoiceLanguage } from "./Voice";

/** Same header on both dashboards: where you are, how to get to the other parts, and whose view this is. */
export default function TopBar({ here }: { here: "ops" | "legal" | "admin" }) {
  const { me, workAs, signOut } = useMe();
  const go = useNavigate();
  const open = me.people.length > 0;
  const places = [["/", "Worker portal", ""], ["/ops", "NGO dashboard", "ops"], ["/legal", "Legal dashboard", "legal"], ["/admin", "Admin dashboard", "admin"]] as const;
  const pick = async (id: string) => {
    const p = me.people.find((x) => x.id === id);
    if (!p) return;
    try {
      await workAs(id);
      go(p.role === "ADMIN" ? "/admin" : ["LAWYER", "LEGAL_COORDINATOR"].includes(p.role) ? "/legal" : "/ops");
    } catch (e) {
      problem(e);
    }
  };
  return (
    <header className="on-indigo sticky top-0 z-30 bg-indigo-900 text-white">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 px-4 py-2 lg:px-6">
        <Link to={`/${here}`} className="flex items-center gap-2 text-[17px] font-semibold"><img src="/icon.svg" alt="" width={28} height={28} className="rounded ring-1 ring-white/40" />Azad Ledger Agent</Link>
        <nav aria-label="Parts of the app" className="order-3 flex w-full gap-1 overflow-x-auto sm:order-2 sm:w-auto sm:flex-1">
          {places.filter(([, , k]) => k !== "admin" || open || me.permissions.includes("admin.users")).map(([to, label, k]) => <Link key={to} to={to} aria-current={k === here ? "page" : undefined} className={clsx("whitespace-nowrap rounded-md px-3 py-1.5 font-medium", k === here ? "bg-white text-indigo-900" : "text-indigo-100 hover:bg-indigo-700")}>{label}</Link>)}
        </nav>
        <div className="order-2 ms-auto flex items-center gap-2 sm:order-3">
          <VoiceLanguage dark />
          <Bell className="text-white hover:bg-indigo-700" />
          {open ? (
            <label className="flex items-center gap-2 text-[14px] text-indigo-100"><span className="hidden sm:inline">View as</span>
              <select value={me.id} aria-label="View as" onChange={(e) => void pick(e.target.value)} className="max-w-[190px] rounded border border-white/40 bg-indigo-900 px-2 py-1.5 text-[15px] font-medium text-white">{me.people.map((p) => <option key={p.id} value={p.id}>{p.role_name}{me.people.filter((x) => x.role === p.role).length > 1 ? ` (${p.name.replace("Adv. ", "").split(" ")[0]})` : ""}</option>)}</select>
            </label>
          ) : (
            <><div className="hidden text-end leading-tight md:block"><div className="font-medium">{me.name}</div><div className="text-[13px] text-indigo-200">{me.role_name}</div></div><button type="button" onClick={signOut} className="flex items-center gap-1.5 rounded px-2 py-1.5 hover:bg-indigo-700"><LogOut size={17} aria-hidden />Sign out</button></>
          )}
        </div>
      </div>
      <div className="ajrak" aria-hidden />
      {me.demo_mode && <p className="bg-haldi-100 px-4 py-1 text-[14px] text-haldi-800 lg:px-6">Demonstration. All people and cases that came with the app are invented.{open && " No password is needed, so do not enter real workers' details yet."}</p>}
    </header>
  );
}
