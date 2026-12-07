import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, Bot, Check, Copy, ExternalLink, LoaderCircle, Plus, RotateCcw, User, AlertCircle, Moon, Sun, Settings, Volume2, VolumeX, X, Leaf, Shield, Compass, ChevronRight, Waves } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const STORAGE_KEY = "sundarbans-chat-session-nature-v3";
const SETTINGS_KEY = "sundarbans-chat-settings-nature-v3";

const LOADING_MESSAGES = [
  "Exploring the knowledge of Sundarbans...",
  "Following the river of information...",
  "Finding relevant House references...",
  "Consulting mangrove archives...",
  "Preparing your comprehensive answer..."
];

const SUGGESTED_PROMPTS = [
  { title: "House Secretary", prompt: "Who is the current Secretary of Sundarbans House?", icon: Compass },
  { title: "Activities & Events", prompt: "What activities and events does Sundarbans House organise?", icon: Waves },
  { title: "House Team", prompt: "Tell me about the Sundarbans House core team and representatives.", icon: User },
  { title: "House Heritage", prompt: "Explain the heritage and history of Sundarbans House.", icon: Leaf }
];

function makeId() {
  return globalThis.crypto?.randomUUID?.() || `session-${Date.now()}`;
}

function loadSession() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY));
    if (parsed && Array.isArray(parsed.messages)) return parsed;
  } catch {}
  return { conversationId: makeId(), messages: [] };
}

function loadSettings() {
  try {
    const saved = JSON.parse(localStorage.getItem(SETTINGS_KEY));
    if (saved) return saved;
  } catch {}
  return {
    theme: window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light",
    soundEnabled: false,
    reducedMotion: false,
  };
}

function AnswerText({ answer, sources }) {
  const sourceIds = useMemo(() => new Set((sources || []).map(s => s.id)), [sources]);
  const components = {
    p: ({ children }) => <p>{children}</p>,
    a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}</a>
  };
  const rendered = (answer || "").replace(/[【\[]S(\d+)[】\]]/g, (_, n) => {
    const id = `S${n}`;
    return sourceIds.has(id) ? `[${id}](#source-${id})` : `(${id})`;
  });
  return <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{rendered}</ReactMarkdown>;
}

