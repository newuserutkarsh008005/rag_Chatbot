import { Navigate, Route, Routes } from "react-router-dom";
import { MessageCircle, ExternalLink, Sparkles } from "lucide-react";
import ChatPage from "./pages/ChatPage.jsx";

export default function App() {
  return (
    <div className="app-shell">
      <header className="site-header">
        <a className="brand" href="/" aria-label="Sundarbans House home">
          <span className="brand-mark">S</span>
          <span className="brand-copy">
            <strong>Sundarbans House</strong>
            <small>IIT Madras BS Degree</small>
          </span>
        </a>
        <nav className="header-actions">
          <a className="site-link" href="https://sundarbans.iitmbs.org/" target="_blank" rel="noreferrer">
            Official website <ExternalLink size={14} />
          </a>
        </nav>
      </header>

      <main className="main-content">
        <Routes>
          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="*" element={<Navigate to="/chat" replace />} />
        </Routes>
      </main>

      <footer className="site-footer">
        <span><Sparkles size={14} /> AI-powered information assistant</span>
        <span>Verify important information with official House sources.</span>
      </footer>
    </div>
  );
}
