import { useEffect, useRef, useState } from 'react';
import { DustMonDevice } from '../lib/dustmon-ble';
import CompliancePanel from './CompliancePanel';
import ChatPanel from './ChatPanel';
import MiniChart from './MiniChart';
import SummaryPanel from './SummaryPanel';

const API = import.meta.env.VITE_API_URL || 'http://localhost:5000';

async function api(path, token, options = {}) {
  const r = await fetch(API + path, {
    ...options,
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token, ...options.headers }
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'Request failed');
  return data;
}

function dustTag(v) {
  if (v == null) return null;
  if (v < 100) return ['GOOD', 't-good'];
  if (v < 250) return ['MODERATE', 't-mod'];
  if (v < 400) return ['HIGH', 't-high'];
  return ['SEVERE', 't-bad'];
}

function gasTag(v) {
  if (v == null) return null;
  if (v < 5) return ['CLEAN', 't-good'];
  if (v < 20) return ['LITTLE', 't-mod'];
  if (v < 50) return ['DETECTED', 't-high'];
  return ['SEVERE', 't-bad'];
}

export default function LiveDevice({ token, user, onLogout }) {
  const dev = useRef(null);
  const [status, setStatus] = useState('disconnected');
  const [deviceId, setDeviceId] = useState('');
  const [reading, setReading] = useState(null);
  const [live, setLive] = useState([]);   // rolling window for the live chart
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const d = await api('/api/devices', token);
      if (d.devices[0]) setDeviceId(d.devices[0].deviceId);
    } catch (e) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
    const client = new DustMonDevice((s, d) => {
      setStatus(s);
      if (s === 'bad-frame') setError(d || 'Invalid frame');
    });
    dev.current = client;

    const off = client.onReading(async (r) => {
      setReading(r);
      setLive((prev) => [...prev.slice(-39), { t: new Date().toLocaleTimeString().slice(0, 8), dust: r.dustUgm3, gas: r.gasPct ?? 0 }]);
      setError('');
      try {
        await api('/api/ingest', token, {
          method: 'POST',
          body: JSON.stringify({
            deviceId: client.deviceName,
            dustUgm3: r.dustUgm3,
            gasPct: r.gasPct,
            tempC: r.tempC,
            rhPct: r.rhPct,
            seq: r.seq,
            warmingUp: r.warmingUp
          })
        });
      } catch (e) {
        setError(e.message);
      }
    });

    return () => { off(); client.disconnect(); };
  }, [token]);

  useEffect(() => {
    if (status === 'reading') {
      const t = setTimeout(load, 1000);
      return () => clearTimeout(t);
    }
  }, [status]);

  const connect = async () => {
    setBusy(true);
    setError('');
    try {
      const d = await dev.current.requestAndConnect();
      const id = d.name || 'Dust Monitor';
      setDeviceId(id);
      await api('/api/devices/register', token, { method: 'POST', body: JSON.stringify({ deviceId: id, name: id }) });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const disconnect = () => dev.current?.disconnect();

  const tiles = [
    ['Dust', reading?.dustUgm3, 'µg/m³', dustTag(reading?.dustUgm3), 0],
    ['Gas', reading?.gasPct, '%', gasTag(reading?.gasPct), 0],
    ['Temperature', reading?.tempC, '°C', null, 1],
    ['Humidity', reading?.rhPct, '%', null, 0]
  ];

  return (
    <div className="shell">
      <div className="tricolor"><span /><span /><span /></div>

      <header className="railhead">
        <div className="railhead__seal">DM</div>
        <div className="railhead__title">
          <div className="hi">धूल एवं गैस निगरानी केंद्र</div>
          <div className="en">Dust &amp; Gas Monitoring Centre · Customer Portal</div>
        </div>
        <div className="railhead__user">
          <span>Welcome, <b>{user.name}</b></span>
          <button className="ghost" onClick={onLogout}>Sign out</button>
        </div>
      </header>

      <main className="portal">
        {!DustMonDevice.supported && (
          <p className="notice">Web Bluetooth needs Chrome or Edge on localhost or HTTPS. It is not supported by Firefox or Safari.</p>
        )}
        {error && <p className="error">{error}</p>}

        <div className="cols">
          {/* ---------- left: device ---------- */}
          <div>
            <section className="panel">
              <div className="panel__head">
                <h2>Device link<span className="hi">उपकरण कड़ी</span></h2>
              </div>
              <div className="panel__body connect">
                <div className="connect__state">
                  <span className={'dot ' + (status === 'reading' || status === 'connected' ? 'on' : '')} />
                  <div>
                    <b style={{ fontSize: 13.5 }}>
                      {status === 'reading' ? 'Receiving live data'
                        : status === 'connected' ? 'Device connected'
                        : status === 'connecting' ? 'Connecting…'
                        : status === 'choosing' ? 'Choose a device…'
                        : status === 'reconnecting' ? 'Reconnecting…'
                        : status}
                    </b>
                    <div className="connect__meta">{deviceId || 'No device selected'} · Bluetooth LE</div>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button className="primary" onClick={connect} disabled={busy || !DustMonDevice.supported}>
                    {busy ? 'Connecting…' : 'Scan & connect'}
                  </button>
                  {status !== 'disconnected' && <button className="ghost" onClick={disconnect}>Disconnect</button>}
                </div>
              </div>
            </section>

            <section className="tiles" style={{ marginBottom: 18 }}>
              {tiles.map(([label, value, unit, tag, digits]) => (
                <article className="tile" key={label}>
                  <div className="tile__label">{label}</div>
                  <div className="tile__value">
                    {value == null ? '—' : Number(value).toFixed(digits)}
                    <small>{unit}</small>
                  </div>
                  {tag && <span className={'tile__tag ' + tag[1]}>{tag[0]}</span>}
                </article>
              ))}
            </section>

            <section className="panel">
              <div className="panel__head">
                <h2>Live readings<span className="hi">तत्काल रीडिंग</span></h2>
                <span style={{ fontFamily: 'var(--mono)', fontSize: 10, opacity: .75 }}>
                  last {live.length} readings
                </span>
              </div>
              <div className="panel__body">
                {live.length < 2 ? (
                  <p className="empty">Waiting for readings — connect the device to start the chart.</p>
                ) : (
                  <MiniChart
                    height={150}
                    spec={{
                      title: 'Dust (µg/m³) and gas (%) — rolling window',
                      x: live.map((p) => p.t),
                      series: [
                        { name: 'Dust µg/m³', values: live.map((p) => p.dust) },
                        { name: 'Gas %', values: live.map((p) => p.gas) }
                      ],
                      note: 'live, from the Bluetooth stream'
                    }}
                  />
                )}
              </div>
            </section>

            <SummaryPanel deviceId={deviceId} />
          </div>

          {/* ---------- right: compliance + chat ---------- */}
          <div className="col-right">
            <CompliancePanel deviceId={deviceId} />
            <ChatPanel deviceId={deviceId} />
          </div>
        </div>

        <p className="foot">
          Prototype measurements are sensor readings, not certified regulatory measurements.
        </p>
      </main>
    </div>
  );
}
