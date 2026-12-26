import "@fontsource/noto-naskh-arabic/arabic-400.css";
import "@fontsource/noto-nastaliq-urdu/arabic-400.css";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, type FormEvent, lazy, type ReactNode, Suspense, useContext, useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Toaster } from "sonner";
import { api, ApiError } from "./lib/api";
import type { Me } from "./lib/types";
import { Button, Loading } from "./ui/kit";
import { useVoiceSetup, VoiceCtx } from "./ui/Voice";

const Ops = lazy(() => import("./ops/Ops"));
const Legal = lazy(() => import("./legal/Legal"));
const Admin = lazy(() => import("./admin/Admin"));
const Apply = lazy(() => import("./lawyers/Apply"));

const MeCtx = createContext<{ me: Me; can: (p: string) => boolean; signOut: () => void; workAs: (id: string) => Promise<void> } | null>(null);
export const useMe = () => useContext(MeCtx)!;
const homeOf = (me: Me) => (me.role === "ADMIN" ? "/admin" : me.permissions.includes("case.read") && me.role !== "LEGAL_COORDINATOR" ? "/ops" : "/legal");

export default function Staff() {
  const loc = useLocation();
  // a lawyer who applies has no account yet, so this page never asks for a sign-in
  return loc.pathname.startsWith("/lawyers") ? <><Toaster position="bottom-right" richColors closeButton /><Suspense fallback={<Loading />}><Apply /></Suspense></> : <Dashboards />;
}

function Dashboards() {
  const voice = useVoiceSetup();
  const cache = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: () => api.get<Me>("/auth/me"), retry: (n, e) => n < 3 && !(e instanceof ApiError && (e.status === 401 || e.status === 403)), retryDelay: (n) => Math.min(1000 * 2 ** n, 4000), staleTime: 60_000 });
  const loc = useLocation();
  if (me.isLoading) return <Loading />;
  const signOut = async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      cache.clear();
      window.location.assign(open ? "/" : "/staff");
    }
  };
  const refused = me.error instanceof ApiError && me.error.status === 401;
  if (me.error && !refused && !me.data) {
    return (
      <main className="grid min-h-screen place-items-center bg-indigo-900 p-4">
        <div className="w-full max-w-md overflow-hidden rounded-md bg-white"><div className="ajrak" aria-hidden />
          <div className="p-6"><h1 className="text-xl font-semibold">Connection to the server was interrupted</h1><p className="mt-2 text-soft">{me.error instanceof ApiError ? me.error.message : "Could not reach the backend server right now."} Your session has not asked for a password. Try again in a moment.</p><Button look="solid" className="mt-5 w-full py-2" onClick={() => void me.refetch()}>Try again</Button><a href="/" className="mt-4 block text-center text-indigo-700 underline">Worker portal</a></div>
        </div>
      </main>
    );
  }
  const signedIn = Boolean(me.data) && !refused;
  const open = Boolean(me.data?.people.length);
  const workAs = async (id: string) => {
    await api.post("/auth/working-as", { person: id });
    await cache.resetQueries();
  };
  const guard = (perm: string[], role: string, el: ReactNode) => {
    if (!signedIn) return <Navigate to="/staff" replace state={{ from: loc.pathname }} />;
    // in the open demonstration the administrator's own place is /admin; the case desk is shown through the supervisor, who may act on cases
    if (perm.some((p) => me.data!.permissions.includes(p)) && !(open && me.data!.role === "ADMIN" && role !== "ADMIN")) return el;
    const other = me.data!.people.find((p) => p.role === role);
    return other ? <Switch key={other.id} go={() => workAs(other.id)} /> : <Navigate to={homeOf(me.data!)} replace />;
  };
  return (
    <MeCtx.Provider value={signedIn ? { me: me.data!, can: (p) => me.data!.permissions.includes(p), signOut, workAs } : null}>
      <VoiceCtx.Provider value={voice}>
      <Toaster position="bottom-right" richColors closeButton />
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/staff/owner" element={me.data?.owner ? <Navigate to="/ops" replace /> : <SignIn />} />
          <Route path="/staff/*" element={signedIn ? <Navigate to={open ? "/ops" : homeOf(me.data!)} replace /> : <SignIn />} />
          <Route path="/ops/*" element={guard(["case.read"], "NGO_SUPERVISOR", <Ops />)} />
          <Route path="/admin/*" element={guard(["admin.users"], "ADMIN", <Admin />)} />
          <Route path="/legal/*" element={guard(["referral.read_all", "case.read_assigned_legal"], "LAWYER", <Legal />)} />
        </Routes>
      </Suspense>
      </VoiceCtx.Provider>
    </MeCtx.Provider>
  );
}

/** Demonstration only: opening a dashboard shows it through someone who is allowed to see it. */
function Switch({ go }: { go: () => Promise<void> }) {
  useEffect(() => { void go(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return <Loading />;
}

function SignIn() {
  const cache = useQueryClient();
  const go = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      const r = await api.post<{ user: Me }>("/auth/login", { email: f.get("email"), password: f.get("password") });
      await cache.resetQueries({ queryKey: ["me"] });
      cache.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
      go(from && !from.startsWith("/staff") ? from : r.user.role === "ADMIN" ? "/ops" : homeOf(r.user), { replace: true });
    } catch (x) {
      setError(x instanceof ApiError ? x.message : "Sign-in did not work. Please try again.");
      setBusy(false);
    }
  };
  return (
    <main className="grid min-h-screen place-items-center bg-indigo-900 p-4">
      <div className="w-full max-w-sm overflow-hidden rounded-md bg-white">
        <div className="ajrak" aria-hidden />
        <form onSubmit={submit} className="p-6">
          <h1 className="text-xl font-semibold">Staff sign-in</h1>
          <p className="mb-5 text-soft">For NGO staff, lawyers and coordinators.</p>
          {error && <p role="alert" className="mb-3 bg-madder-100 px-3 py-2 text-madder-800">{error}</p>}
          <label className="mb-3 block font-medium">Email<input className="field mt-1 font-normal" name="email" type="email" autoComplete="username" required autoFocus /></label>
          <label className="mb-5 block font-medium">Password<input className="field mt-1 font-normal" name="password" type="password" autoComplete="current-password" required /></label>
          <Button look="solid" type="submit" busy={busy} className="w-full py-2">Sign in</Button>
          <a href="/" className="mt-4 block text-center text-indigo-700 underline">Worker portal</a>
        </form>
      </div>
    </main>
  );
}
