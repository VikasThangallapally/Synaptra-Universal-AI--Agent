import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ACCESS_TOKEN_KEY,
  USER_EMAIL_KEY,
  apiRequest,
  clearSession,
  saveSession,
} from "./api.js";

const PASSWORD_PATTERN = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{12,128}$/;
const SUGGESTIONS = [
  "Explain a complex idea simply",
  "Help me plan my next project",
  "Write a thoughtful first draft",
];

function Icon({ name, size = 17 }) {
  const paths = {
    spark: <path d="m12 2 1.7 6.3L20 10l-6.3 1.7L12 18l-1.7-6.3L4 10l6.3-1.7L12 2Z" />,
    plus: <path d="M12 5v14M5 12h14" />,
    send: <path d="m5 12 14-7-5 14-2.2-5.8L5 12Zm6.8 1.2L19 5" />,
    edit: <><path d="m15 5 4 4" /><path d="m4 20 4.2-.8L19 8.4 15.6 5 4.8 15.8 4 20Z" /></>,
    pin: <><path d="m16 3 5 5-4 1-3 4-2-2-4 3-1-1 3-4-2-2 4-3 1-4Z" /><path d="m9 15-5 6" /></>,
    trash: <><path d="M4 7h16M10 11v6M14 11v6" /><path d="m6 7 1 14h10l1-14M9 7V4h6v3" /></>,
    logout: <><path d="M10 17l5-5-5-5M15 12H3" /><path d="M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7" /></>,
    arrow: <><path d="M7 17 17 7M7 7h10v10" /></>,
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" /></>,
    moon: <path d="M20.8 13A8.8 8.8 0 0 1 11 3.2 9 9 0 1 0 20.8 13Z" />,
  };
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths[name]}
    </svg>
  );
}

function Brand({ compact = false }) {
  return (
    <a className={`brand${compact ? " brand-compact" : ""}`} href="/" aria-label="Synaptra home">
      <span className="brand-symbol"><img className="brand-mark" src="/favicon.svg" alt="" /></span>
      <span className="brand-name">Synaptra</span>
    </a>
  );
}

function ThemeToggle({ theme, onToggle }) {
  const nextTheme = theme === "dark" ? "light" : "dark";
  return (
    <button
      className="theme-toggle"
      type="button"
      aria-label={`Switch to ${nextTheme} mode`}
      aria-pressed={theme === "light"}
      title={`Switch to ${nextTheme} mode`}
      onClick={onToggle}
    >
      <Icon name={theme === "dark" ? "sun" : "moon"} size={17} />
    </button>
  );
}

function AIAura({ small = false }) {
  return (
    <div className={`ai-aura${small ? " ai-aura-small" : ""}`} aria-hidden="true">
      <div className="aura-halo aura-halo-one" />
      <div className="aura-halo aura-halo-two" />
      <div className="aura-orbit aura-orbit-one"><i /></div>
      <div className="aura-orbit aura-orbit-two"><i /></div>
      <div className="aura-core"><Icon name="spark" size={small ? 24 : 38} /></div>
    </div>
  );
}

