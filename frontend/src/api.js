const API_BASE = import.meta.env.PROD
  ? ""
  : (import.meta.env.VITE_API_BASE || "http://localhost:8000");
export const ACCESS_TOKEN_KEY = "universal-ai-access-token";
export const REFRESH_TOKEN_KEY = "universal-ai-refresh-token";
export const USER_EMAIL_KEY = "universal-ai-user-email";

export function saveSession(tokens, email) {
  sessionStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
  sessionStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
  sessionStorage.setItem(USER_EMAIL_KEY, email);
}

export function clearSession() {
  sessionStorage.removeItem(ACCESS_TOKEN_KEY);
  sessionStorage.removeItem(REFRESH_TOKEN_KEY);
  sessionStorage.removeItem(USER_EMAIL_KEY);
}

export async function apiRequest(
  path,
  options = {},
  onUnauthorized = () => {},
  canRefresh = true,
) {
  const headers = new Headers(options.headers || {});
  if (
    options.body
    && !(options.body instanceof FormData)
    && !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }
  const accessToken = sessionStorage.getItem(ACCESS_TOKEN_KEY);
  if (accessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Cannot reach the API. Check VITE_API_BASE and the Render service. (${API_BASE})`,
      );
    }
    throw error;
  }

  if (
    response.status === 401
    && canRefresh
    && path !== "/api/v1/auth/refresh"
  ) {
    const refreshToken = sessionStorage.getItem(REFRESH_TOKEN_KEY);
    if (refreshToken) {
      const refreshed = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (refreshed.ok) {
        const tokens = await refreshed.json();
        sessionStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
        sessionStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
        return apiRequest(path, options, onUnauthorized, false);
      }
    }
    clearSession();
    onUnauthorized();
  } else if (response.status === 401) {
    onUnauthorized();
  }

  const body = response.status === 204
    ? null
    : await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    const message = typeof detail === "string"
      ? detail
      : Array.isArray(detail)
        ? detail.map((item) => item.msg).filter(Boolean).join("; ")
        : `Request failed (${response.status}).`;
    throw new Error(message);
  }
  return body;
}
