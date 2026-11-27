import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { Modal, EmptyState } from '../components/UI';

export default function PayrollPage({ employees, notify, user, isAdmin }) {
  const currentMonth = new Date().toISOString().slice(0, 7);
  const myId = !isAdmin && (user?.employee_id ?? user?.id) ? String(user.employee_id ?? user.id) : '';
  const [selectedEmpId, setSelectedEmpId] = useState(myId);
  const [month, setMonth] = useState(currentMonth);
  const [slips, setSlips] = useState([]);
  const [activeSlip, setActiveSlip] = useState(null);
  const [generating, setGenerating] = useState(false);

  const selectableEmployees = isAdmin
    ? employees
    : employees.filter((e) => String(e.id) === String(myId));

  async function loadSlips(empId) {
    if (!empId) return;
    try {
      const data = await api.getPayroll(empId);
      setSlips(Array.isArray(data) ? data : data ? [data] : []);
    } catch (err) {
      notify(err.message, 'error');
    }
  }

  useEffect(() => {
    if (!isAdmin && myId) {
      setSelectedEmpId(myId);
      loadSlips(myId);
    }
  }, [isAdmin, myId]);

  async function handleGenerate(e) {
    e.preventDefault();
    if (!isAdmin) {
      notify('Only HR / Admin can generate payslips.', 'error');
      return;
    }
    const targetMonth = month || currentMonth;
    if (!selectedEmpId || !targetMonth) {
      notify('Select an employee and payroll month.', 'error');
      return;
    }
    const emp = employees.find((item) => String(item.id) === String(selectedEmpId));
    const baseSalary = Number(emp?.salary ?? emp?.basic_salary ?? 0);

    setGenerating(true);
    try {
      await api.generatePayroll({
        employee_id: Number(selectedEmpId),
        month: targetMonth,
        basic_salary: baseSalary,
        salary: baseSalary,
      });
      notify('Payslip generated successfully.', 'success');
      await loadSlips(selectedEmpId);
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setGenerating(false);
    }
  }

  const selectedEmployee =
    employees.find((e) => String(e.id) === String(selectedEmpId)) ||
    (String(user?.employee_id ?? user?.id) === String(selectedEmpId) ? user : null);

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">{isAdmin ? 'Payroll Generation & Slips' : 'My Salary Slips'}</h2>
        </div>
        <div className="card-body">
          <form onSubmit={handleGenerate} className="form-grid">
            <div className="form-group">
              <label className="form-label">Employee *</label>
              <select
                className="select"
                value={selectedEmpId}
                disabled={!isAdmin && Boolean(myId)}
                onChange={(e) => {
                  setSelectedEmpId(e.target.value);
                  loadSlips(e.target.value);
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
              <label className="form-label">Payroll Month *</label>
              <input
                type="month"
                className="input"
                value={month}
                onChange={(e) => setMonth(e.target.value || currentMonth)}
                required
              />
            </div>
            {isAdmin && (
              <div className="form-group" style={{ justifyContent: 'flex-end' }}>
                <button type="submit" className="btn btn-primary" disabled={generating}>
                  {generating ? 'Generating...' : 'Generate Payslip'}
                </button>
              </div>
            )}
          </form>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">Generated Salary Slips</h2>
        </div>
        {slips.length === 0 ? (
          <EmptyState
            title="No payslips found"
            subtitle={
              isAdmin
                ? 'Select an employee to view existing slips or generate a new monthly payslip.'
                : 'No payslips have been generated for your account yet.'
            }
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Slip ID</th>
                  <th>Month</th>
                  <th>Basic / Gross</th>
                  <th>Deductions</th>
                  <th>Net Pay</th>
                  <th>Document</th>
                </tr>
              </thead>
              <tbody>
                {slips.map((slip, idx) => {
                  const gross = Number(
                    slip.gross_salary ?? slip.basic_salary ?? slip.salary ?? 0
                  );
                  const deductions = Number(slip.deductions ?? 0);
                  const net = Number(slip.net_salary ?? (gross - deductions || gross));
                  return (
                    <tr key={slip.id || idx}>
                      <td className="tabular">#{slip.id || idx + 1}</td>
                      <td className="tabular">{slip.month || month}</td>
                      <td className="tabular">₹{gross.toLocaleString('en-IN')}</td>
                      <td className="tabular">₹{deductions.toLocaleString('en-IN')}</td>
                      <td className="tabular" style={{ fontWeight: 600 }}>
                        ₹{net.toLocaleString('en-IN')}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setActiveSlip({ ...slip, gross, deductions, net })}
                        >
                          View / Print Slip
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal
        open={Boolean(activeSlip)}
        title="Employee Payslip"
        onClose={() => setActiveSlip(null)}
        footer={
          <>
            <button type="button" className="btn btn-secondary no-print" onClick={() => setActiveSlip(null)}>
              Close
            </button>
            <button type="button" className="btn btn-primary no-print" onClick={() => window.print()}>
              Print / Save PDF
            </button>
          </>
        }
      >
        {activeSlip && (
          <div className="payslip-sheet printable-payslip">
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
              <div>
                <div style={{ fontWeight: 700, fontSize: 16 }}>HRMS Payslip</div>
                <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                  Pay Period: {activeSlip.month || month}
                </div>
              </div>
              <div style={{ textAlign: 'right', fontSize: 12.5 }}>
                <div style={{ fontWeight: 600 }}>
                  {selectedEmployee?.name || `Employee #${selectedEmpId}`}
                </div>
                <div style={{ color: 'var(--text-muted)' }}>
                  {selectedEmployee?.department || 'Staff'}
                </div>
              </div>
            </div>
            <div className="payslip-row">
              <span>Basic & Allowances</span>
              <span className="tabular">₹{activeSlip.gross.toLocaleString('en-IN')}</span>
            </div>
            <div className="payslip-row">
              <span>Standard Deductions (PF / Tax)</span>
              <span className="tabular">- ₹{activeSlip.deductions.toLocaleString('en-IN')}</span>
            </div>
            <div className="payslip-total">
              <span>Net Payable</span>
              <span className="tabular">₹{activeSlip.net.toLocaleString('en-IN')}</span>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}