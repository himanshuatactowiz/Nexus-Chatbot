export default function ChartCard({ chart }) {
  if (!chart || !chart.labels?.length || !chart.datasets?.[0]?.data?.length) {
    return null;
  }

  const values = chart.datasets[0].data;
  const maxVal = Math.max(...values.map((v) => Math.abs(v)), 1);

  return (
    <div className="data-card">
      <div className="data-card-header">
        <span>{chart.title || "Chart"}</span>
        <span className="badge">{chart.type}</span>
      </div>
      <div className="bar-chart">
        {chart.labels.map((label, idx) => {
          const val = values[idx] ?? 0;
          const pct = Math.max(2, Math.round((Math.abs(val) / maxVal) * 100));
          return (
            <div className="bar-row" key={`${label}-${idx}`}>
              <span className="bar-label" title={label}>
                {label}
              </span>
              <div className="bar-track">
                <div className="bar-fill" style={{ width: `${pct}%` }} />
              </div>
              <span className="bar-value">{val}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
