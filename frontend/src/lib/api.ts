/** Small fetch wrapper. Staff use an httpOnly cookie; workers use a short-lived token kept only in this tab. */
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function parse(res: Response) {
  if (res.ok) return res.status === 204 ? null : res.json();
  let message = "Something went wrong. Please try again.";
  try {
    const body = await res.json();
    if (typeof body.detail === "string") message = body.detail;
  } catch {
    /* keep the general message */
  }
  throw new ApiError(res.status, message);
}

async function send(method: string, path: string, body?: unknown, token?: string | null) {
  const form = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      credentials: "same-origin",
      headers: { "X-Azad-Ledger": "1", ...(body !== undefined && !form ? { "Content-Type": "application/json" } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body === undefined ? undefined : form ? (body as FormData) : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "No connection. Check the internet and try again.");
  }
  return parse(res);
}

/* eslint-disable @typescript-eslint/no-explicit-any */
export const api = {
  get: <T = any>(path: string, token?: string | null): Promise<T> => send("GET", path, undefined, token),
  post: <T = any>(path: string, body: unknown = {}, token?: string | null): Promise<T> => send("POST", path, body, token),
  put: <T = any>(path: string, body: unknown, token?: string | null): Promise<T> => send("PUT", path, body, token),
  patch: <T = any>(path: string, body: unknown): Promise<T> => send("PATCH", path, body),
  del: <T = any>(path: string, token?: string | null): Promise<T> => send("DELETE", path, undefined, token),
};

/** A worker's own file, fetched with their token so it never has a public address. */
export async function fileUrl(path: string, token: string): Promise<string> {
  const res = await fetch(`/api${path}`, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) throw new ApiError(res.status, "The file could not be opened.");
  return URL.createObjectURL(await res.blob());
}

export const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

const box = () => {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
};
export const tab = {
  get: (k: string) => box()?.getItem(k) ?? null,
  set: (k: string, v: string) => {
    try {
      box()?.setItem(k, v);
    } catch {
      /* private mode: the token stays in memory only */
    }
  },
  clear: () => {
    try {
      box()?.clear();
    } catch {
      /* nothing to clear */
    }
  },
};
