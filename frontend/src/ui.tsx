export function PageTitle({ eyebrow, children }: { eyebrow?: string; children: string }) {
  return (
    <div className="page-title">
      {eyebrow && <p className="eyebrow">{eyebrow}</p>}
      <h1>{children}</h1>
    </div>
  );
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div className="loading" role="status">{label}</div>;
}

export function EmptyState({ children }: { children: string }) {
  return <div className="empty-state">{children}</div>;
}

export function VerdictBadge({ verdict, status }: { verdict?: string | null; status?: string }) {
  const label = verdict ?? status ?? 'PENDING';
  const tone =
    label === 'AC' ? 'success'
      : ['WA', 'RE', 'CE', 'ERROR'].includes(label) ? 'danger'
        : label === 'TLE' || label === 'MLE' ? 'warning'
          : 'neutral';
  return <span className={`badge badge-${tone}`}>{label}</span>;
}

export function Metric({ label, value }: { label: string; value: string }) {
  return <div className="card metric-card"><span>{label}</span><strong>{value}</strong></div>;
}

export function formatMetric(value: number | null | undefined, unit: string) {
  if (value == null) return '—';
  if (unit === 'KB' && value >= 1024) return `${(value / 1024).toFixed(1)} MB`;
  return `${value} ${unit}`;
}

export function formatDate(value: string | null | undefined) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.';
}
