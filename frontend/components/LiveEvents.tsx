"use client";

import { useEffect, useState } from "react";

export default function LiveEvents() {
  const [events, setEvents] = useState<string[]>([]);

  useEffect(() => {
    const source = new EventSource("http://localhost:8000/stream/overview");
    source.onmessage = (evt) => {
      setEvents((prev) => [evt.data, ...prev].slice(0, 15));
    };
    source.onerror = () => source.close();
    return () => source.close();
  }, []);

  return (
    <section>
      <h2>Live Feed</h2>
      <ul>
        {events.map((event, idx) => (
          <li key={`${idx}-${event}`}>{event}</li>
        ))}
      </ul>
    </section>
  );
}
