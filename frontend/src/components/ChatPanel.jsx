import { useEffect, useRef, useState } from 'react';
import MiniChart from './MiniChart';

const AI = import.meta.env.VITE_AI_URL || 'http://localhost:8000';

const STARTERS = [
  'What were the readings in the last 5 minutes?',
  'What was the dust yesterday?',
  'What is PM2.5?'
];

export default function ChatPanel({ deviceId }) {
  const [messages, setMessages] = useState([
    { role: 'bot', text: 'Ask me about your air: yesterday, this month, or what a term means.' }
  ]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const logRef = useRef(null);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [messages]);

  const ask = async (question) => {
    const q = (question ?? text).trim();
    if (!q || busy) return;
    setText('');
    setMessages((m) => [...m, { role: 'user', text: q }]);
    setBusy(true);
    try {
      const r = await fetch(AI + '/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: q, deviceId: deviceId || null })
      });
      const d = await r.json();
      setMessages((m) => [
        ...m,
        { role: 'bot', text: d.answer || 'No answer.', sources: d.sources || [], chart: d.chart || null }
      ]);
    } catch {
      setMessages((m) => [
        ...m,
        { role: 'bot', text: 'The assistant is not reachable. Is the AI service running on port 8000?' }
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel">
      <div className="panel__head">
        <h2>
          Sahayak · assistant
          <span className="hi">सहायक</span>
        </h2>
      </div>
      <div className="panel__body">
        <div className="chatlog" ref={logRef}>
          {messages.map((m, i) => (
            <div key={i}>
              <div className={'msg ' + (m.role === 'user' ? 'user' : 'bot')}>{m.text}</div>
              {m.chart && (
                <div className="msg bot" style={{ maxWidth: '100%', background: '#fff', border: '1px solid var(--line)' }}>
                  <MiniChart spec={m.chart} height={130} />
                </div>
              )}
              {m.sources && m.sources.length > 0 && (
                <div className="msg bot sources">source: {m.sources.slice(0, 3).join(' · ')}</div>
              )}
            </div>
          ))}
        </div>

        <form className="chatform" onSubmit={(e) => { e.preventDefault(); ask(); }}>
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Ask about your dust, gas or compliance…"
            disabled={busy}
          />
          <button className="primary" type="submit" disabled={busy || !text.trim()}>
            {busy ? '…' : 'Ask'}
          </button>
        </form>

        <div className="chat-starters">
          {STARTERS.map((s) => (
            <button key={s} type="button" onClick={() => ask(s)} disabled={busy}>
              {s}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
