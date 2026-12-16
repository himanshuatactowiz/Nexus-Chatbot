const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export function getActiveBot() {
  const params = new URLSearchParams(window.location.search);
  return (params.get("bot") || "nexus").trim().toLowerCase();
}

function withBot(path) {
  const bot = getActiveBot();
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}bot=${encodeURIComponent(bot)}`;
}

async function request(path, { method = "GET", token, body } = {}) {
  const headers = {};
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${withBot(path)}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const err = await response.json();
      if (err?.detail) detail = err.detail;
    } catch {
      // ignore non-JSON error body
    }
    const err = new Error(detail);
    err.status = response.status;
    throw err;
  }

  if (response.status === 204) {
    return null;
  }
  return response.json();
}

export function getHealth() {
  return request("/health");
}

export function loginWithPassword({ email, password }) {
  return request("/auth/login", {
    method: "POST",
    body: { email, password },
  });
}

export function getMe(token) {
  return request("/auth/me", { token });
}

export function sendChatMessage({
  token,
  message,
  conversationId = null,
  includeChart = true,
  chartType = "bar",
}) {
  return request("/chat", {
    method: "POST",
    token,
    body: {
      message,
      conversation_id: conversationId,
      include_chart: includeChart,
      chart_type: chartType,
    },
  });
}

export function listConversations(token) {
  return request("/conversations", { token });
}

export function getConversation(token, conversationId) {
  return request(`/conversations/${conversationId}`, { token });
}

export function deleteConversation(token, conversationId) {
  return request(`/conversations/${conversationId}`, {
    method: "DELETE",
    token,
  });
}

export function getLatestTestRun(token) {
  return request("/test-runs/latest", { token });
}
