function formatCell(value) {
  if (value === null || value === undefined) return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export default function DataTable({ table }) {
  if (!table || !table.columns?.length || !table.rows?.length) {
    return null;
  }

  return (
    <div className="data-card">
      <div className="data-card-header">
        <span>Data Table</span>
        <span className="muted">{table.rows.length} row(s)</span>
      </div>
      <div className="table-scroll">
        <table className="nexus-table">
          <thead>
            <tr>
              {table.columns.map((col) => (
                <th key={col}>{col}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row, idx) => (
              <tr key={idx}>
                {table.columns.map((col) => (
                  <td key={col}>{formatCell(row[col])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
