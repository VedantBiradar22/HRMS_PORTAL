import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { StatusBadge, ConfirmDialog, EmptyState } from '../components/UI';

export default function LeavesPage({ employees, leaves, onRefresh, notify, user, isAdmin }) {
  const myId = !isAdmin && (user?.employee_id ?? user?.id) ? String(user.employee_id ?? user.id) : '';
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [balanceEmpId, setBalanceEmpId] = useState(myId);
  const [balanceInfo, setBalanceInfo] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    employee_id: myId,
    leave_type: 'Casual Leave',
    start_date: '',
    end_date: '',
    reason: '',
  });

  useEffect(() => {
    if (!isAdmin && myId) {
      setForm((prev) => ({ ...prev, employee_id: myId }));
      setBalanceEmpId(myId);
      api.getLeaveBalance(myId).then(setBalanceInfo).catch(() => {});
    }
  }, [isAdmin, myId]);

  const scopedLeaves =
    isAdmin || !myId
      ? leaves
      : leaves.filter((lv) => String(lv.employee_id ?? lv.emp_id) === String(myId));

  const filteredLeaves = scopedLeaves.filter(
    (l) => statusFilter === 'ALL' || String(l.status || '').toLowerCase() === statusFilter.toLowerCase()
  );

  const selectableEmployees = isAdmin
    ? employees
    : employees.filter((e) => String(e.id) === String(myId));

  async function handleApply(e) {
    e.preventDefault();
    const targetEmpId = !isAdmin && myId ? myId : form.employee_id;
    if (!targetEmpId || !form.start_date || !form.end_date) {
      notify('Employee, start date, and end date are required.', 'error');
      return;
    }
    if (form.end_date < form.start_date) {
      notify('End date cannot be earlier than start date.', 'error');
      return;
    }
    setSubmitting(true);
    try {
      await api.applyLeave({
        employee_id: Number(targetEmpId),
        leave_type: form.leave_type,
        start_date: form.start_date,
        end_date: form.end_date,
        reason: form.reason,
      });
      notify('Leave request submitted.', 'success');
      setForm({
        employee_id: myId,
        leave_type: 'Casual Leave',
        start_date: '',
        end_date: '',
        reason: '',
      });
      await onRefresh();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleStatus(leaveId, status) {
    try {
      await api.updateLeaveStatus(leaveId, status);
      notify(`Leave #${leaveId} marked ${status}.`, 'success');
      await onRefresh();
      if (balanceEmpId) {
        api.getLeaveBalance(balanceEmpId).then(setBalanceInfo).catch(() => {});
      }
    } catch (err) {
      notify(err.message, 'error');
    }
  }

  async function handleCheckBalance() {
    const idToCheck = !isAdmin && myId ? myId : balanceEmpId;
    if (!idToCheck) {
      notify('Select an employee first.', 'error');
      return;
    }
    try {
      const data = await api.getLeaveBalance(idToCheck);
      setBalanceInfo(data);
    } catch (err) {
      notify(err.message, 'error');
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    setSubmitting(true);
    try {
      await api.deleteLeave(deleteTarget.id);
      notify(`Leave #${deleteTarget.id} deleted.`, 'success');
      setDeleteTarget(null);
      await onRefresh();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setSubmitting(false);
    }
  }

  const quotaTypes = balanceInfo?.quota ? Object.keys(balanceInfo.quota) : [];

  return (
    <div>
      <div className="form-grid" style={{ marginBottom: 20 }}>
        <div className="card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <h2 className="card-title">{isAdmin ? 'Apply Leave for Employee' : 'Apply for Leave'}</h2>
          </div>
          <div className="card-body">
            <form onSubmit={handleApply} className="form-grid">
              <div className="form-group">
                <label className="form-label">Employee *</label>
                <select
                  className="select"
                  value={form.employee_id}
                  disabled={!isAdmin && Boolean(myId)}
                  onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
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
                <label className="form-label">Leave Type</label>
                <select
                  className="select"
                  value={form.leave_type}
                  onChange={(e) => setForm({ ...form, leave_type: e.target.value })}
                >
                  <option value="Casual Leave">Casual Leave</option>
                  <option value="Sick Leave">Sick Leave</option>
                  <option value="Earned Leave">Earned Leave</option>
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Start Date *</label>
                <input
                  type="date"
                  className="input"
                  value={form.start_date}
                  onChange={(e) => setForm({ ...form, start_date: e.target.value })}
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">End Date *</label>
                <input
                  type="date"
                  className="input"
                  value={form.end_date}
                  onChange={(e) => setForm({ ...form, end_date: e.target.value })}
                  required
                />
              </div>
              <div className="form-group" style={{ gridColumn: '1 / -1' }}>
                <label className="form-label">Reason</label>
                <input
                  className="input"
                  placeholder="Brief reason for leave"
                  value={form.reason}
                  onChange={(e) => setForm({ ...form, reason: e.target.value })}
                />
              </div>
              <div>
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? 'Submitting...' : 'Submit Request'}
                </button>
              </div>
            </form>
          </div>
        </div>

        <div className="card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <h2 className="card-title">{isAdmin ? 'Leave Balance Lookup' : 'My Leave Balance'}</h2>
          </div>
          <div className="card-body">
            <div className="toolbar" style={{ marginBottom: 14 }}>
              <select
                className="select"
                style={{ flex: 1 }}
                value={balanceEmpId}
                disabled={!isAdmin && Boolean(myId)}
                onChange={(e) => setBalanceEmpId(e.target.value)}
              >
                <option value="">Choose Employee</option>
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
              <button type="button" className="btn btn-secondary" onClick={handleCheckBalance}>
                Check Balance
              </button>
            </div>

            {balanceInfo && quotaTypes.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div style={{ fontSize: 12.5, color: 'var(--text-muted)' }}>
                  Leave Summary for{' '}
                  <strong style={{ color: 'var(--text-primary)' }}>
                    {balanceInfo.employee_name} (#{balanceInfo.employee_id})
                  </strong>
                </div>

                {quotaTypes.map((type) => {
                  const total = Number(balanceInfo.quota?.[type] ?? 0);
                  const used = Number(balanceInfo.used_approved_days?.[type] ?? 0);
                  const remaining = Number(balanceInfo.remaining_days?.[type] ?? Math.max(0, total - used));
                  const pct = total > 0 ? Math.min(100, Math.round((remaining / total) * 100)) : 0;

                  return (
                    <div
                      key={type}
                      style={{
                        background: 'var(--bg-subtle)',
                        border: '1px solid var(--border-color)',
                        borderRadius: 8,
                        padding: '12px 14px',
                      }}
                    >
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          marginBottom: 6,
                        }}
                      >
                        <span style={{ fontWeight: 600 }}>{type}</span>
                        <span className="tabular" style={{ fontWeight: 700, color: 'var(--primary)' }}>
                          {remaining} / {total} days left
                        </span>
                      </div>

                      <div
                        style={{
                          height: 7,
                          borderRadius: 999,
                          background: '#e2e8f0',
                          overflow: 'hidden',
                          marginBottom: 6,
                        }}
                      >
                        <div
                          style={{
                            width: `${pct}%`,
                            height: '100%',
                            background: remaining > 2 ? 'var(--primary)' : '#d97706',
                          }}
                        />
                      </div>

                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontSize: 12,
                          color: 'var(--text-muted)',
                        }}
                      >
                        <span className="tabular">Approved Used: {used} days</span>
                        <span className="tabular">Annual Quota: {total} days</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">{isAdmin ? 'All Leave Applications' : 'My Leave Applications'}</h2>
          <div className="filter-pills">
            {['ALL', 'Pending', 'Approved', 'Rejected'].map((st) => (
              <button
                key={st}
                type="button"
                className={`pill-btn ${statusFilter === st ? 'active' : ''}`}
                onClick={() => setStatusFilter(st)}
              >
                {st}
              </button>
            ))}
          </div>
        </div>

        {filteredLeaves.length === 0 ? (
          <EmptyState title="No leave applications" subtitle="No leave records match this filter." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Employee</th>
                  <th>Type</th>
                  <th>Duration</th>
                  <th>Reason</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredLeaves.map((lv) => (
                  <tr key={lv.id}>
                    <td className="tabular">#{lv.id}</td>
                    <td className="tabular">EMP-{lv.employee_id ?? lv.emp_id}</td>
                    <td>{lv.leave_type}</td>
                    <td className="tabular">
                      {lv.start_date} → {lv.end_date}
                    </td>
                    <td>{lv.reason || '—'}</td>
                    <td>
                      <StatusBadge status={lv.status} />
                    </td>
                    <td>
                      <div className="toolbar">
                        {isAdmin && String(lv.status || '').toLowerCase() === 'pending' && (
                          <>
                            <button
                              type="button"
                              className="btn btn-success btn-sm"
                              onClick={() => handleStatus(lv.id, 'approved')}
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() => handleStatus(lv.id, 'rejected')}
                            >
                              Reject
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setDeleteTarget(lv)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Leave Record"
        message={`Are you sure you want to delete leave request #${deleteTarget?.id}?`}
        onConfirm={confirmDelete}
        onCancel={() => setDeleteTarget(null)}
        loading={submitting}
      />
    </div>
  );
}