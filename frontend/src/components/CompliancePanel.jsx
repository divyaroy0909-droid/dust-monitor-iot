import { useEffect, useState } from 'react';

const AI = import.meta.env.VITE_AI_URL || 'http://localhost:8000';

export default function CompliancePanel({ deviceId }) {
  const [status, setStatus] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [error, setError] = useState('');

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const q = deviceId ? '?deviceId=' + encodeURIComponent(deviceId) : '';
        const [s, a] = await Promise.all([
          fetch(AI + '/api/compliance/status').then((r) => r.json()),
          fetch(AI + '/api/compliance/alerts' + q).then((r) => r.json())
        ]);
        if (!alive) return;
        setStatus(s);
        setAlerts(a.alerts || []);
        setError('');
      } catch {
        if (alive) setError('AI service unreachable at ' + AI);
      }
    };
    load();
    const t = setInterval(load, 8000);
    return () => { alive = false; clearInterval(t); };
  }, [deviceId]);

  const dev = (status?.devices || []).find((d) => d.deviceId === deviceId) || (status?.devices || [])[0];
  const verdict = dev?.verdict || 'NO_DATA';
  const stats = dev?.stats || {};

  return (
    <section className="panel">
      <div className="panel__head">
        <h2>
          Compliance monitor
          <span className="hi">अनुपालन निगरानी</span>
        </h2>
        <span style={{ fontFamily: 'var(--mono)', fontSize: 10, opacity: .75 }}>
          every {status?.intervalSec ?? 20}s · window {status?.windowMin ?? 1}m
        </span>
      </div>
      <div className="panel__body">
        {error && <p className="notice">{error}</p>}

        <div className="verdict">
          <div>
            <div className="verdict__label">Current verdict</div>
            <div className={'verdict__value v-' + verdict}>{verdict.replace('_', ' ')}</div>
          </div>
          <div className="verdict__stats">
            dust mean {stats.dustMean ?? '—'} µg/m³ · max {stats.dustMax ?? '—'}
            <br />
            gas mean {stats.gasMean ?? '—'}% · n {stats.n ?? 0}
          </div>
        </div>

        {dev?.narrative && <p className="alert__text" style={{ marginBottom: 12 }}>{dev.narrative}</p>}

        <div className="verdict__label" style={{ marginBottom: 6 }}>Alerts</div>
        {alerts.length === 0 ? (
          <p className="empty">No alerts yet — readings are within limits.</p>
        ) : (
          <ul className="alerts">
            {alerts.slice(0, 6).map((a, i) => (
              <li className={'alert ' + (a.severity || 'high')} key={a.createdAt + i}>
                <div className="alert__top">
                  <span>{a.verdict} · {a.deviceId}</span>
                  <span>{new Date(a.createdAt).toLocaleTimeString()}</span>
                </div>
                <div className="alert__text">{a.narrative || (a.reasons || []).join('; ')}</div>
              </li>
            ))}
          </ul>
        )}

      </div>
    </section>
  );
}
