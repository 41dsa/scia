export function StatCard({ label, value, onClick, active = false }: { label: string; value: string | number; onClick?: () => void; active?: boolean }) {
  if (onClick) {
    return (
      <button className={active ? "kpi active" : "kpi"} type="button" aria-pressed={active} onClick={onClick}>
        <span className="kpi-label">{label}</span>
        <strong className="kpi-value">{value}</strong>
      </button>
    );
  }
  return (
    <div className="kpi">
      <span className="kpi-label">{label}</span>
      <strong className="kpi-value">{value}</strong>
    </div>
  );
}
