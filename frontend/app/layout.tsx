import React from "react";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "Arial, sans-serif", margin: 24 }}>
        <nav style={{ marginBottom: 24, display: "flex", gap: 12 }}>
          <a href="/">Overview</a>
          <a href="/reconciliations">Reconciliations</a>
          <a href="/alerts">Alerts</a>
        </nav>
        {children}
      </body>
    </html>
  );
}
