import React from 'react';

export function StatusBadge({ status }) {
const normalized = String(status || '').toLowerCase();
let cls = 'badge-neutral';
if (['approved', 'present', 'active', 'paid'].includes(normalized)) {
cls = 'badge-success';
} else if (['pending', 'half-day', 'half_day', 'processing'].includes(normalized)) {
cls = 'badge-warning';
} else if (['rejected', 'absent', 'inactive'].includes(normalized)) {
cls = 'badge-danger';
}
return <span className={`badge ${cls}`}>{status || 'Unknown'}</span>;
}

export function Modal({ open, title, onClose, children, footer }) {
if (!open) return null;
return (
<div className="modal-backdrop" onClick={onClose}>
  <div className="modal-box" onClick={(e) => e.stopPropagation()}>
    <div className="modal-header">
      <h3 className="card-title">{title}</h3>
      <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
        Close
      </button>
    </div>
    <div className="modal-body">{children}</div>
    {footer && <div className="modal-footer">{footer}</div>}
  </div>
</div>
);
}

export function ConfirmDialog({ open, title, message, onConfirm, onCancel, loading }) {
return (
<Modal
  open={open}
  title={title}
  onClose={onCancel}
  footer={
    <>
      <button type="button" className="btn btn-secondary" onClick={onCancel} disabled={loading}>
        Cancel
      </button>
      <button type="button" className="btn btn-danger" onClick={onConfirm} disabled={loading}>
        {loading ? 'Processing...' : 'Confirm'}
      </button>
    </>
  }
>
  <p style={{ color: 'var(--text-secondary)' }}>{message}</p>
</Modal>
);
}

export function TableSkeleton({ rows = 4, cols = 5 }) {
return (
<div style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
  {Array.from({ length: rows }).map((_, r) => (
    <div key={r} style={{ display: 'grid', gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: '12px' }}>
      {Array.from({ length: cols }).map((__, c) => (
        <div key={c} className="skeleton" />
      ))}
    </div>
  ))}
</div>
);
}

export function EmptyState({ title, subtitle }) {
return (
<div className="empty-state">
  <div style={{ fontWeight: 600, color: 'var(--text-primary)', marginBottom: 4 }}>{title}</div>
  <div style={{ fontSize: 13 }}>{subtitle}</div>
</div>
);
}