export default function ChatInterface() {
  const [session, setSession] = useState(() => loadSession());
  const [settings, setSettings] = useState(() => loadSettings());
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadingMsgIdx, setLoadingMsgIdx] = useState(0);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [splashVisible, setSplashVisible] = useState(true);

  const bottomRef = useRef(null);
  const inputRef = useRef(null);
  const audioCtxRef = useRef(null);

  useEffect(() => {
    const timer = setTimeout(() => setSplashVisible(false), 1200);
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  }, [session]);

  useEffect(() => {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
    if (settings.theme === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
  }, [settings]);

  useEffect(() => {
    let interval;
    if (loading) {
      interval = setInterval(() => {
        setLoadingMsgIdx(prev => (prev + 1) % LOADING_MESSAGES.length);
      }, 2200);
    }
    return () => clearInterval(interval);
  }, [loading]);

  useEffect(() => {
    if (session.messages.length > 0 || loading) {
      const container = bottomRef.current?.parentElement;
      if (container) {
        container.scrollTo({
          top: container.scrollHeight,
          behavior: settings.reducedMotion ? "auto" : "smooth"
        });
      }
    }
  }, [session.messages, loading, settings.reducedMotion]);

  function playWaterChime() {
    if (!settings.soundEnabled) return;
    try {
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (!AudioContext) return;
      if (!audioCtxRef.current) audioCtxRef.current = new AudioContext();
      const ctx = audioCtxRef.current;
      if (ctx.state === "suspended") ctx.resume();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(329.63, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(659.25, ctx.currentTime + 0.3);
      gain.gain.setValueAtTime(0.06, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.7);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.7);
    } catch {}
  }

  function startNewChat() {
    setSession({ conversationId: makeId(), messages: [] });
    setError("");
    setInput("");
    playWaterChime();
    inputRef.current?.focus();
  }

  async function sendQuestion(question, priorMessages = session.messages) {
    const clean = question.trim();
    if (!clean || loading) return;
    playWaterChime();
    const userMessage = { id: makeId(), role: "user", content: clean, createdAt: Date.now() };
    const nextMessages = [...priorMessages, userMessage];
    setSession(current => ({ ...current, messages: nextMessages }));
    setInput("");
    setError("");
    setLoading(true);

    try {
      const history = priorMessages.slice(-8).map(({ role, content }) => ({ role, content }));
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: clean,
          conversation_id: session.conversationId,
          history,
          top_k: 5
        })
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || data.message || `Request failed (${response.status})`);
      const assistantMessage = {
        id: makeId(),
        role: "assistant",
        content: data.answer || "I couldn't generate an answer for that question.",
        sources: Array.isArray(data.sources) ? data.sources : [],
        createdAt: Date.now()
      };
      playWaterChime();
      setSession(current => ({
        ...current,
        conversation_id: data.conversation_id || current.conversation_id,
        messages: [...nextMessages, assistantMessage]
      }));
    } catch (err) {
      setError(err.message || "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  function retryLast() {
    const messages = session.messages;
    const lastUserIndex = [...messages].map(m => m.role).lastIndexOf("user");
    if (lastUserIndex < 0 || loading) return;
    const question = messages[lastUserIndex].content;
    const prior = messages.slice(0, lastUserIndex);
    setSession(current => ({ ...current, messages: prior }));
    sendQuestion(question, prior);
  }

  async function copyAnswer(message) {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(message.id);
      window.setTimeout(() => setCopied(""), 1600);
    } catch {
      setError("Could not copy to clipboard in this browser.");
    }
  }

  function submit(e) {
    e.preventDefault();
    sendQuestion(input);
  }

  return (
    <>
      {/* Splash Screen */}
      {splashVisible && (
        <div className="splash-screen" aria-hidden="true">
          <div className="splash-content">
            <div className="splash-emblem">
              <Leaf size={28} />
            </div>
            <h1>SUNDARBANS HOUSE</h1>
            <p>Where Nature Meets Intelligence</p>
            <div className="splash-progress"><div className="splash-bar" /></div>
          </div>
        </div>
      )}

      {/* Settings Modal */}
      {settingsOpen && (
        <div className="modal-backdrop" onClick={() => setSettingsOpen(false)}>
          <div className="settings-modal" onClick={e => e.stopPropagation()} role="dialog" aria-label="Interactive Settings">
            <div className="modal-header">
              <div className="modal-title">
                <Settings size={18} />
                <span>Interactive Settings</span>
              </div>
              <button className="modal-close" onClick={() => setSettingsOpen(false)} aria-label="Close settings">
                <X size={18} />
              </button>
            </div>
            <div className="modal-body">
              <div className="setting-item">
                <div className="setting-info">
                  <strong>Appearance Theme</strong>
                  <span>Light or dark mode</span>
                </div>
                <div className="theme-switcher">
                  <button className={settings.theme === "light" ? "active" : ""} onClick={() => setSettings(s => ({ ...s, theme: "light" }))}>
                    <Sun size={14} /> Light
                  </button>
                  <button className={settings.theme === "dark" ? "active" : ""} onClick={() => setSettings(s => ({ ...s, theme: "dark" }))}>
                    <Moon size={14} /> Dark
                  </button>
                </div>
              </div>

              <div className="setting-item">
                <div className="setting-info">
                  <strong>Audio Feedback</strong>
                  <span>Play gentle chime on interaction</span>
                </div>
                <button className={`toggle-pill ${settings.soundEnabled ? "on" : ""}`} onClick={() => setSettings(s => ({ ...s, soundEnabled: !s.soundEnabled }))}>
                  {settings.soundEnabled ? <Volume2 size={15} /> : <VolumeX size={15} />}
                  <span>{settings.soundEnabled ? "Enabled" : "Muted"}</span>
                </button>
              </div>

              <div className="setting-item">
                <div className="setting-info">
                  <strong>Reduced Motion</strong>
                  <span>Minimize transitions for accessibility</span>
                </div>
                <button className={`toggle-pill ${settings.reducedMotion ? "on" : ""}`} onClick={() => setSettings(s => ({ ...s, reducedMotion: !s.reducedMotion }))}>
                  <span>{settings.reducedMotion ? "Reduced" : "Standard"}</span>
                </button>
              </div>

              <button className="danger-button" onClick={() => { startNewChat(); setSettingsOpen(false); }}>
                Clear Conversation & Restart
              </button>
            </div>
          </div>
        </div>
      )}

      <section className="chat-card" aria-label="Sundarbans House chat">
        <div className="chat-toolbar">
          <div className="assistant-status">
            <div className="assistant-avatar">
              <Bot size={20} />
              <span className="avatar-pulse" />
            </div>
            <div>
              <strong>Sundarbans Assistant</strong>
              <small>Mangrove AI Active</small>
            </div>
          </div>
          <div className="toolbar-actions">
            <button className="toolbar-icon-button" onClick={() => setSettingsOpen(true)} title="Settings" aria-label="Open settings">
              <Settings size={18} />
            </button>
            <button className="new-chat-button" onClick={startNewChat} disabled={loading} title="Start new conversation">
              <Plus size={16} /> <span>New chat</span>
            </button>
          </div>
        </div>

        <div className="conversation" aria-live="polite">
          {session.messages.length === 0 ? (
            <div className="welcome-state">
              <div className="welcome-icon-wrap">
                <Leaf size={32} />
              </div>
              <span className="eyebrow-chip">SUNDARBANS HOUSE AI</span>
              <h2>Where Nature Meets Intelligence</h2>
              <p>Ask anything about Sundarbans House, its team, activities, events and resources.</p>

              <div className="suggestion-grid">
                {SUGGESTED_PROMPTS.map((item, idx) => {
                  const IconComp = item.icon;
                  return (
                    <button key={idx} className="suggestion-card" onClick={() => sendQuestion(item.prompt)} disabled={loading}>
                      <div className="suggestion-icon"><IconComp size={16} /></div>
                      <div className="suggestion-text">
                        <strong>{item.title}</strong>
                        <span>{item.prompt}</span>
                      </div>
                      <ChevronRight size={14} className="suggestion-arrow" />
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="message-list">
              {session.messages.map(message => (
                <article className={`message-row ${message.role}`} key={message.id}>
                  <div className={`message-avatar ${message.role}`}>
                    {message.role === "assistant" ? <Bot size={18} /> : <User size={18} />}
                  </div>
                  <div className="message-body">
                    <div className="message-header-row">
                      <span className="message-label">{message.role === "assistant" ? "Sundarbans Assistant" : "You"}</span>
                      <span className="message-time">
                        {new Date(message.createdAt || Date.now()).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </div>
                    <div className="message-content">
                      {message.role === "assistant"
                        ? <AnswerText answer={message.content} sources={message.sources} />
                        : <p>{message.content}</p>}
                    </div>
                    {message.role === "assistant" && (
                      <div className="assistant-footer-zone">
                        <div className="message-tools">
                          <button onClick={() => copyAnswer(message)} aria-label="Copy answer">
                            {copied === message.id ? <Check size={13} /> : <Copy size={13} />}
                            {copied === message.id ? "Copied" : "Copy"}
                          </button>
                        </div>
                        {message.sources?.length > 0 && (
                          <div className="sources-block">
                            <div className="sources-heading">
                              <Waves size={12} /> VERIFIED SOURCES ({message.sources.length})
                            </div>
                            <div className="sources-grid">
                              {message.sources.map(source => (
                                <a className="source-card" id={`source-${source.id}`} href={source.url} target="_blank" rel="noreferrer" key={`${message.id}-${source.id}`}>
                                  <span className="source-id">{source.id}</span>
                                  <span className="source-copy">
                                    <strong>{source.title || source.route || "Website source"}</strong>
                                    <small>{source.url}</small>
                                  </span>
                                  <ExternalLink size={13} />
                                </a>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </article>
              ))}
              {loading && (
                <div className="message-row assistant">
                  <div className="message-avatar assistant"><Bot size={18} /></div>
                  <div className="message-body">
                    <div className="message-header-row">
                      <span className="message-label">Sundarbans Assistant</span>
                    </div>
                    <div className="typing-box">
                      <div className="mangrove-loader-emblem">
                        <div className="ripple-dot d1" />
                        <div className="ripple-dot d2" />
                      </div>
                      <span className="typing-text">{LOADING_MESSAGES[loadingMsgIdx]}</span>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
          {error && (
            <div className="error-message">
              <AlertCircle size={16} />
              <span>{error}</span>
              <button onClick={retryLast}><RotateCcw size={13} /> Retry</button>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <form className="composer" onSubmit={submit}>
          <div className="composer-inner">
            <textarea
              ref={inputRef}
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(e); } }}
              placeholder="Ask anything about Sundarbans House..."
              rows={1}
              disabled={loading}
              aria-label="Your question"
            />
            <button className="send-button" type="submit" disabled={!input.trim() || loading} aria-label="Send message">
              {loading ? <LoaderCircle className="spin" size={18} /> : <ArrowUp size={18} />}
            </button>
          </div>
          <div className="composer-footer-row">
            <span className="composer-hint">Press Enter to send · Shift + Enter for newline</span>
            <span className="secure-badge"><Shield size={12} /> Verified RAG</span>
          </div>
        </form>
      </section>
    </>
  );
}
