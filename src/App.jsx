import { useEffect, useState } from "react";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import {
  apiRequest,
  deleteLeave,
  getAttendanceByEmployee,
  getEmployeeById,
  getLeaveBalance,
  getToken,
  loginUser,
  markAttendance,
  setToken,
  updateEmployee,
} from "./api";

const NAV_ITEMS = [
  { to: "/", label: "Overview" },
  { to: "/employees", label: "Employees" },
  { to: "/leaves", label: "Leaves" },
  { to: "/payroll", label: "Payroll" },
  { to: "/attendance", label: "Attendance" },
];

export default function App() {
  const [token, setTokenState] = useState(getToken());
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("Pass@123");

  const [employees, setEmployees] = useState([]);
  const [leaves, setLeaves] = useState([]);
  const [leaveBalance, setLeaveBalance] = useState(null);
  const [payroll, setPayroll] = useState([]);
  const [attendance, setAttendance] = useState([]);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [department, setDepartment] = useState("Engineering");
  const [role, setRole] = useState("Developer");
  const [salary, setSalary] = useState(50000);
  const [password, setPassword] = useState("Pass@123");

  const [editEmpId, setEditEmpId] = useState(1);
  const [editName, setEditName] = useState("");
  const [editEmail, setEditEmail] = useState("");
  const [editDepartment, setEditDepartment] = useState("Engineering");
  const [editRole, setEditRole] = useState("Developer");
  const [editSalary, setEditSalary] = useState(50000);

  const [leaveEmpId, setLeaveEmpId] = useState(1);
  const [startDate, setStartDate] = useState("2026-11-26");
  const [endDate, setEndDate] = useState("2026-11-27");
  const [reason, setReason] = useState("Personal work");

  const [payEmpId, setPayEmpId] = useState(1);
  const [payMonth, setPayMonth] = useState("2026-11");
  const [freeLeaves, setFreeLeaves] = useState(2);

  const [attEmpId, setAttEmpId] = useState(7);
  const [attStatus, setAttStatus] = useState("Present");
  const [attDate, setAttDate] = useState("2026-11-25");

  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  function notifySuccess(msg) {
    setErrorMsg("");
    setStatusMsg(msg);
  }

  function notifyError(err) {
    setStatusMsg("");
    setErrorMsg(err?.message || "Something went wrong");
  }

  async function loadData() {
    try {
      const [empData, leaveData] = await Promise.all([
        apiRequest("/api/employees/"),
        apiRequest("/api/leaves/"),
      ]);
      setEmployees(empData);
      setLeaves(leaveData);
    } catch (err) {
      notifyError(err);
    }
  }

  async function handleLoadEmployee(empId = editEmpId) {
    try {
      const emp = await getEmployeeById(empId);
      setEditEmpId(emp.id ?? Number(empId));
      setEditName(emp.name || "");
      setEditEmail(emp.email || "");
      setEditDepartment(emp.department || "");
      setEditRole(emp.role || "");
      setEditSalary(emp.salary ?? 0);
      notifySuccess(`Loaded Employee #${emp.id ?? empId}`);
    } catch (err) {
      notifyError(err);
    }
  }

  async function handleUpdateEmployee(e) {
    e.preventDefault();
    try {
      const res = await updateEmployee(editEmpId, {
        name: editName,
        email: editEmail,
        department: editDepartment,
        role: editRole,
        salary: Number(editSalary),
      });
      notifySuccess(res.message || `Employee #${editEmpId} updated`);
      loadData();
    } catch (err) {
      notifyError(err);
    }
  }

  async function handleCheckBalance(empId = leaveEmpId) {
    try {
      const data = await getLeaveBalance(empId);
      setLeaveBalance(data);
      notifySuccess(`Leave balance loaded for Employee #${empId}`);
    } catch (err) {
      notifyError(err);
    }
  }

  async function loadPayroll(empId = payEmpId) {
    try {
      const data = await apiRequest(`/api/payroll/${Number(empId)}`);
      setPayroll(data);
    } catch (err) {
      notifyError(err);
    }
  }

  async function loadAttendance(empId = attEmpId) {
    try {
      const data = await getAttendanceByEmployee(empId);
      setAttendance(data);
    } catch (err) {
      notifyError(err);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  async function handleLogin(e) {
    e.preventDefault();
    try {
      const res = await loginUser(loginEmail, loginPassword);
      const receivedToken =
        res.access_token ||
        res.token ||
        res.jwt ||
        res.data?.access_token ||
        res.data?.token ||
        "session-active";
      setToken(receivedToken);
      setTokenState(receivedToken);
      notifySuccess(res.message || "Logged in successfully");
    } catch (err) {
      notifyError(err);
    }
  }

  function handleLogout() {
    setToken("");
    setTokenState("");
    notifySuccess("Logged out");
  }

  async function addEmployee(e) {
    e.preventDefault();
    try {
      const res = await apiRequest("/api/employees/", {
        method: "POST",
        body: JSON.stringify({
          name,
          email,
          department,
          role,
          salary: Number(salary),
          password,
        }),
      });
      notifySuccess(res.message || "Employee created");
      setName("");
      setEmail("");
      loadData();
    } catch (err) {
      notifyError(err);
    }
  }

  async function applyLeave(e) {
    e.preventDefault();
    try {
      const res = await apiRequest("/api/leaves/", {
        method: "POST",
        body: JSON.stringify({
          employee_id: Number(leaveEmpId),
          start_date: startDate,
          end_date: endDate,
          reason,
        }),
      });
      notifySuccess(res.message || "Leave submitted");
      loadData();
    } catch (err) {
      notifyError(err);
    }
  }

  async function changeLeaveStatus(leaveId, status) {
    try {
      const res = await apiRequest(`/api/leaves/${leaveId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      notifySuccess(res.message || `Leave ${status}`);
      loadData();
    } catch (err) {
      notifyError(err);
    }
  }

  async function handleDeleteLeave(leaveId) {
    try {
      const res = await deleteLeave(leaveId);
      notifySuccess(res.message || `Leave #${leaveId} deleted`);
      loadData();
    } catch (err) {
      notifyError(err);
    }
  }

  async function generatePayroll(e) {
    e.preventDefault();
    try {
      const empId = Number(payEmpId);
      const data = await apiRequest("/api/payroll/generate", {
        method: "POST",
        body: JSON.stringify({
          employee_id: empId,
          pay_month: payMonth,
          free_monthly_leaves: Number(freeLeaves),
        }),
      });
      notifySuccess(
        `Payroll generated for ${data.employee_name} (${data.pay_month}) — Net ₹${data.net_salary}`
      );
      loadPayroll(empId);
    } catch (err) {
      notifyError(err);
    }
  }

  async function handleMarkAttendance(e) {
    e.preventDefault();
    try {
      const res = await markAttendance(attEmpId, attStatus, attDate);
      notifySuccess(res.message || `Attendance marked (${attStatus})`);
      loadAttendance(attEmpId);
    } catch (err) {
      notifyError(err);
    }
  }

  return (
    <BrowserRouter>
      <div style={{ padding: "24px", fontFamily: "sans-serif", maxWidth: "1100px", margin: "auto" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
            flexWrap: "wrap",
          }}
        >
          <h1 style={{ margin: 0 }}>HRMS ReactJS Frontend</h1>
          <div>
            {token ? (
              <button onClick={handleLogout}>Logout (Token Active)</button>
            ) : (
              <span>Not logged in</span>
            )}
          </div>
        </div>

        <nav style={{ display: "flex", gap: "8px", margin: "16px 0", flexWrap: "wrap" }}>
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              style={({ isActive }) => ({
                padding: "6px 12px",
                textDecoration: "none",
                border: "1px solid #888",
                fontWeight: isActive ? "bold" : "normal",
              })}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        {statusMsg && <p style={{ color: "green", fontWeight: "bold" }}>{statusMsg}</p>}
        {errorMsg && <p style={{ color: "crimson", fontWeight: "bold" }}>{errorMsg}</p>}

        <Routes>
          <Route
            path="/"
            element={
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
                  gap: "16px",
                }}
              >
                <form
                  onSubmit={handleLogin}
                  style={{ display: "grid", gap: "8px", border: "1px solid #ccc", padding: "12px" }}
                >
                  <h3>Login</h3>
                  <input
                    placeholder="Email"
                    type="email"
                    value={loginEmail}
                    onChange={(e) => setLoginEmail(e.target.value)}
                    required
                  />
                  <input
                    placeholder="Password"
                    type="password"
                    value={loginPassword}
                    onChange={(e) => setLoginPassword(e.target.value)}
                    required
                  />
                  <button type="submit">Login</button>
                </form>

                <div style={{ border: "1px solid #ccc", padding: "12px" }}>
                  <h3>Summary</h3>
                  <p>
                    Total Employees: <strong>{employees.length}</strong>
                  </p>
                  <p>
                    Total Leave Requests: <strong>{leaves.length}</strong>
                  </p>
                  <button onClick={loadData}>Refresh Employees & Leaves</button>
                </div>
              </div>
            }
          />

          <Route
            path="/employees"
            element={
              <div>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
                    gap: "16px",
                    marginBottom: "20px",
                  }}
                >
                  <form
                    onSubmit={addEmployee}
                    style={{ display: "grid", gap: "8px", border: "1px solid #ccc", padding: "12px" }}
                  >
                    <h3>Add Employee</h3>
                    <input placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} required />
                    <input placeholder="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
                    <input placeholder="Department" value={department} onChange={(e) => setDepartment(e.target.value)} required />
                    <input placeholder="Role" value={role} onChange={(e) => setRole(e.target.value)} required />
                    <input placeholder="Salary" type="number" value={salary} onChange={(e) => setSalary(e.target.value)} required />
                    <input placeholder="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
                    <button type="submit">Save Employee</button>
                  </form>

                  <form
                    onSubmit={handleUpdateEmployee}
                    style={{ display: "grid", gap: "8px", border: "1px solid #ccc", padding: "12px" }}
                  >
                    <h3>Load / Update Employee</h3>
                    <div style={{ display: "flex", gap: "8px" }}>
                      <input
                        placeholder="Employee ID"
                        type="number"
                        value={editEmpId}
                        onChange={(e) => setEditEmpId(e.target.value)}
                        required
                      />
                      <button type="button" onClick={() => handleLoadEmployee()}>
                        Load ID
                      </button>
                    </div>
                    <input placeholder="Name" value={editName} onChange={(e) => setEditName(e.target.value)} required />
                    <input placeholder="Email" type="email" value={editEmail} onChange={(e) => setEditEmail(e.target.value)} required />
                    <input placeholder="Department" value={editDepartment} onChange={(e) => setEditDepartment(e.target.value)} required />
                    <input placeholder="Role" value={editRole} onChange={(e) => setEditRole(e.target.value)} required />
                    <input placeholder="Salary" type="number" value={editSalary} onChange={(e) => setEditSalary(e.target.value)} required />
                    <button type="submit">Update Employee</button>
                  </form>
                </div>

                <h3>Employees (From MySQL)</h3>
                <ul>
                  {employees.map((emp) => (
                    <li key={emp.id}>
                      #{emp.id} — {emp.name} ({emp.email}) — {emp.department} / {emp.role} — ₹{emp.salary}
                    </li>
                  ))}
                </ul>
              </div>
            }
          />

          <Route
            path="/leaves"
            element={
              <div>
                <form
                  onSubmit={applyLeave}
                  style={{
                    display: "grid",
                    gap: "8px",
                    maxWidth: "420px",
                    border: "1px solid #ccc",
                    padding: "12px",
                    marginBottom: "20px",
                  }}
                >
                  <h3>Apply Leave</h3>
                  <input placeholder="Employee ID" type="number" value={leaveEmpId} onChange={(e) => setLeaveEmpId(e.target.value)} required />
                  <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} required />
                  <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} required />
                  <input placeholder="Reason" value={reason} onChange={(e) => setReason(e.target.value)} required />
                  <button type="submit">Submit Leave</button>
                  <button type="button" onClick={() => handleCheckBalance()}>Check Balance</button>
                </form>

                {leaveBalance && (
                  <p>
                    Balance for Emp #{leaveEmpId}: <strong>{JSON.stringify(leaveBalance)}</strong>
                  </p>
                )}

                <h3>Leaves (From MySQL)</h3>
                <ul>
                  {leaves.map((lv) => (
                    <li key={lv.id}>
                      #{lv.id} — {lv.employee_name}: {lv.start_date} to {lv.end_date} [{lv.status}]{" "}
                      <button onClick={() => changeLeaveStatus(lv.id, "Approved")}>Approve</button>{" "}
                      <button onClick={() => changeLeaveStatus(lv.id, "Rejected")}>Reject</button>{" "}
                      <button onClick={() => handleDeleteLeave(lv.id)}>Delete</button>
                    </li>
                  ))}
                </ul>
              </div>
            }
          />

          <Route
            path="/payroll"
            element={
              <div>
                <form
                  onSubmit={generatePayroll}
                  style={{
                    display: "grid",
                    gap: "8px",
                    maxWidth: "420px",
                    border: "1px solid #ccc",
                    padding: "12px",
                    marginBottom: "20px",
                  }}
                >
                  <h3>Generate Payroll</h3>
                  <input placeholder="Employee ID" type="number" value={payEmpId} onChange={(e) => setPayEmpId(e.target.value)} required />
                  <input placeholder="YYYY-MM" value={payMonth} onChange={(e) => setPayMonth(e.target.value)} required />
                  <input placeholder="Free Monthly Leaves" type="number" value={freeLeaves} onChange={(e) => setFreeLeaves(e.target.value)} required />
                  <button type="submit">Generate Slip</button>
                  <button type="button" onClick={() => loadPayroll()}>View Slips</button>
                </form>

                <h3>Payroll Slips (From MySQL)</h3>
                <ul>
                  {payroll.map((p) => (
                    <li key={p.id}>
                      {p.pay_month} — Base: ₹{p.base_salary}, Unpaid Days: {p.unpaid_leave_days}, Deductions: ₹{p.deductions},{" "}
                      <strong>Net: ₹{p.net_salary}</strong>
                    </li>
                  ))}
                </ul>
              </div>
            }
          />

          <Route
            path="/attendance"
            element={
              <div>
                <form
                  onSubmit={handleMarkAttendance}
                  style={{
                    display: "grid",
                    gap: "8px",
                    maxWidth: "420px",
                    border: "1px solid #ccc",
                    padding: "12px",
                    marginBottom: "20px",
                  }}
                >
                  <h3>Mark Attendance</h3>
                  <input
                    placeholder="Employee ID"
                    type="number"
                    value={attEmpId}
                    onChange={(e) => setAttEmpId(e.target.value)}
                    required
                  />
                  <input
                    type="date"
                    value={attDate}
                    onChange={(e) => setAttDate(e.target.value)}
                    required
                  />
                  <select value={attStatus} onChange={(e) => setAttStatus(e.target.value)}>
                    <option value="Present">Present</option>
                    <option value="Absent">Absent</option>
                    <option value="Half Day">Half Day</option>
                  </select>
                  <button type="submit">Mark Attendance</button>
                  <button type="button" onClick={() => loadAttendance()}>
                    Load Logs
                  </button>
                </form>

                <h3>Attendance Logs (From MySQL)</h3>
                <ul>
                  {attendance.map((row, idx) => (
                    <li key={row.id || idx}>
                      Emp #{row.employee_id ?? row.emp_id ?? attEmpId} — Date:{" "}
                      {row.record_date || row.date || row.work_date || "-"} | Status: {row.status || "-"}
                    </li>
                  ))}
                </ul>
              </div>
            }
          />
        </Routes>
      </div>
    </BrowserRouter>
  );
}