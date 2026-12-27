import { useEffect, useState } from 'react';
import MiniChart from './MiniChart';

const AI = import.meta.env.VITE_AI_URL || 'http://localhost:8000';

// The day's summary from AstraDB, always shown together with its chart.
export default function SummaryPanel({ deviceId }) {
  const [summaries, setSummaries] = useState([]);
  const [error, setError] = useState('');

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const q = deviceId ? '?deviceId=' + encodeURIComponent(deviceId) + '&' : '?';
        const r = await fetch(AI + '/api/compliance/summaries' + q + 'limit=7').then((x) => x.json());
        if (!alive) return;
        setSummaries(r.summaries || []);
        setError('');
      } catch {
        if (alive) setError('AI service unreachable');
      }
    };
    load();
    const t = setInterval(load, 30000);
    return () => { alive = false; clearInterval(t); };
  }, [deviceId]);

  const ordered = [...summaries].sort((a, b) => String(a.date).localeCompare(String(b.date)));
  const latest = ordered[ordered.length - 1];

  const chart = ordered.length
    ? {
        title: 'Dust — daily mean (µg/m³)',
        x: ordered.map((s) => String(s.date).slice(5)),
        series: [{ name: 'Dust mean µg/m³', values: ordered.map((s) => Number(s.dustMean) || 0) }],
        note: 'one point per daily summary in AstraDB'
      }
    : null;

  return (
    <section className="panel">
      <div className="panel__head">
        <h2>Daily summary<span className="hi">दैनिक सारांश</span></h2>
        <span style={{ fontFamily: 'var(--mono)', fontSize: 10, opacity: .75 }}>AstraDB</span>
      </div>
      <div className="panel__body scroll-body">
        {error && <p className="notice">{error}</p>}
        {!latest ? (
          <p className="empty">No daily summary yet — one is written at the end of each day.</p>
        ) : (
          <>
            <MiniChart spec={chart} height={150} />
            <p className="alert__text" style={{ marginTop: 10 }}>{latest.summary}</p>
            <div className="verdict__stats" style={{ marginTop: 6 }}>
              {latest.date} · verdict {latest.verdict} · {latest.breachCycles ?? 0} breach / {latest.watchCycles ?? 0} watch cycles
            </div>
          </>
        )}
      </div>
    </section>
  );
}
