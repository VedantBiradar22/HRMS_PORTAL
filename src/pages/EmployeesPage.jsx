import React, { useState } from 'react';
import { api } from '../api';
import { Modal, StatusBadge, EmptyState, TableSkeleton } from '../components/UI';

const EMPTY_FORM = {
  name: '',
  email: '',
  department: 'Developer',
  role: 'employee',
  password: '',
  salary: '',
};

export default function EmployeesPage({ employees, loading, onRefresh, notify, user, isAdmin }) {
  const [search, setSearch] = useState('');
  const [deptFilter, setDeptFilter] = useState('ALL');
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const visibleEmployees = isAdmin
    ? employees
    : employees.filter((emp) =>
        user?.employee_id ?? user?.id
          ? String(emp.id) === String(user.employee_id ?? user.id)
          : String(emp.email || '').toLowerCase() === String(user?.email || '').toLowerCase()
      );

  const departments = ['ALL', ...new Set(employees.map((e) => e.department).filter(Boolean))];

  const filtered = visibleEmployees.filter((emp) => {
    const q = search.toLowerCase();
    const matchesQuery =
      !q ||
      String(emp.name || '').toLowerCase().includes(q) ||
      String(emp.email || '').toLowerCase().includes(q) ||
      String(emp.department || '').toLowerCase().includes(q) ||
      String(emp.id).includes(q);
    const matchesDept = !isAdmin || deptFilter === 'ALL' || emp.department === deptFilter;
    return matchesQuery && matchesDept;
  });

  function openCreate() {
    setEditingId(null);
    setForm(EMPTY_FORM);
    setModalOpen(true);
  }

  function openEdit(emp) {
    setEditingId(emp.id);
    setForm({
      name: emp.name || '',
      email: emp.email || '',
      department: emp.department || 'Developer',
      role: String(emp.role || 'employee').toLowerCase(),
      password: '',
      salary: emp.salary ?? emp.basic_salary ?? '',
    });
    setModalOpen(true);
  }

  async function handleSave(e) {
    e.preventDefault();
    if (!form.name.trim() || !form.email.trim()) {
      notify('Name and Email are required.', 'error');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: form.name.trim(),
        email: form.email.trim(),
        department: form.department.trim() || 'Developer',
        role: form.role,
        salary: Number(form.salary || 0),
        ...(form.password.trim() ? { password: form.password } : {}),
      };
      if (editingId) {
        await api.updateEmployee(editingId, payload);
        notify('Employee record updated.', 'success');
      } else {
        await api.createEmployee(payload);
        notify('Member added successfully.', 'success');
      }
      setModalOpen(false);
      await onRefresh();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card">
      <div className="card-header">
        <div className="toolbar">
          <input
            className="input search-input"
            placeholder={
              isAdmin ? 'Search 40 members by name, email, team, or ID...' : 'Search my profile...'
            }
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {isAdmin && (
            <div className="filter-pills">
              {departments.map((d) => (
                <button
                  key={d}
                  type="button"
                  className={`pill-btn ${deptFilter === d ? 'active' : ''}`}
                  onClick={() => setDeptFilter(d)}
                >
                  {d === 'ALL' ? 'All Teams' : d}
                </button>
              ))}
            </div>
          )}
        </div>
        {isAdmin && (
          <button type="button" className="btn btn-primary" onClick={openCreate}>
            + Add Member
          </button>
        )}
      </div>

      {loading ? (
        <TableSkeleton rows={5} cols={isAdmin ? 6 : 5} />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No employee records available"
          subtitle={
            isAdmin
              ? 'Add a member or adjust your search/department filter.'
              : 'Your employee profile record was not found.'
          }
        />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Name & Email</th>
                <th>Department</th>
                <th>System Role</th>
                <th>Monthly Salary</th>
                {isAdmin && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              {filtered.map((emp) => (
                <tr key={emp.id}>
                  <td className="tabular">#{emp.id}</td>
                  <td>
                    <div style={{ fontWeight: 600 }}>{emp.name}</div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{emp.email}</div>
                  </td>
                  <td>{emp.department || '—'}</td>
                  <td>
                    <StatusBadge status={emp.role || 'employee'} />
                  </td>
                  <td className="tabular">
                    ₹{Number(emp.salary ?? emp.basic_salary ?? 0).toLocaleString('en-IN')}
                  </td>
                  {isAdmin && (
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => openEdit(emp)}
                      >
                        Edit
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {isAdmin && (
        <Modal
          open={modalOpen}
          title={editingId ? `Edit Member #${editingId}` : 'Add HR/Admin or Employee'}
          onClose={() => setModalOpen(false)}
          footer={
            <>
              <button type="button" className="btn btn-secondary" onClick={() => setModalOpen(false)}>
                Cancel
              </button>
              <button type="button" className="btn btn-primary" onClick={handleSave} disabled={saving}>
                {saving ? 'Saving...' : editingId ? 'Save Changes' : 'Create Member'}
              </button>
            </>
          }
        >
          <form onSubmit={handleSave} className="form-grid">
            <div className="form-group">
              <label className="form-label">Full Name *</label>
              <input
                className="input"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Email *</label>
              <input
                type="email"
                className="input"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Department</label>
              <select
                className="select"
                value={form.department}
                onChange={(e) => setForm({ ...form, department: e.target.value })}
              >
                <option value="HR">HR</option>
                <option value="Developer">Developer</option>
                <option value="Support">Support</option>
                <option value="Tester">Tester</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Access Role *</label>
              <select
                className="select"
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value })}
              >
                <option value="employee">Employee</option>
                <option value="admin">Admin (HR)</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Monthly Salary (₹)</label>
              <input
                type="number"
                className="input"
                value={form.salary}
                onChange={(e) => setForm({ ...form, salary: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label className="form-label">
                {editingId ? 'New Password (optional)' : 'Password *'}
              </label>
              <input
                type="password"
                className="input"
                placeholder={editingId ? 'Leave blank to keep current' : 'Set login password'}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                required={!editingId}
              />
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}