function AuthScreen({ onAuthenticated, theme, onToggleTheme }) {
  const [mode, setMode] = useState("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [resetCode, setResetCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const registering = mode === "register";
  const resetting = mode === "forgot" || mode === "forgot-confirm";
  const confirmingReset = mode === "forgot-confirm";

  async function submit(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const cleanEmail = email.trim().toLowerCase();
      if (mode === "forgot") {
        const response = await apiRequest("/api/v1/auth/password-reset/request", {
          method: "POST",
          body: JSON.stringify({ email: cleanEmail }),
        }, undefined, false);
        setMode("forgot-confirm");
        setNotice(response.detail);
        return;
      } else if (confirmingReset) {
        const response = await apiRequest("/api/v1/auth/password-reset/confirm", {
          method: "POST",
          body: JSON.stringify({
            email: cleanEmail,
            code: resetCode,
            new_password: password,
          }),
        }, undefined, false);
        setMode("login");
        setPassword("");
        setResetCode("");
        setNotice(response.detail);
        return;
      } else if (registering) {
        if (!fullName.trim()) throw new Error("Please enter your name.");
        if (!PASSWORD_PATTERN.test(password)) {
          throw new Error("Use 12-128 characters with uppercase, lowercase, and a number.");
        }
        await apiRequest("/api/v1/auth/register", {
          method: "POST",
          body: JSON.stringify({ full_name: fullName.trim(), email: cleanEmail, password }),
        }, undefined, false);
      }
      const tokens = await apiRequest("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: cleanEmail, password }),
      }, undefined, false);
      saveSession(tokens, cleanEmail);
      onAuthenticated(cleanEmail);
    } catch (requestError) {
      setError(requestError.message || "Unable to sign in.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className={`auth-page${registering ? " auth-registering" : ""}`}>
      <section className="auth-story">
        <Brand />
        <ThemeToggle theme={theme} onToggle={onToggleTheme} />
        <div className="auth-story-content">
          <div className="story-kicker">
            <span />{registering ? "A new way to think" : "Your thoughts, in good company"}
          </div>
          {registering
            ? <h1>Step into the<br />world of <em>AI.</em></h1>
            : <h1>Make space<br />for <em>what’s next.</em></h1>}
          <p>
            {registering
              ? "A thoughtful workspace to explore ideas, work through challenges, and turn inspiration into action."
              : "Think clearly, explore boldly, and turn your next idea into something real."}
          </p>
          <AIAura />
        </div>
        <div className="ai-showcase" aria-hidden="true">
          <div className="showcase-orbit">
            <span className="showcase-ring showcase-ring-one" />
            <span className="showcase-ring showcase-ring-two" />
            <span className="showcase-node showcase-node-one" />
            <span className="showcase-node showcase-node-two" />
            <div className="showcase-core"><Icon name="spark" size={30} /></div>
          </div>
          <div className="showcase-insight">
            <span className="showcase-eyebrow">YOUR IDEAS, IN MOTION</span>
            <strong>Curiosity leads<br /><em>somewhere new.</em></strong>
            <div className="showcase-pills"><span>Explore</span><span>Create</span><span>Understand</span></div>
          </div>
        </div>
        <div className="story-footnote">
          {registering ? "Your ideas have room to grow." : "A workspace for the way you think."}
        </div>
      </section>

      <section className="auth-panel">
        <div className="auth-panel-top"><span>{registering ? "Your AI workspace" : "Personal AI workspace"}</span><span className="auth-panel-mark"><Icon name="spark" size={14} /></span></div>
        <div className="auth-form-wrap">
          <p className="section-overline">{resetting ? "ACCOUNT RECOVERY" : registering ? "START YOUR JOURNEY" : "WELCOME BACK"}</p>
          <h2>{resetting ? confirmingReset ? "Choose a new password" : "Reset your password" : registering ? "Create your account" : "Sign in to continue"}</h2>
          <p className="auth-intro">
            {resetting
              ? confirmingReset
                ? "Enter the SMS code sent to your verified phone and choose a new password."
                : "We’ll send a one-time code to the verified phone number linked to your account."
              : registering
              ? "Set up your personal workspace and discover what you can do with AI."
              : "Your conversations are right where you left them."}
          </p>

          {!resetting && (
            <div className="auth-tabs" role="tablist" aria-label="Account options">
              <button type="button" className={!registering ? "selected" : ""} onClick={() => { setMode("login"); setError(""); setNotice(""); }}>Sign in</button>
              <button type="button" className={registering ? "selected" : ""} onClick={() => { setMode("register"); setError(""); setNotice(""); }}>Create account</button>
            </div>
          )}

          <form className="auth-form" onSubmit={submit}>
            {registering && (
              <label className="form-field">
                <span>Your name</span>
                <input autoComplete="name" maxLength="255" value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Enter your name" required />
              </label>
            )}
            <label className="form-field">
              <span>Email address</span>
              <input autoComplete="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" readOnly={confirmingReset} required />
            </label>
            {confirmingReset && (
              <label className="form-field">
                <span>SMS verification code</span>
                <input autoComplete="one-time-code" inputMode="numeric" value={resetCode} onChange={(event) => setResetCode(event.target.value)} placeholder="Enter the code" required />
              </label>
            )}
            {(!resetting || confirmingReset) && (
              <label className="form-field">
                <span>{confirmingReset ? "New password" : "Password"}</span>
                <input autoComplete={registering || confirmingReset ? "new-password" : "current-password"} type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder={confirmingReset ? "Choose a new password" : "Enter your password"} required />
              </label>
            )}
            {(registering || confirmingReset) && <p className="password-note">12-128 characters, with uppercase, lowercase, and a number.</p>}
            {error && <p className="form-error" role="alert">{error}</p>}
            {notice && <p className="form-notice" role="status">{notice}</p>}
            <button className="primary-button auth-submit" type="submit" disabled={busy}>
              <span>{busy ? "One moment…" : mode === "forgot" ? "Send SMS code" : confirmingReset ? "Reset password" : registering ? "Create account" : "Sign in"}</span>
              <Icon name="arrow" size={17} />
            </button>
          </form>
          {mode === "login" && <button className="auth-text-button forgot-password-link" type="button" onClick={() => { setMode("forgot"); setPassword(""); setError(""); setNotice(""); }}>Forgot password?</button>}
          {confirmingReset && <button className="auth-text-button" type="button" onClick={() => { setMode("forgot"); setResetCode(""); setError(""); setNotice(""); }}>Resend SMS code</button>}
          {resetting && <button className="auth-text-button" type="button" onClick={() => { setMode("login"); setError(""); setNotice(""); }}>Back to sign in</button>}
          {!resetting && <p className="privacy-note">Your account is private to you.</p>}
        </div>
      </section>
    </main>
  );
}

function PhoneSecurityDialog({ onClose, onUnauthorized }) {
  const [phoneNumber, setPhoneNumber] = useState("");
  const [code, setCode] = useState("");
  const [codeSent, setCodeSent] = useState(false);
  const [verified, setVerified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    apiRequest("/api/v1/auth/me", {}, onUnauthorized)
      .then((account) => {
        if (!active) return;
        setPhoneNumber(account.phone_number || "");
        setVerified(account.phone_verified);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message || "Could not load phone security.");
      });
    return () => { active = false; };
  }, [onUnauthorized]);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const path = codeSent ? "/api/v1/auth/phone/verify" : "/api/v1/auth/phone/send-verification";
      const body = codeSent ? { phone_number: phoneNumber, code } : { phone_number: phoneNumber };
      const response = await apiRequest(path, {
        method: "POST",
        body: JSON.stringify(body),
      }, onUnauthorized);
      if (codeSent) {
        setVerified(true);
        setNotice(response.detail);
      } else {
        setCodeSent(true);
        setNotice("Enter the code sent to your phone.");
      }
    } catch (requestError) {
      setError(requestError.message || "Could not update phone security.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="phone-security-dialog" role="dialog" aria-modal="true" aria-labelledby="phone-security-title">
        <button className="dialog-close" type="button" onClick={onClose} aria-label="Close phone security">×</button>
        <p className="section-overline">ACCOUNT SECURITY</p>
        <h2 id="phone-security-title">Phone security</h2>
        <p className="auth-intro">Verify a phone number to use it for password recovery SMS.</p>
        {verified ? (
          <div className="phone-verified">
            <p className="form-notice" role="status">Verified phone: {phoneNumber}</p>
            <p className="password-note">This number is linked to your account for password recovery.</p>
          </div>
        ) : (
          <form className="auth-form phone-security-form" onSubmit={submit}>
            <label className="form-field">
              <span>Phone number (international format)</span>
              <input
                autoComplete="tel"
                type="tel"
                value={phoneNumber}
                onChange={(event) => setPhoneNumber(event.target.value)}
                placeholder="+14155550123"
                pattern="\\+[1-9][0-9]{7,14}"
                required
              />
            </label>
            {codeSent && (
              <label className="form-field">
                <span>SMS verification code</span>
                <input autoComplete="one-time-code" inputMode="numeric" value={code} onChange={(event) => setCode(event.target.value)} required />
              </label>
            )}
            {error && <p className="form-error" role="alert">{error}</p>}
            {notice && <p className="form-notice" role="status">{notice}</p>}
            <button className="primary-button auth-submit" type="submit" disabled={busy}>
              <span>{busy ? "One moment…" : codeSent ? "Verify phone" : "Send SMS code"}</span>
              <Icon name="arrow" size={17} />
            </button>
          </form>
        )}
        {verified && <button className="primary-button dialog-done" type="button" onClick={onClose}>Done</button>}
      </section>
    </div>
  );
}

