import { useState } from "react";
import { Sparkles, ExternalLink, ShieldCheck, Compass } from "lucide-react";
import ChatInterface from "../components/ChatInterface.jsx";

export default function ChatPage() {
  const [aboutOpen, setAboutOpen] = useState(false);

  return (
    <div className="sundarbans-page-wrapper">
      <div className="chat-page">
        <div className="page-intro">
          <div className="eyebrow">
            <span className="eyebrow-dot" />
            <span>THE INTELLIGENCE OF SUNDARBANS HOUSE</span>
          </div>
          <h1>Explore. Discover. <span>Understand.</span></h1>
          <p className="hero-subtitle">
            Your intelligent companion for everything about Sundarbans House at IIT Madras BS.
          </p>
        </div>

        <ChatInterface />

        <div className="page-footer-info">
          <div className="info-pill">
            <ShieldCheck size={14} />
            <span>Connected to official knowledge base</span>
          </div>
          <button className="text-link-button" onClick={() => setAboutOpen(true)}>
            About Sundarbans Ecosystem & Design
          </button>
        </div>
      </div>

      {/* About Modal */}
      {aboutOpen && (
        <div className="modal-backdrop" onClick={() => setAboutOpen(false)}>
          <div className="settings-modal about-modal" onClick={e => e.stopPropagation()} role="dialog" aria-label="About Sundarbans House">
            <div className="modal-header">
              <div className="modal-title">
                <Compass size={18} />
                <span>Sundarbans — Where Nature Meets Intelligence</span>
              </div>
              <button className="modal-close" onClick={() => setAboutOpen(false)} aria-label="Close modal">
                ✕
              </button>
            </div>
            <div className="modal-body about-body">
              <p>
                <strong>Sundarbans House</strong> represents community, resilience, biodiversity, and academic excellence within the IIT Madras BS Degree program.
              </p>
              <h3>Design & Architecture</h3>
              <p>
                This redesigned interface is inspired by the serene mangrove ecosystem, winding river tributaries, mist, and deep forest greens of the Sundarbans. Built with React, CSS variables, and advanced RAG vector search integration.
              </p>
              <div className="modal-footer-actions">
                <a className="external-site-btn" href="https://sundarbans.iitmbs.org/" target="_blank" rel="noreferrer">
                  Visit Official Sundarbans House Portal <ExternalLink size={14} />
                </a>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
