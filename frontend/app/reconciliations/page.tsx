async function getReconciliations() {
  const res = await fetch("http://localhost:8000/reconciliations", { cache: "no-store" });
  if (!res.ok) return [];
  return res.json();
}

export default async function ReconciliationsPage() {
  const rows = await getReconciliations();
  return (
    <main>
      <h1>Reconciliations</h1>
      <table>
        <thead>
          <tr>
            <th>Intent ID</th>
            <th>Symbol</th>
            <th>Status</th>
            <th>Flags</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r: any) => (
            <tr key={r.id}>
              <td>{r.intent_id}</td>
              <td>{r.symbol}</td>
              <td>{r.status}</td>
              <td>{(r.flags || []).join(", ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
