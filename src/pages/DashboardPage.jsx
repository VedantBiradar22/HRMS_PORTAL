import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { StatusBadge, EmptyState } from '../components/UI';

function getEmpId(row) {
  return row?.employee_id ?? row?.emp_id ?? row?.user_id ?? '';
}

function getDateStr(row) {
  return String(row?.record_date ?? row?.date ?? row?.created_at ?? '').slice(0, 10);
}

export default function DashboardPage({
  employees,
  leaves,
  attendanceLogs,
  user,
  isAdmin,
  lastSyncedAt,
  onRefresh,
  onNavigate,
  notify,
}) {
  const [now, setNow] = useState(() => new Date());
  const [punching, setPunching] = useState(false);

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const today = now.toISOString().slice(0, 10);
  const myId = user?.employee_id ?? user?.id;

  const myLeaves =
    isAdmin || !myId
      ? leaves
      : leaves.filter((l) => String(getEmpId(l)) === String(myId));

  const myAttendance =
    isAdmin || !myId
      ? attendanceLogs
      : attendanceLogs.filter((a) => String(getEmpId(a)) === String(myId));

  const meRecord = employees.find((e) => String(e.id) === String(myId)) || user;

  const todayPresentIds = new Set(
    attendanceLogs
      .filter(
        (a) =>
          getDateStr(a) === today &&
          ['present', 'half-day', 'half_day'].includes(String(a.status || '').toLowerCase())
      )
      .map((a) => String(getEmpId(a)))
      .filter(Boolean)
  );

  const pendingApprovals = leaves.filter(
    (l) => String(l.status || '').toLowerCase() === 'pending'
  );
  const myPendingLeaves = myLeaves.filter(
    (l) => String(l.status || '').toLowerCase() === 'pending'
  );

  const monthlyPayrollTotal = employees.reduce(
    (sum, emp) => sum + Number(emp.salary ?? emp.basic_salary ?? 0),
    0
  );

  const alreadyCheckedInToday = myId
    ? todayPresentIds.has(String(myId)) ||
      myAttendance.some(
        (a) =>
          getDateStr(a) === today &&
          ['present', 'half-day', 'half_day'].includes(String(a.status || '').toLowerCase())
      )
    : false;

  async function handleQuickCheckIn() {
    if (!myId) {
      notify('Employee ID not linked for this account.', 'error');
      return;
    }
    if (alreadyCheckedInToday) {
      notify(`Attendance already marked for ${today}.`, 'info');
      await onRefresh();
      return;
    }
    setPunching(true);
    try {
      await api.markAttendance({
        employee_id: Number(myId),
        record_date: today,
        date: today,
        status: 'present',
      });
      notify('Checked in — Present recorded live.', 'success');
      await onRefresh();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setPunching(false);
    }
  }

  async function handleQuickDecision(leaveId, status) {
    try {
      await api.updateLeaveStatus(leaveId, status);
      notify(`Leave #${leaveId} ${status}.`, 'success');
      await onRefresh();
    } catch (err) {
      notify(err.message, 'error');
    }
  }

  return (
    <div>
      <div className="card" style={{ marginBottom: 20 }}>
        <div
          className="card-body"
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 16,
          }}
        >
          <div>
            <div
              style={{
                fontSize: 12,
                fontWeight: 600,
                color: 'var(--primary)',
                textTransform: 'uppercase',
              }}
            >
              {isAdmin ? 'HR / Admin Operations Hub' : 'Employee Self-Service (ESS)'}
            </div>
            <h2 style={{ fontSize: 18, fontWeight: 700, marginTop: 2 }}>
              Welcome back, {meRecord?.name || user?.name}
            </h2>
            <div style={{ fontSize: 12.5, color: 'var(--text-muted)', marginTop: 2 }}>
              Live Clock: <strong className="tabular">{now.toLocaleTimeString('en-IN')}</strong> •{' '}
              {now.toLocaleDateString('en-IN', {
                weekday: 'short',
                day: '2-digit',
                month: 'short',
                year: 'numeric',
              })}
              {lastSyncedAt && (
                <span>
                  {' '}
                  • Synced at{' '}
                  <span className="tabular">{lastSyncedAt.toLocaleTimeString('en-IN')}</span>
                </span>
              )}
            </div>
          </div>

          <div className="toolbar">
            <button
              type="button"
              className={alreadyCheckedInToday ? 'btn btn-success' : 'btn btn-primary'}
              onClick={handleQuickCheckIn}
              disabled={punching}
            >
              {alreadyCheckedInToday
                ? '✓ Present Today'
                : punching
                ? 'Checking In...'
                : 'Clock In (Present)'}
            </button>
            <button type="button" className="btn btn-secondary" onClick={onRefresh}>
              Sync Live Data
            </button>
          </div>
        </div>
      </div>

      {isAdmin ? (
        <div className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">Total Headcount</div>
            <div className="kpi-value tabular">{employees.length}</div>
            <div className="kpi-sub">HR, Developer, Support & Tester</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Present Today ({today})</div>
            <div className="kpi-value tabular">{todayPresentIds.size}</div>
            <div className="kpi-sub">Out of {employees.length} employees</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Pending Leave Approvals</div>
            <div className="kpi-value tabular">{pendingApprovals.length}</div>
            <div className="kpi-sub">Requires HR / Admin sign-off</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Monthly Payroll Run</div>
            <div className="kpi-value tabular">₹{monthlyPayrollTotal.toLocaleString('en-IN')}</div>
            <div className="kpi-sub">Combined base salaries</div>
          </div>
        </div>
      ) : (
        <div className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">Today&apos;s Attendance</div>
            <div className="kpi-value" style={{ fontSize: 20 }}>
              {alreadyCheckedInToday ? 'Present' : 'Not Checked In'}
            </div>
            <div className="kpi-sub">Employee ID: #{myId ?? '—'}</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">My Logged Days</div>
            <div className="kpi-value tabular">{myAttendance.length}</div>
            <div className="kpi-sub">Attendance entries on record</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">My Pending Leaves</div>
            <div className="kpi-value tabular">{myPendingLeaves.length}</div>
            <div className="kpi-sub">{myLeaves.length} total requests</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">My Monthly Salary</div>
            <div className="kpi-value tabular">
              ₹{Number(meRecord?.salary ?? user?.salary ?? 0).toLocaleString('en-IN')}
            </div>
            <div className="kpi-sub">{meRecord?.department || user?.department || 'Department'}</div>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            {isAdmin ? 'Pending Approvals & Recent Leaves' : 'My Leave & Request Feed'}
          </h2>
          <button className="btn btn-secondary btn-sm" onClick={() => onNavigate('leaves')}>
            {isAdmin ? 'Manage Leaves' : 'My Leaves'}
          </button>
        </div>
        {myLeaves.length === 0 ? (
          <EmptyState
            title="No leave activity yet"
            subtitle={
              isAdmin
                ? 'Employee leave requests will appear here for approval.'
                : 'Submit a leave request from My Leaves to track approval status.'
            }
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Employee</th>
                  <th>Type</th>
                  <th>Dates</th>
                  <th>Status</th>
                  {isAdmin && <th>Quick Action</th>}
                </tr>
              </thead>
              <tbody>
                {myLeaves.slice(0, 6).map((lv) => {
                  const empId = getEmpId(lv);
                  return (
                    <tr key={lv.id}>
                      <td className="tabular">#{lv.id}</td>
                      <td className="tabular">{empId ? `EMP-${empId}` : 'EMP'}</td>
                      <td>{lv.leave_type || 'Leave'}</td>
                      <td className="tabular">
                        {lv.start_date} → {lv.end_date}
                      </td>
                      <td>
                        <StatusBadge status={lv.status} />
                      </td>
                      {isAdmin && (
                        <td>
                          {String(lv.status || '').toLowerCase() === 'pending' ? (
                            <div className="toolbar">
                              <button
                                type="button"
                                className="btn btn-success btn-sm"
                                onClick={() => handleQuickDecision(lv.id, 'approved')}
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                className="btn btn-danger btn-sm"
                                onClick={() => handleQuickDecision(lv.id, 'rejected')}
                              >
                                Reject
                              </button>
                            </div>
                          ) : (
                            <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>
                              Completed
                            </span>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}