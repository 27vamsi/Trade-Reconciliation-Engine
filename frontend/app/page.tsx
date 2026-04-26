import LiveEvents from "../components/LiveEvents";

async function getData(path: string) {
  const res = await fetch(`http://localhost:8000${path}`, { cache: "no-store" });
  if (!res.ok) return [];
  return res.json();
}

export default async function Home() {
  const [positions, alerts, exchanges] = await Promise.all([
    getData("/positions/consolidated"),
    getData("/alerts"),
    getData("/exchanges/status")
  ]);
  return (
    <main>
      <h1>Reconciliation Overview</h1>
      <h2>Consolidated Positions</h2>
      <ul>
        {positions.map((p: { symbol: string; net_quantity: string }) => (
          <li key={p.symbol}>
            {p.symbol}: {p.net_quantity}
          </li>
        ))}
      </ul>
      <h2>Recent Alerts</h2>
      <ul>
        {alerts.slice(0, 10).map((a: { id: number; category: string; message: string }) => (
          <li key={a.id}>
            [{a.category}] {a.message}
          </li>
        ))}
      </ul>
      <h2>Exchange Health</h2>
      <ul>
        {exchanges.map((e: { exchange: string; healthy: boolean; last_error?: string }) => (
          <li key={e.exchange}>
            {e.exchange}: {e.healthy ? "healthy" : "degraded"} {e.last_error ? `(${e.last_error})` : ""}
          </li>
        ))}
      </ul>
      <LiveEvents />
    </main>
  );
}
