import React, { useState } from 'react';
import { api } from '../api';

export default function LoginPage({ onLoginSuccess, notify }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!email.trim() || !password.trim()) {
      notify('Please enter both email and password.', 'error');
      return;
    }
    setLoading(true);
    try {
      const data = await api.login({ email: email.trim(), password });
      const token = data?.access_token || data?.token || 'session-active';
      const rawUser = data?.user || data || {};
      const user = {
        name: rawUser.name || email.split('@')[0],
        email: rawUser.email || email.trim(),
        role: String(rawUser.role || 'employee').toLowerCase(),
        employee_id: rawUser.employee_id ?? rawUser.id ?? null,
        department: rawUser.department || '',
        salary: rawUser.salary ?? 0,
      };
      localStorage.setItem('hrms_token', token);
      localStorage.setItem('hrms_user', JSON.stringify(user));
      notify(`Signed in as ${user.role.toUpperCase()}.`, 'success');
      onLoginSuccess(user);
    } catch (err) {
      notify(err.message || 'Invalid credentials.', 'error');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-screen">
      <div className="login-card">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 22 }}>
          <div className="brand-mark">HR</div>
          <div>
            <h1 style={{ fontSize: 19, fontWeight: 700 }}>HRMS Portal</h1>
            <p style={{ fontSize: 12.5, color: 'var(--text-muted)' }}>
              Sign in with your Admin or Employee account
            </p>
          </div>
        </div>
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="form-group">
            <label className="form-label">Work Email</label>
            <input
              type="email"
              className="input"
              placeholder="name@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div className="form-group">
            <label className="form-label">Password</label>
            <input
              type="password"
              className="input"
              placeholder="Enter your password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <button type="submit" className="btn btn-primary" disabled={loading} style={{ marginTop: 6 }}>
            {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>
      </div>
    </div>
  );
}