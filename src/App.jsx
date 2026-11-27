import React, { useEffect, useState, useCallback } from 'react';
import { api } from './api';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import EmployeesPage from './pages/EmployeesPage';
import LeavesPage from './pages/LeavesPage';
import AttendancePage from './pages/AttendancePage';
import PayrollPage from './pages/PayrollPage';

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'employees', label: 'Employees' },
  { id: 'attendance', label: 'Attendance' },
  { id: 'leaves', label: 'Leaves' },
  { id: 'payroll', label: 'Payroll' },
];

export default function App() {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('hrms_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [activeTab, setActiveTab] = useState('dashboard');
  const [employees, setEmployees] = useState([]);
  const [leaves, setLeaves] = useState([]);
  const [attendanceLogs, setAttendanceLogs] = useState([]);
  const [lastSyncedAt, setLastSyncedAt] = useState(null);
  const [loadingData, setLoadingData] = useState(false);
  const [toasts, setToasts] = useState([]);

  const notify = useCallback((message, type = 'info') => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3500);
  }, []);

  const loadWorkspace = useCallback(async () => {
    if (!user) return;
    setLoadingData(true);
    try {
      const [empData, leaveData, attData] = await Promise.all([
        api.getEmployees().catch(() => []),
        api.getLeaves().catch(() => []),
        api
          .getAllAttendance()
          .catch(() =>
            user.employee_id ? api.getAttendance(user.employee_id).catch(() => []) : []
          ),
      ]);

      const empList = Array.isArray(empData) ? empData : [];
      setEmployees(empList);
      setLeaves(Array.isArray(leaveData) ? leaveData : []);
      setAttendanceLogs(Array.isArray(attData) ? attData : []);
      setLastSyncedAt(new Date());

      if (!user.employee_id && user.email) {
        const matched = empList.find(
          (e) => String(e.email || '').toLowerCase() === String(user.email).toLowerCase()
        );
        if (matched?.id) {
          const updated = {
            ...user,
            employee_id: matched.id,
            role: String(matched.role || user.role || 'employee').toLowerCase(),
            department: matched.department || user.department || '',
            salary: matched.salary ?? user.salary ?? 0,
          };
          setUser(updated);
          localStorage.setItem('hrms_user', JSON.stringify(updated));
        }
      }
    } finally {
      setLoadingData(false);
    }
  }, [user]);

  useEffect(() => {
    loadWorkspace();
    if (!user) return undefined;
    const interval = setInterval(() => {
      loadWorkspace();
    }, 15000);
    return () => clearInterval(interval);
  }, [loadWorkspace, user]);

  function handleLoginSuccess(loggedInUser) {
    setActiveTab('dashboard');
    setUser(loggedInUser);
  }

  function handleLogout() {
    localStorage.removeItem('hrms_token');
    localStorage.removeItem('hrms_user');
    setActiveTab('dashboard');
    setAttendanceLogs([]);
    setUser(null);
    notify('Signed out.', 'info');
  }

  if (!user) {
    return (
      <>
        <LoginPage onLoginSuccess={handleLoginSuccess} notify={notify} />
        <div className="toast-stack">
          {toasts.map((t) => (
            <div key={t.id} className={`toast ${t.type}`}>
              {t.message}
            </div>
          ))}
        </div>
      </>
    );
  }

  const role = String(user.role || 'employee').toLowerCase();
  const isAdmin = role === 'admin';
  const pageTitle = NAV_ITEMS.find((n) => n.id === activeTab)?.label || 'Dashboard';

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark">HR</div>
          <div className="brand-text">
            <div className="brand-title">HRMS</div>
            <div className="brand-sub">{isAdmin ? 'Admin Console' : 'Employee ESS'}</div>
          </div>
        </div>

        <nav className="nav-list">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${activeTab === item.id ? 'active' : ''}`}
              onClick={() => setActiveTab(item.id)}
            >
              <span className="nav-label">
                {item.id === 'employees' && !isAdmin
                  ? 'My Profile'
                  : item.id === 'leaves' && !isAdmin
                  ? 'My Leaves'
                  : item.id === 'attendance' && !isAdmin
                  ? 'My Attendance'
                  : item.id === 'payroll' && !isAdmin
                  ? 'My Payslips'
                  : item.label}
              </span>
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          EMP #{user.employee_id ?? '—'} • {role.toUpperCase()}
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <h1 className="topbar-title">
            {activeTab === 'employees' && !isAdmin
              ? 'My Profile'
              : activeTab === 'leaves' && !isAdmin
              ? 'My Leaves'
              : activeTab === 'attendance' && !isAdmin
              ? 'My Attendance'
              : activeTab === 'payroll' && !isAdmin
              ? 'My Payslips'
              : pageTitle}
          </h1>
          <div className="topbar-right">
            <div className="user-pill">
              <div className="avatar-circle">
                {(user.name || user.email || 'U').slice(0, 1).toUpperCase()}
              </div>
              <span style={{ fontWeight: 500, fontSize: 13 }}>{user.name || user.email}</span>
              <span className="role-tag">{isAdmin ? 'Admin' : 'Employee'}</span>
            </div>

            <button type="button" className="btn btn-secondary btn-sm" onClick={handleLogout}>
              Logout
            </button>
          </div>
        </header>

        <main className="page-content">
          {activeTab === 'dashboard' && (
            <DashboardPage
              employees={employees}
              leaves={leaves}
              attendanceLogs={attendanceLogs}
              user={user}
              isAdmin={isAdmin}
              lastSyncedAt={lastSyncedAt}
              onRefresh={loadWorkspace}
              onNavigate={setActiveTab}
              notify={notify}
            />
          )}
          {activeTab === 'employees' && (
            <EmployeesPage
              employees={employees}
              loading={loadingData}
              onRefresh={loadWorkspace}
              notify={notify}
              user={user}
              isAdmin={isAdmin}
            />
          )}
          {activeTab === 'leaves' && (
            <LeavesPage
              employees={employees}
              leaves={leaves}
              onRefresh={loadWorkspace}
              notify={notify}
              user={user}
              isAdmin={isAdmin}
            />
          )}
          {activeTab === 'attendance' && (
            <AttendancePage
              employees={employees}
              onRefreshAll={loadWorkspace}
              notify={notify}
              user={user}
              isAdmin={isAdmin}
            />
          )}
          {activeTab === 'payroll' && (
            <PayrollPage
              employees={employees}
              notify={notify}
              user={user}
              isAdmin={isAdmin}
            />
          )}
        </main>
      </div>

      <div className="toast-stack">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.type}`}>
            {t.message}
          </div>
        ))}
      </div>
    </div>
  );
}