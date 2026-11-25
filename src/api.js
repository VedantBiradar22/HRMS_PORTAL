const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export function getToken() {
  return localStorage.getItem("hrms_token") || "";
}

export function setToken(token) {
  if (token) localStorage.setItem("hrms_token", token);
  else localStorage.removeItem("hrms_token");
}

export async function apiRequest(path, options = {}) {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

export const loginUser = (email, password) =>
  apiRequest("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });

export const getEmployeeById = (employeeId) =>
  apiRequest(`/api/employees/${Number(employeeId)}`);

export const updateEmployee = (employeeId, payload) =>
  apiRequest(`/api/employees/${Number(employeeId)}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const getLeaveBalance = (employeeId, totalAnnualLeaves = 18) =>
  apiRequest(`/api/leaves/balance/${Number(employeeId)}?total_annual_leaves=${Number(totalAnnualLeaves)}`);

export const deleteLeave = (leaveId) =>
  apiRequest(`/api/leaves/${Number(leaveId)}`, { method: "DELETE" });

export const markAttendance = (employeeId, status = "Present", recordDate) => {
  const dateStr = recordDate || new Date().toISOString().slice(0, 10);
  return apiRequest("/api/attendance/", {
    method: "POST",
    body: JSON.stringify({
      employee_id: Number(employeeId),
      record_date: dateStr,
      status,
    }),
  });
};

export const getAttendanceByEmployee = (employeeId) =>
  apiRequest(`/api/attendance/${Number(employeeId)}`);