import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { StatusBadge, EmptyState } from '../components/UI';

function getEmpId(row) {
  return row?.employee_id ?? row?.emp_id ?? row?.user_id ?? '';
}

function getDateStr(row) {
  return String(row?.record_date ?? row?.date ?? row?.created_at ?? '').slice(0, 10);
}

export default function AttendancePage({ employees, onRefreshAll, notify, user, isAdmin }) {
  const today = new Date().toISOString().slice(0, 10);
  const myId = !isAdmin && (user?.employee_id ?? user?.id) ? String(user.employee_id ?? user.id) : '';
  const [employeeId, setEmployeeId] = useState(myId);
  const [recordDate, setRecordDate] = useState(today);
  const [status, setStatus] = useState('present');
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(false);

  const selectableEmployees = isAdmin
    ? employees
    : employees.filter((e) => String(e.id) === String(myId));

  async function loadAttendance(empId) {
    if (!empId) return;
    setLoading(true);
    try {
      const data = await api.getAttendance(empId);
      const list = Array.isArray(data) ? data : [];
      setLogs(list);
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!isAdmin && myId) {
      setEmployeeId(myId);
      loadAttendance(myId);
    }
  }, [isAdmin, myId]);

  async function handleMark(e) {
    e.preventDefault();
    const targetEmpId = !isAdmin && myId ? myId : employeeId;
    if (!targetEmpId || !recordDate) {
      notify('Select an employee and date.', 'error');
      return;
    }
    const duplicate = logs.some(
      (item) =>
        String(getEmpId(item) || targetEmpId) === String(targetEmpId) &&
        getDateStr(item) === recordDate
    );
    if (duplicate) {
      notify(`Attendance is already recorded for ${recordDate}.`, 'error');
      return;
    }
    try {
      await api.markAttendance({
        employee_id: Number(targetEmpId),
        record_date: recordDate,
        date: recordDate,
        status,
      });
      notify('Attendance marked successfully.', 'success');
      await loadAttendance(targetEmpId);
      if (onRefreshAll) await onRefreshAll();
    } catch (err) {
      notify(err.message, 'error');
    }
  }

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            {isAdmin ? 'Mark Employee Attendance' : 'Mark My Daily Attendance'}
          </h2>
        </div>
        <div className="card-body">
          <form onSubmit={handleMark} className="form-grid">
            <div className="form-group">
              <label className="form-label">Employee *</label>
              <select
                className="select"
                value={employeeId}
                disabled={!isAdmin && Boolean(myId)}
                onChange={(e) => {
                  setEmployeeId(e.target.value);
                  loadAttendance(e.target.value);
                }}
                required
              >
                <option value="">Select Employee</option>
                {selectableEmployees.map((emp) => (
                  <option key={emp.id} value={emp.id}>
                    #{emp.id} — {emp.name}
                  </option>
                ))}
                {!isAdmin && myId && selectableEmployees.length === 0 && (
                  <option value={myId}>
                    #{myId} — {user?.name}
                  </option>
                )}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Date *</label>
              <input
                type="date"
                className="input"
                value={recordDate}
                onChange={(e) => setRecordDate(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Status</label>
              <select
                className="select"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
              >
                <option value="present">Present</option>
                <option value="half-day">Half-Day</option>
                <option value="absent">Absent</option>
              </select>
            </div>
            <div className="form-group" style={{ justifyContent: 'flex-end' }}>
              <button type="submit" className="btn btn-primary">
                Record Attendance
              </button>
            </div>
          </form>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">{isAdmin ? 'Attendance History' : 'My Attendance History'}</h2>
          {employeeId && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => loadAttendance(employeeId)}
            >
              Refresh Logs
            </button>
          )}
        </div>
        {loading ? (
          <div className="card-body">Loading attendance records...</div>
        ) : logs.length === 0 ? (
          <EmptyState
            title="No attendance logs displayed"
            subtitle="Select an employee above to view or record daily attendance."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Record ID</th>
                  <th>Employee ID</th>
                  <th>Date</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((row, idx) => {
                  const resolvedId = getEmpId(row) || employeeId;
                  return (
                    <tr key={row.id || idx}>
                      <td className="tabular">#{row.id || idx + 1}</td>
                      <td className="tabular">EMP-{resolvedId}</td>
                      <td className="tabular">{getDateStr(row)}</td>
                      <td>
                        <StatusBadge status={row.status} />
                      </td>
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