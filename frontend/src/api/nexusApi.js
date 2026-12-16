const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

async function request(path, { method = "GET", userId, body } = {}) {
  const headers = {};
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (userId) {
    headers["X-User-Id"] = userId;
  }

  const response = await fetch(`${API_BASE}${path}`, {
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
    throw new Error(detail);
  }

  if (response.status === 204) {
    return null;
  }
  return response.json();
}

export function getHealth() {
  return request("/health");
}

export function sendChatMessage({
  userId,
  message,
  conversationId = null,
  includeChart = true,
  chartType = "bar",
}) {
  return request("/chat", {
    method: "POST",
    userId,
    body: {
      message,
      conversation_id: conversationId,
      include_chart: includeChart,
      chart_type: chartType,
    },
  });
}

export function listConversations(userId) {
  return request("/conversations", { userId });
}

export function getConversation(userId, conversationId) {
  return request(`/conversations/${conversationId}`, { userId });
}

export function deleteConversation(userId, conversationId) {
  return request(`/conversations/${conversationId}`, {
    method: "DELETE",
    userId,
  });
}

export function getLatestTestRun() {
  return request("/test-runs/latest");
}
