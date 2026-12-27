import { useEffect, useState } from 'react';
import LiveDevice from './components/LiveDevice';
import './App.css';

const API = import.meta.env.VITE_API_URL || 'http://localhost:5000';

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('dustmon_token') || '');
  const [user, setUser] = useState(null);
  const [mode, setMode] = useState('login');
  const [form, setForm] = useState({ name: '', email: '', password: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return;
    fetch(API + '/api/auth/me', { headers: { Authorization: 'Bearer ' + token } })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((d) => setUser(d.user))
      .catch(() => {
        localStorage.removeItem('dustmon_token');
        setToken('');
      });
  }, [token]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const r = await fetch(API + '/api/auth/' + (mode === 'login' ? 'login' : 'register'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form)
      });
      const d = await r.json();
      if (!r.ok) throw Error(d.error || 'Unable to sign in');
      localStorage.setItem('dustmon_token', d.token);
      setToken(d.token);
      setUser(d.user);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const logout = () => {
    localStorage.removeItem('dustmon_token');
    setToken('');
    setUser(null);
  };

  if (token && user) return <LiveDevice token={token} user={user} onLogout={logout} />;

  return (
    <>
      <div className="tricolor"><span /><span /><span /></div>
      <main className="auth">
        <div className="brand" style={{ marginBottom: 18, textAlign: 'center' }}>
          <div className="hi" style={{ fontSize: 22, fontWeight: 700, color: 'var(--navy)' }}>
            धूल एवं गैस निगरानी केंद्र
          </div>
          <div style={{ fontFamily: 'var(--mono)', fontSize: 10.5, letterSpacing: 2, color: 'var(--muted)', marginTop: 4 }}>
            DUST &amp; GAS MONITORING CENTRE
          </div>
        </div>

        <section className="authcard">
          <div className="eyebrow">CUSTOMER PORTAL · ग्राहक पोर्टल</div>
          <h1>{mode === 'login' ? 'Welcome back' : 'Create your account'}</h1>
          <p>Sign in to connect your monitor and view sensor data.</p>
          <form onSubmit={submit}>
            {mode === 'register' && (
              <label>
                Your name
                <input required minLength="2" value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </label>
            )}
            <label>
              Email address
              <input required type="email" value={form.email} placeholder="you@example.com"
                onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </label>
            <label>
              Password
              <input required minLength="8" type="password" value={form.password}
                placeholder="At least 8 characters"
                onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </label>
            {error && <p className="error">{error}</p>}
            <button type="submit" disabled={busy}>
              {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
            </button>
          </form>
          <p className="switch">
            {mode === 'login' ? 'New to Dust Monitor? ' : 'Already registered? '}
            <button className="link" type="button"
              onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(''); }}>
              {mode === 'login' ? 'Create account' : 'Sign in'}
            </button>
          </p>
        </section>

        <p className="authfoot">Connect your device · Understand your environment</p>
      </main>
    </>
  );
}
