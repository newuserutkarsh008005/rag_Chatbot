import ChatInterface from "../components/ChatInterface.jsx";

export default function ChatPage() {
  return (
    <section className="chat-page">
      <div className="page-intro">
        <div className="eyebrow"><span className="eyebrow-dot" /> HOUSE INFORMATION ASSISTANT</div>
        <h1>How can I help you<br /><span>today?</span></h1>
        <p>Ask questions about Sundarbans House, its team, activities, events and resources.</p>
      </div>
      <ChatInterface />
      <p className="privacy-note">Answers are generated from indexed Sundarbans House website content and may not cover every page.</p>
    </section>
  );
}
