const API_BASE = "";

// Auth calls that must not trigger a refresh retry.
const AUTH_NO_RETRY = [
  "/api/v1/auth/login",
  "/api/v1/auth/register",
  "/api/v1/auth/refresh",
];

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("access_token");
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("refresh_token");
}

export function setTokens(accessToken: string, refreshToken?: string | null) {
  localStorage.setItem("access_token", accessToken);
  if (refreshToken) localStorage.setItem("refresh_token", refreshToken);
}

export function clearTokens() {
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
}

export function requireAuth(): boolean {
  if (typeof window === "undefined") return true;
  if (!getToken()) {
    window.location.href = "/login";
    return false;
  }
  return true;
}

let refreshPromise: Promise<string | null> | null = null;

async function doRefresh(): Promise<string | null> {
  const refresh = getRefreshToken();
  if (!refresh) return null;
  try {
    const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) {
      clearTokens();
      return null;
    }
    const data = await res.json();
    if (!data?.access_token) {
      clearTokens();
      return null;
    }
    setTokens(data.access_token, data.refresh_token);
    return data.access_token as string;
  } catch {
    return null;
  }
}

// Share one refresh request when several calls get 401 at the same time.
function tryRefresh(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = doRefresh().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

function buildHeaders(options: RequestInit, token: string | null): Record<string, string> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) headers["Authorization"] = `Bearer ${token}`;
  return headers;
}

async function readError(res: Response): Promise<string> {
  const text = await res.text();
  try {
    const parsed = JSON.parse(text);
    if (parsed?.error?.message) return String(parsed.error.message);
    if (Array.isArray(parsed?.detail)) {
      return parsed.detail.map((d: any) => d?.msg || String(d)).join("; ");
    }
    if (parsed?.detail) return String(parsed.detail);
  } catch {
    // Not JSON; fall through to raw text.
  }
  return text || res.statusText;
}

async function request(path: string, options: RequestInit = {}): Promise<Response> {
  const url = `${API_BASE}${path}`;
  let res = await fetch(url, {
    ...options,
    headers: buildHeaders(options, getToken()),
  });
  const canRetry = !AUTH_NO_RETRY.some((prefix) => path.startsWith(prefix));
  if (res.status === 401 && canRetry && getRefreshToken()) {
    const fresh = await tryRefresh();
    if (fresh) {
      res = await fetch(url, {
        ...options,
        headers: buildHeaders(options, fresh),
      });
    } else if (
      !getToken() &&
      typeof window !== "undefined" &&
      !window.location.pathname.startsWith("/login")
    ) {
      window.location.href = "/login";
    }
  }
  return res;
}

export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await request(path, options);
  if (!res.ok) {
    throw new Error(await readError(res));
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export async function apiBlob(path: string): Promise<Blob> {
  const res = await request(path, { method: "GET" });
  if (!res.ok) {
    throw new Error(await readError(res));
  }
  return res.blob();
}

export async function downloadFile(path: string, filename: string) {
  const blob = await apiBlob(path);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function logout() {
  const refresh = getRefreshToken();
  try {
    await api("/api/v1/auth/logout", {
      method: "POST",
      body: JSON.stringify(refresh ? { refresh_token: refresh } : {}),
    });
  } catch {
    // Local logout still clears tokens when the server call fails.
  }
  clearTokens();
  window.location.href = "/login";
}
