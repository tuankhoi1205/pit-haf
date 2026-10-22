import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PiT-HAF | Point-in-Time Financial AI Platform",
  description: "Point-in-Time Hierarchical Agentic-RAG Framework for Vietnamese Equities",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi">
      <body className="antialiased min-h-screen bg-slate-50 text-slate-900">
        {children}
      </body>
    </html>
  );
}