function HistoryGroup({ title, items, activeId, onOpen, onRename, onTogglePin, onDelete }) {
  if (!items.length) return null;
  return (
    <section className="history-group">
      <h2>{title}</h2>
      <div className="history-items">
        {items.map((conversation) => (
          <div className={`history-row${conversation.id === activeId ? " current" : ""}`} key={conversation.id}>
            <button className="history-open" type="button" title={conversation.title} onClick={() => onOpen(conversation)}>
              {conversation.is_pinned && <span className="pinned-indicator" aria-hidden="true"><Icon name="pin" size={12} /></span>}
              <span>{conversation.title || "New conversation"}</span>
            </button>
            <div className="history-actions">
              <button type="button" aria-label={`Rename ${conversation.title}`} title="Rename" onClick={() => onRename(conversation)}><Icon name="edit" size={14} /></button>
              <button type="button" aria-label={conversation.is_pinned ? `Unpin ${conversation.title}` : `Pin ${conversation.title}`} title={conversation.is_pinned ? "Unpin" : "Pin"} onClick={() => onTogglePin(conversation)}><Icon name="pin" size={14} /></button>
              <button type="button" className="delete-action" aria-label={`Delete ${conversation.title}`} title="Delete" onClick={() => onDelete(conversation)}><Icon name="trash" size={14} /></button>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

function Sidebar({
  user,
  conversations,
  activeId,
  onNewChat,
  onOpen,
  onRename,
  onTogglePin,
  onDelete,
  onSignOut,
  historyError,
}) {
  const pinned = conversations.filter((conversation) => conversation.is_pinned);
  const recent = conversations.filter((conversation) => !conversation.is_pinned);
  return (
    <aside className="workspace-sidebar">
      <Brand compact />
      <button className="new-chat-button" type="button" onClick={onNewChat}>
        <Icon name="plus" size={17} /> New conversation
      </button>
      <nav className="conversation-nav" aria-label="Conversations">
        <HistoryGroup title="Pinned" items={pinned} {...{ activeId, onOpen, onRename, onTogglePin, onDelete }} />
        <HistoryGroup title="Recent" items={recent} {...{ activeId, onOpen, onRename, onTogglePin, onDelete }} />
        {!conversations.length && <p className="history-empty">{historyError || "Your conversations will appear here."}</p>}
        {historyError && conversations.length > 0 && <p className="history-error">{historyError}</p>}
      </nav>
      <div className="sidebar-account">
        <div className="account-avatar">{user.slice(0, 1).toUpperCase()}</div>
        <div className="account-details"><strong>{user}</strong><span>Personal workspace</span></div>
        <button className="signout-button" type="button" aria-label="Sign out" title="Sign out" onClick={onSignOut}><Icon name="logout" size={16} /></button>
      </div>
    </aside>
  );
}

function MessageBubble({ message }) {
  const sources = Array.isArray(message.metadata?.sources) ? message.metadata.sources : [];
  return (
    <article className={`message-card ${message.role}`}>
      {message.role === "assistant" && <div className="assistant-mark"><Icon name="spark" size={15} /></div>}
      <div className="message-body">
        {message.pending
          ? <div className="thinking"><span /><span /><span /></div>
          : message.role === "assistant"
            ? <div className="markdown-body"><ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown></div>
            : <p className="user-text">{message.content}</p>}
        {!!sources.length && (
          <div className="message-sources">
            {sources.map((source, index) => {
              const label = source.title || source.filename || source.url || `Source ${index + 1}`;
              if (source.url) {
                let href;
                try {
                  const parsed = new URL(source.url);
                  if (parsed.protocol === "https:" || parsed.protocol === "http:") href = parsed.href;
                } catch {
                  href = undefined;
                }
                if (href) {
                  return (
                    <a
                      key={`${href}-${index}`}
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {label}
                      <Icon name="arrow" size={12} />
                    </a>
                  );
                }
              }
              return <span key={`${label}-${index}`}>{label}{Number.isInteger(source.page) ? ` · page ${source.page}` : ""}</span>;
            })}
          </div>
        )}
      </div>
    </article>
  );
}

function EmptyConversation({ onSuggestion }) {
  return (
    <div className="empty-conversation">
      <AIAura small />
      <h1>Where should we begin?</h1>
      <p>Bring a question, a half-formed idea, or a problem worth solving.</p>
      <div className="suggestion-grid">
        {SUGGESTIONS.map((suggestion) => (
          <button key={suggestion} type="button" onClick={() => onSuggestion(suggestion)}>
            <span>{suggestion}</span><Icon name="arrow" size={14} />
          </button>
        ))}
      </div>
    </div>
  );
}

function ConversationComposer({ onSend, busy }) {
  const [draft, setDraft] = useState("");
  const textareaRef = useRef(null);

  function submit(event) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || busy) return;
    setDraft("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
    onSend(message);
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form.requestSubmit();
    }
  }

  function resize(event) {
    event.currentTarget.style.height = "auto";
    event.currentTarget.style.height = `${Math.min(event.currentTarget.scrollHeight, 180)}px`;
  }

  return (
    <form className="composer" onSubmit={submit}>
      <textarea
        ref={textareaRef}
        rows="1"
        maxLength="10000"
        aria-label="Message"
        placeholder="Ask anything…"
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onInput={resize}
        onKeyDown={handleKeyDown}
      />
      <div className="composer-controls">
        <span>Shift + Enter for a new line</span>
        <button className="send-button" type="submit" disabled={busy || !draft.trim()} aria-label="Send message">
          {busy ? <span className="send-spinner" /> : <Icon name="send" size={18} />}
        </button>
      </div>
    </form>
  );
}

export default function App() {
  const [theme, setTheme] = useState("dark");
  const [user, setUser] = useState(() => (
    sessionStorage.getItem(ACCESS_TOKEN_KEY)
      ? sessionStorage.getItem(USER_EMAIL_KEY) || "Your account"
      : ""
  ));
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [isLoadingConversation, setIsLoadingConversation] = useState(false);
  const [phoneSecurityOpen, setPhoneSecurityOpen] = useState(false);
  const messagesRef = useRef(null);
  const sendingRef = useRef(false);

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const handleUnauthorized = useCallback(() => {
    clearSession();
    setUser("");
    setConversations([]);
    setActiveId(null);
    setMessages([]);
  }, []);

  const loadHistory = useCallback(async () => {
    if (!user) return;
    setHistoryError("");
    try {
      const history = await apiRequest("/api/v1/history", {}, handleUnauthorized);
      setConversations(history);
    } catch (error) {
      setHistoryError(error.message || "Could not load conversations.");
    }
  }, [handleUnauthorized, user]);

  useEffect(() => {
    if (user) void loadHistory();
  }, [loadHistory, user]);

  useEffect(() => {
    if (messagesRef.current) {
      messagesRef.current.scrollTop = messagesRef.current.scrollHeight;
    }
  }, [messages]);

  const signOut = useCallback(() => {
    clearSession();
    setUser("");
    setConversations([]);
    setActiveId(null);
    setMessages([]);
  }, []);

  async function sendMessage(content) {
    if (sendingRef.current || !content.trim()) return;
    sendingRef.current = true;
    setBusy(true);
    const userMessage = { id: crypto.randomUUID(), role: "user", content };
    const pendingId = crypto.randomUUID();
    setMessages((current) => [
      ...current,
      userMessage,
      { id: pendingId, role: "assistant", content: "", pending: true },
    ]);

    try {
      const response = await apiRequest("/api/v1/chat", {
        method: "POST",
        body: JSON.stringify({
          message: content,
          conversation_id: activeId,
          mode: "auto",
        }),
      }, handleUnauthorized);
      setActiveId(response.conversation_id);
      setMessages((current) => current.map((message) => (
        message.id === pendingId
          ? {
            ...message,
            content: response.response || "The assistant returned an empty response.",
            pending: false,
            metadata: { sources: response.sources || [] },
          }
          : message
      )));
      void loadHistory();
    } catch (error) {
      setMessages((current) => current.map((message) => (
        message.id === pendingId
          ? { ...message, content: `Could not get a reply: ${error.message}`, pending: false }
          : message
      )));
    } finally {
      sendingRef.current = false;
      setBusy(false);
    }
  }

  async function openConversation(conversation) {
    if (sendingRef.current) return;
    setIsLoadingConversation(true);
    try {
      const savedMessages = await apiRequest(
        `/api/v1/history/${encodeURIComponent(conversation.id)}/messages`,
        {},
        handleUnauthorized,
      );
      setMessages(savedMessages.map((message) => ({
        ...message,
        metadata: message.metadata || {},
      })));
      setActiveId(conversation.id);
    } catch (error) {
      setHistoryError(error.message || "Could not open this conversation.");
    } finally {
      setIsLoadingConversation(false);
    }
  }

  function startNewConversation() {
    if (sendingRef.current) return;
    setActiveId(null);
    setMessages([]);
    setHistoryError("");
  }

  async function renameConversation(conversation) {
    const title = window.prompt("Rename conversation", conversation.title || "");
    if (title === null) return;
    try {
      await apiRequest(`/api/v1/history/${encodeURIComponent(conversation.id)}`, {
        method: "PATCH",
        body: JSON.stringify({ title }),
      }, handleUnauthorized);
      await loadHistory();
    } catch (error) {
      setHistoryError(error.message || "Could not rename this conversation.");
    }
  }

  async function togglePin(conversation) {
    try {
      await apiRequest(`/api/v1/history/${encodeURIComponent(conversation.id)}`, {
        method: "PATCH",
        body: JSON.stringify({ is_pinned: !conversation.is_pinned }),
      }, handleUnauthorized);
      await loadHistory();
    } catch (error) {
      setHistoryError(error.message || "Could not update this conversation.");
    }
  }

  async function deleteConversation(conversation) {
    if (!window.confirm(`Delete “${conversation.title}” and its messages?`)) return;
    try {
      await apiRequest(`/api/v1/history/${encodeURIComponent(conversation.id)}`, {
        method: "DELETE",
      }, handleUnauthorized);
      if (activeId === conversation.id) {
        setActiveId(null);
        setMessages([]);
      }
      await loadHistory();
    } catch (error) {
      setHistoryError(error.message || "Could not delete this conversation.");
    }
  }

  if (!user) {
    return (
      <AuthScreen
        onAuthenticated={setUser}
        theme={theme}
        onToggleTheme={() => setTheme((current) => current === "dark" ? "light" : "dark")}
      />
    );
  }

  const activeConversation = conversations.find((item) => item.id === activeId);
  return (
    <main className="workspace">
      <Sidebar
        user={user}
        conversations={conversations}
        activeId={activeId}
        onNewChat={startNewConversation}
        onOpen={openConversation}
        onRename={renameConversation}
        onTogglePin={togglePin}
        onDelete={deleteConversation}
        onSignOut={signOut}
        historyError={historyError}
      />
      <section className="chat-workspace">
        <header className="workspace-header">
          <div className="mobile-brand"><Brand compact /></div>
          <div className="active-conversation-title">
            {activeConversation?.title || (activeId ? "Conversation" : "New conversation")}
          </div>
          <div className="header-account">
            <button className="phone-security-button" type="button" onClick={() => setPhoneSecurityOpen(true)}>Phone security</button>
            <span className="header-avatar">{user.slice(0, 1).toUpperCase()}</span>
            <ThemeToggle
              theme={theme}
              onToggle={() => setTheme((current) => current === "dark" ? "light" : "dark")}
            />
            <button type="button" onClick={signOut}>Sign out</button>
          </div>
        </header>

        {phoneSecurityOpen && (
          <PhoneSecurityDialog
            onClose={() => setPhoneSecurityOpen(false)}
            onUnauthorized={handleUnauthorized}
          />
        )}

        <div className="conversation-content" ref={messagesRef} aria-live="polite">
          {isLoadingConversation && <div className="conversation-loading"><span />Opening conversation…</div>}
          {!messages.length && !isLoadingConversation && <EmptyConversation onSuggestion={sendMessage} />}
          {!!messages.length && (
            <div className="message-thread">
              {messages.map((message) => <MessageBubble key={message.id} message={message} />)}
            </div>
          )}
        </div>

        <div className="composer-area">
          <ConversationComposer onSend={sendMessage} busy={busy} />
          <p className="composer-footnote">AI can make mistakes. Check important information.</p>
        </div>
      </section>
    </main>
  );
}
