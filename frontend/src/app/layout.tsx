"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PILOT_OFFICERS } from "@/lib/api";
import "./globals.css";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const [officerId, setOfficerId] = useState("officer-1");

  useEffect(() => {
    const saved = window.localStorage.getItem("sh_copilot_officer");
    if (saved) setOfficerId(saved);
  }, []);

  const handleOfficerChange = (val: string) => {
    setOfficerId(val);
    window.localStorage.setItem("sh_copilot_officer", val);
  };

  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950 text-white shadow-sm">
          <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3">
            <Link href="/" className="flex items-center gap-3">
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-500 text-sm font-bold text-white shadow">
                SH
              </span>
              <div>
                <div className="text-sm font-semibold tracking-tight">SH-Copilot Workbench</div>
                <div className="text-[11px] text-slate-400">Starr Health Claims Adjudication</div>
              </div>
            </Link>

            <div className="flex items-center gap-3">
              <a
                href="https://github.com/siddhugitty153/SH-Copilot#readme"
                target="_blank"
                rel="noreferrer"
                className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:border-indigo-400 hover:text-white"
              >
                README &amp; API Guide ↗
              </a>
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <span>Pilot Profile:</span>
                <select
                  value={officerId}
                  onChange={(e) => handleOfficerChange(e.target.value)}
                  className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-white focus:border-indigo-400 focus:outline-none"
                >
                  {PILOT_OFFICERS.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-7xl px-6 py-6">{children}</main>
      </body>
    </html>
  );
}
