import { useEffect, useState } from "react";
import {
  deleteConversation,
  getActiveBot,
  getConversation,
  getHealth,
  getLatestTestRun,
  getMe,
  listConversations,
  loginWithPassword,
  sendChatMessage,
} from "./api/nexusApi";
import ChartCard from "./components/ChartCard";
import DataTable from "./components/DataTable";
import MarkdownMessage from "./components/MarkdownMessage";
import "./App.css";

function tokenStorageKey(bot) {
  return `nexus_token_${bot}`;
}

export default function App() {
  const botId = getActiveBot();
  const [token, setToken] = useState(() => localStorage.getItem(tokenStorageKey(botId)) || "");
  const [currentUser, setCurrentUser] = useState(null);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  const [health, setHealth] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [includeChart, setIncludeChart] = useState(true);
  const [chartType, setChartType] = useState("bar");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [viewMode, setViewMode] = useState("chat");
  const [testRun, setTestRun] = useState(null);

  async function refreshHealth() {
    try {
      const data = await getHealth();
      setHealth(data);
    } catch (err) {
      setHealth({ status: err.status === 503 ? "unavailable" : "offline", detail: err.message });
    }
  }

  async function refreshConversations(authToken) {
    if (!authToken) return;
    try {
      const items = await listConversations(authToken);
      setConversations(items);
    } catch {
      setConversations([]);
    }
  }

  function handleLogout() {
    localStorage.removeItem(tokenStorageKey(botId));
    setToken("");
    setCurrentUser(null);
    setConversations([]);
    setActiveConvId(null);
    setMessages([]);
    setTestRun(null);
    setViewMode("chat");
  }

  useEffect(() => {
    refreshHealth();
  }, []);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    getMe(token)
      .then((me) => {
        if (cancelled) return;
        setCurrentUser(me);
        refreshConversations(token);
      })
      .catch(() => {
        if (!cancelled) {
          handleLogout();
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function handleLogin(e) {
    e.preventDefault();
    if (!loginEmail.trim() || !loginPassword) return;
    setError("");
    setAuthLoading(true);
    try {
      const res = await loginWithPassword({
        email: loginEmail.trim(),
        password: loginPassword,
      });
      localStorage.setItem(tokenStorageKey(botId), res.access_token);
      setToken(res.access_token);
      setCurrentUser(res.user);
      setLoginPassword("");
    } catch (err) {
      setError(err.message);
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleSelectConversation(convId) {
    setError("");
    setViewMode("chat");
    try {
      const detail = await getConversation(token, convId);
      setActiveConvId(detail.conversation_id);
      setMessages(
        detail.messages.map((m) => ({
          role: m.role,
          content: m.content,
        }))
      );
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDeleteConversation(e, convId) {
    e.stopPropagation();
    try {
      await deleteConversation(token, convId);
      if (activeConvId === convId) {
        setActiveConvId(null);
        setMessages([]);
      }
      refreshConversations(token);
    } catch (err) {
      setError(err.message);
    }
  }

  function handleNewChat() {
    setViewMode("chat");
    setActiveConvId(null);
    setMessages([]);
    setError("");
  }

  async function handleOpenTestResults() {
    setError("");
    setViewMode("test-results");
    try {
      const run = await getLatestTestRun(token);
      setTestRun(run);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading || !token) return;

    setError("");
    setInput("");
    setViewMode("chat");
    setMessages((prev) => [...prev, { role: "user", content: trimmed }]);
    setLoading(true);

    try {
      const res = await sendChatMessage({
        token,
        message: trimmed,
        conversationId: activeConvId,
        includeChart,
        chartType,
      });
      setActiveConvId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.answer,
          category: res.category,
          data: res.data,
          sources: res.sources,
        },
      ]);
      refreshConversations(token);
    } catch (err) {
      if (err.status === 401) {
        handleLogout();
      }
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  if (!token || !currentUser) {
    return (
      <div className="login-shell">
        <form className="login-card" onSubmit={handleLogin}>
          <div className="brand">
            <h1>{botId.toUpperCase()} Chatbot</h1>
            <span className={`status-pill ${health?.status === "ok" ? "ok" : "warn"}`}>
              {health ? health.status : "checking..."}
            </span>
          </div>
          <p className="muted">Sign in with your dashboard email and password.</p>
          {health?.detail && <div className="error-banner">{health.detail}</div>}
          {error && <div className="error-banner">{error}</div>}
          <label className="user-field">
            <span>Email</span>
            <input
              type="email"
              value={loginEmail}
              onChange={(e) => setLoginEmail(e.target.value)}
              placeholder="name@company.com"
              required
            />
          </label>
          <label className="user-field">
            <span>Password</span>
            <input
              type="password"
              value={loginPassword}
              onChange={(e) => setLoginPassword(e.target.value)}
              placeholder="Enter password"
              required
            />
          </label>
          <button className="new-chat-btn" type="submit" disabled={authLoading}>
            {authLoading ? "Signing in..." : "Sign In"}
          </button>
        </form>
      </div>
    );
  }

  const access = currentUser.access || {};

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <h1>{botId.toUpperCase()} Chatbot</h1>
          <span className={`status-pill ${health?.status === "ok" ? "ok" : "warn"}`}>
            {health ? health.status : "checking..."}
          </span>
        </div>

        <div className="user-card">
          <div>
            <div className="user-name">{currentUser.name}</div>
            <div className="muted user-email">{currentUser.email}</div>
          </div>
          <button className="logout-btn" onClick={handleLogout} title="Sign out">
            Sign out
          </button>
        </div>

        <button className="new-chat-btn" onClick={handleNewChat}>
          + New Conversation
        </button>

        <button
          className={`test-results-btn ${viewMode === "my-access" ? "active" : ""}`}
          onClick={() => {
            setError("");
            setViewMode("my-access");
          }}
        >
          My Access
          <span className="test-count-pill">L{access.role_level ?? "?"}</span>
        </button>

        {access.is_super_admin && (
          <button
            className={`test-results-btn ${viewMode === "test-results" ? "active" : ""}`}
            onClick={handleOpenTestResults}
          >
            Test Results
            {testRun?.total > 0 && (
              <span className="test-count-pill">
                {testRun.passed}/{testRun.total}
              </span>
            )}
          </button>
        )}

        <div className="conv-list">
          {conversations.length === 0 ? (
            <p className="muted empty-hint">No conversations yet.</p>
          ) : (
            conversations.map((conv) => (
              <div
                key={conv.conversation_id}
                className={`conv-item ${conv.conversation_id === activeConvId && viewMode === "chat" ? "active" : ""}`}
                onClick={() => handleSelectConversation(conv.conversation_id)}
              >
                <span className="conv-title">{conv.title}</span>
                <button
                  className="delete-btn"
                  title="Delete conversation"
                  onClick={(e) => handleDeleteConversation(e, conv.conversation_id)}
                >
                  ×
                </button>
              </div>
            ))
          )}
        </div>

        {health && health.status !== "offline" && (
          <div className="health-footer">
            <div>Ollama: {health.ollama_available ? "Connected" : "Offline"}</div>
            <div>MongoDB: {health.mongodb_available ? "Connected" : "Offline"}</div>
            <div>RAG Chunks: {health.indexed_chunks}</div>
          </div>
        )}
      </aside>

      <main className="chat-main">
        <div className="messages">
          {viewMode === "my-access" ? (
            <div className="access-panel">
              <h2>My Access</h2>
              <div className="access-grid">
                <div className="access-card">
                  <div className="muted">Roles</div>
                  <strong>{(access.roles || []).join(", ") || "None"}</strong>
                </div>
                <div className="access-card">
                  <div className="muted">Row Scope</div>
                  <strong>{access.row_scope || "Unknown"}</strong>
                </div>
                <div className="access-card">
                  <div className="muted">User Fields</div>
                  <strong>{access.user_fields_scope || "Basic"}</strong>
                </div>
              </div>

              <div className="access-section">
                <h3>Allowed Collections ({(access.allowed_collections || []).length})</h3>
                <div className="chip-list">
                  {(access.allowed_collections || []).map((c) => (
                    <span key={c} className="badge pass">
                      {c}
                    </span>
                  ))}
                </div>
              </div>

              <div className="access-section">
                <h3>Blocked Collections ({(access.blocked_collections || []).length})</h3>
                <div className="chip-list">
                  {(access.blocked_collections || []).map((c) => (
                    <span key={c} className="badge fail">
                      {c}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          ) : viewMode === "test-results" ? (
            <>
              <div className="test-run-banner">
                <div>
                  <strong>Automated Query Suite</strong>
                  {testRun?.run_at && (
                    <span className="muted">
                      {" "}
                      • {new Date(testRun.run_at).toLocaleString()}
                    </span>
                  )}
                </div>
                <div className="test-run-actions">
                  {testRun && (
                    <span
                      className={`badge ${
                        testRun.passed === testRun.total && testRun.total > 0 ? "pass" : "fail"
                      }`}
                    >
                      {testRun.passed}/{testRun.total} Passed
                    </span>
                  )}
                  <button className="refresh-tests-btn" onClick={handleOpenTestResults}>
                    Refresh
                  </button>
                </div>
              </div>

              {!testRun || !testRun.results?.length ? (
                <div className="welcome">
                  <h2>No test run results found yet</h2>
                  <p>
                    Run <code>npm run test:queries</code> in the terminal, then click Refresh.
                  </p>
                </div>
              ) : (
                testRun.results.map((item) => (
                  <div key={item.id} className="test-case-thread">
                    <div className="message-row user">
                      <div className="bubble">
                        <span className="badge test-id-badge">{item.id}</span>
                        <p className="bubble-text">{item.question}</p>
                      </div>
                    </div>
                    <div className="message-row assistant">
                      <div className="bubble">
                        <div className="bubble-meta">
                          <span className={`badge ${item.passed ? "pass" : "fail"}`}>
                            {item.passed ? "PASS" : "FAIL"}
                          </span>
                          {item.category && (
                            <span className="badge category">{item.category}</span>
                          )}
                          <span className="muted test-elapsed">{item.elapsed_s}s</span>
                        </div>
                        {!item.passed && item.failures?.length > 0 && (
                          <div className="test-failure-note">
                            {item.failures.join(" • ")}
                          </div>
                        )}
                        <MarkdownMessage content={item.answer} />
                        {item.data?.chart && <ChartCard chart={item.data.chart} />}
                        {item.data?.table && <DataTable table={item.data.table} />}
                        {item.sources?.length > 0 && (
                          <div className="sources">
                            {item.sources.map((s) => (
                              <span key={s.chunk_id} className="source-chip">
                                {s.chunk_id}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                ))
              )}
            </>
          ) : (
            <>
              {messages.length === 0 && (
                <div className="welcome">
                  <h2>Ask {botId.toUpperCase()} about your dashboard data or docs</h2>
                  <p>
                    Try asking: <code>How many projects are there?</code> or{" "}
                    <code>Show projects grouped by status</code>
                  </p>
                </div>
              )}

              {messages.map((msg, idx) => {
                const isDenied =
                  msg.role === "assistant" &&
                  typeof msg.content === "string" &&
                  msg.content.startsWith("Access denied:");
                return (
                  <div key={idx} className={`message-row ${msg.role}`}>
                    <div className={`bubble ${isDenied ? "denied-bubble" : ""}`}>
                      {msg.category && <span className="badge category">{msg.category}</span>}
                      {msg.role === "assistant" ? (
                        <MarkdownMessage content={msg.content} />
                      ) : (
                        <p className="bubble-text">{msg.content}</p>
                      )}
                      {msg.data?.chart && <ChartCard chart={msg.data.chart} />}
                      {msg.data?.table && <DataTable table={msg.data.table} />}
                      {msg.sources?.length > 0 && (
                        <div className="sources">
                          {msg.sources.map((s) => (
                            <span key={s.chunk_id} className="source-chip">
                              {s.chunk_id}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}

              {loading && (
                <div className="message-row assistant">
                  <div className="bubble muted">Thinking...</div>
                </div>
              )}
            </>
          )}
        </div>

        {error && <div className="error-banner">{error}</div>}

        <form className="composer" onSubmit={handleSubmit}>
          <div className="composer-options">
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={includeChart}
                onChange={(e) => setIncludeChart(e.target.checked)}
              />
              Include chart
            </label>
            {includeChart && (
              <select value={chartType} onChange={(e) => setChartType(e.target.value)}>
                <option value="bar">Bar</option>
                <option value="line">Line</option>
                <option value="pie">Pie</option>
              </select>
            )}
          </div>
          <div className="composer-row">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question..."
              disabled={loading}
            />
            <button type="submit" disabled={loading || !input.trim()}>
              Send
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}
