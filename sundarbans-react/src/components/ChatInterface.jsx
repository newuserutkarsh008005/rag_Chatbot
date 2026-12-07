import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, Bot, Check, Copy, ExternalLink, LoaderCircle, Plus, RotateCcw, Sparkles, User, AlertCircle } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const STORAGE_KEY = "sundarbans-chat-session-v1";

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
function citationNumber(id) {
  return Number(String(id).replace(/\D/g, ""));
}
function AnswerText({ answer, sources }) {
  const sourceIds = useMemo(() => new Set((sources || []).map(s => s.id)), [sources]);
  const components = {
    p: ({ children }) => <p>{children}</p>,
    a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}</a>
  };
  // Replace backend citation markers with compact source links.
  const rendered = (answer || "").replace(/[【\[]S(\d+)[】\]]/g, (_, n) => {
    const id = `S${n}`;
    return sourceIds.has(id) ? `[${id}](#source-${id})` : `(${id})`;
  });
  return <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{rendered}</ReactMarkdown>;
}

export default function ChatInterface() {
  const [session, setSession] = useState(loadSession);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const bottomRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  }, [session]);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [session.messages, loading]);

  const messages = session.messages;
  const historyForApi = messages.slice(-8).map(({ role, content }) => ({ role, content }));

  function startNewChat() {
    setSession({ conversationId: makeId(), messages: [] });
    setError("");
    setInput("");
    inputRef.current?.focus();
  }

  async function sendQuestion(question, priorMessages = messages) {
    const clean = question.trim();
    if (!clean || loading) return;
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
      setSession(current => ({
        ...current,
        conversationId: data.conversation_id || current.conversationId,
        messages: [...nextMessages, assistantMessage]
      }));
    } catch (err) {
      setError(err.message || "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  function retryLast() {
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

  const suggestions = [
    "Who is the current Secretary?",
    "What activities does Sundarbans House organise?",
    "Tell me about the House team."
  ];

  return (
    <section className="chat-card" aria-label="Sundarbans House chat">
      <div className="chat-toolbar">
        <div className="assistant-status">
          <span className="assistant-avatar"><Bot size={18} /></span>
          <span><strong>Sundarbans Assistant</strong><small><i /> Ready to help</small></span>
        </div>
        <button className="new-chat-button" onClick={startNewChat} disabled={loading}>
          <Plus size={15} /> New chat
        </button>
      </div>

      <div className="conversation" aria-live="polite">
        {messages.length === 0 ? (
          <div className="welcome-state">
            <div className="welcome-icon"><MessageIcon /></div>
            <h2>Start a conversation</h2>
            <p>I'm here to help you find information about Sundarbans House.</p>
            <div className="suggestion-list">
              {suggestions.map(item => (
                <button key={item} onClick={() => sendQuestion(item)} disabled={loading}>
                  {item}<ArrowUp size={14} />
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="message-list">
            {messages.map(message => (
              <article className={`message-row ${message.role}`} key={message.id}>
                <div className={`message-avatar ${message.role}`}>
                  {message.role === "assistant" ? <Bot size={17} /> : <User size={16} />}
                </div>
                <div className="message-body">
                  <div className="message-label">{message.role === "assistant" ? "Sundarbans Assistant" : "You"}</div>
                  <div className="message-content">
                    {message.role === "assistant"
                      ? <AnswerText answer={message.content} sources={message.sources} />
                      : <p>{message.content}</p>}
                  </div>
                  {message.role === "assistant" && (
                    <>
                      <div className="message-tools">
                        <button onClick={() => copyAnswer(message)} aria-label="Copy answer">
                          {copied === message.id ? <Check size={14} /> : <Copy size={14} />}
                          {copied === message.id ? "Copied" : "Copy"}
                        </button>
                      </div>
                      {message.sources?.length > 0 && (
                        <div className="sources-block">
                          <div className="sources-heading">SOURCES</div>
                          {message.sources.map(source => (
                            <a className="source-card" id={`source-${source.id}`} href={source.url} target="_blank" rel="noreferrer" key={`${message.id}-${source.id}`}>
                              <span className="source-id">{source.id}</span>
                              <span className="source-copy"><strong>{source.title || source.route || "Website source"}</strong><small>{source.url}</small></span>
                              <ExternalLink size={14} />
                            </a>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </article>
            ))}
            {loading && (
              <div className="message-row assistant">
                <div className="message-avatar assistant"><Bot size={17} /></div>
                <div className="message-body">
                  <div className="message-label">Sundarbans Assistant</div>
                  <div className="typing-indicator"><LoaderCircle className="spin" size={16} /> Searching House information...</div>
                </div>
              </div>
            )}
          </div>
        )}
        {error && <div className="error-message"><AlertCircle size={16} />{error}<button onClick={retryLast}><RotateCcw size={13} /> Retry</button></div>}
        <div ref={bottomRef} />
      </div>

      <form className="composer" onSubmit={submit}>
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
          {loading ? <LoaderCircle className="spin" size={18} /> : <ArrowUp size={19} />}
        </button>
      </form>
      <div className="composer-hint">Press Enter to send · Shift + Enter for a new line</div>
    </section>
  );
}

function MessageIcon() {
  return <Sparkles size={22} />;
}
