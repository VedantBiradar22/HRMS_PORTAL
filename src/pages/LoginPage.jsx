import React, { useState } from 'react';
import { api } from '../api';

export default function LoginPage({ onLoginSuccess, notify }) {
  const [mode, setMode] = useState('login'); // 'login' | 'forgot' | 'reset'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [otp, setOtp] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleLogin(e) {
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

  async function handleSendOtp(e) {
    e.preventDefault();
    if (!email.trim()) {
      notify('Please enter your registered email.', 'error');
      return;
    }
    setLoading(true);
    try {
      const res = await api.forgotPassword({ email: email.trim() });
      notify(res?.message || 'OTP sent to your registered email.', 'success');
      setMode('reset');
    } catch (err) {
      notify(err.message || 'Failed to send OTP.', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function handleResetByOtp(e) {
    e.preventDefault();
    if (!email.trim() || !otp.trim() || !newPassword.trim()) {
      notify('Enter email, OTP, and a new password.', 'error');
      return;
    }
    setLoading(true);
    try {
      const res = await api.resetPasswordOtp({
        email: email.trim(),
        otp: otp.trim(),
        new_password: newPassword,
      });
      notify(res?.message || 'Password updated.', 'success');
      setPassword('');
      setOtp('');
      setNewPassword('');
      setMode('login');
    } catch (err) {
      notify(err.message || 'OTP verification failed.', 'error');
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
              {mode === 'login' && 'Sign in with your HR/Admin or Employee account'}
              {mode === 'forgot' && 'Request a 6-digit OTP to reset your password'}
              {mode === 'reset' && 'Enter the OTP sent to your email and set a new password'}
            </p>
          </div>
        </div>

        {mode === 'login' && (
          <form onSubmit={handleLogin} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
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
            <button type="submit" className="btn btn-primary" disabled={loading} style={{ marginTop: 4 }}>
              {loading ? 'Signing in...' : 'Sign In'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setMode('forgot')}
            >
              Forgot Password? Reset with OTP
            </button>
          </form>
        )}

        {mode === 'forgot' && (
          <form onSubmit={handleSendOtp} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="form-group">
              <label className="form-label">Registered Email</label>
              <input
                type="email"
                className="input"
                placeholder="name@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Sending OTP...' : 'Send OTP'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setMode('login')}
            >
              Back to Sign In
            </button>
          </form>
        )}

        {mode === 'reset' && (
          <form onSubmit={handleResetByOtp} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="form-group">
              <label className="form-label">Email</label>
              <input
                type="email"
                className="input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">6-Digit OTP</label>
              <input
                type="text"
                className="input tabular"
                placeholder="Enter 6-digit OTP"
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">New Password</label>
              <input
                type="password"
                className="input"
                placeholder="Enter new password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Resetting...' : 'Reset Password'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setMode('forgot')}
            >
              Resend OTP
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setMode('login')}
            >
              Back to Sign In
            </button>
          </form>
        )}
      </div>
    </div>
  );
}