const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

export function getAuthHeaders() {
  const token = localStorage.getItem('hrms_token');
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...getAuthHeaders(),
      ...(options.headers || {}),
    },
  });

  if (res.status === 204) return null;

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const message =
      (typeof data?.detail === 'string' && data.detail) ||
      (Array.isArray(data?.detail) && data.detail[0]?.msg) ||
      `Request failed (${res.status})`;
    throw new Error(message);
  }
  return data;
}

export const api = {
  login: (payload) =>
    request('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  forgotPassword: (payload) =>
    request('/api/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  resetPasswordOtp: (payload) =>
    request('/api/auth/reset-password-otp', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getEmployees: () => request('/api/employees/'),
  getEmployee: (employeeId) => request(`/api/employees/${employeeId}`),
  createEmployee: (payload) =>
    request('/api/employees/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateEmployee: (employeeId, payload) =>
    request(`/api/employees/${employeeId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  getLeaves: () => request('/api/leaves/'),
  applyLeave: (payload) =>
    request('/api/leaves/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateLeaveStatus: (leaveId, status) =>
    request(`/api/leaves/${leaveId}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),
  getLeaveBalance: (employeeId) => request(`/api/leaves/balance/${employeeId}`),
  deleteLeave: (leaveId) =>
    request(`/api/leaves/${leaveId}`, {
      method: 'DELETE',
    }),

  generatePayroll: (payload) =>
    request('/api/payroll/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getPayroll: (employeeId) => request(`/api/payroll/${employeeId}`),

  markAttendance: (payload) =>
    request('/api/attendance/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getAttendance: (employeeId) => request(`/api/attendance/${employeeId}`),
  getAllAttendance: () => request('/api/attendance/'),
};