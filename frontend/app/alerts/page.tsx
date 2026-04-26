async function getAlerts() {
  const res = await fetch("http://localhost:8000/alerts", { cache: "no-store" });
  if (!res.ok) return [];
  return res.json();
}

export default async function AlertsPage() {
  const alerts = await getAlerts();
  return (
    <main>
      <h1>Alerts</h1>
      <ul>
        {alerts.map((a: any) => (
          <li key={a.id}>
            [{a.severity}] {a.category}: {a.message}
          </li>
        ))}
      </ul>
    </main>
  );
}
