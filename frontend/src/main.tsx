import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, useLocation } from "react-router-dom";
import "./index.css";
import { ApiError } from "./lib/api";
import Portal from "./worker/Portal";

// Workers on slow connections download only their own portal; the dashboards load separately.
const Staff = lazy(() => import("./Staff"));

const client = new QueryClient({
  defaultOptions: { queries: { staleTime: 10_000, refetchOnWindowFocus: true, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) } },
});

const App = () => (/^\/(staff|ops|legal|admin|lawyers)(\/|$)/.test(useLocation().pathname) ? <Staff /> : <Portal />);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Suspense fallback={<p className="p-6 text-soft" role="status">Loading…</p>}>
          <App />
        </Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
