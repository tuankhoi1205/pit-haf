import React from "react";
import { ShieldCheck, TrendingUp, Layers } from "lucide-react";

interface HeaderProps {
  symbol: string;
  setSymbol: (s: string) => void;
  startDate: string;
  setStartDate: (s: string) => void;
  endDate: string;
  setEndDate: (s: string) => void;
  asOfDate: string;
  setAsOfDate: (s: string) => void;
  onRefresh: () => void;
  loading: boolean;
}

export default function Header({
  symbol,
  setSymbol,
  startDate,
  setStartDate,
  endDate,
  setEndDate,
  asOfDate,
  setAsOfDate,
  onRefresh,
  loading,
}: HeaderProps) {
  return (
    <header className="bg-white border-b border-slate-200 sticky top-0 z-50 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-8 h-8 text-blue-600" />
              <h1 className="text-2xl font-black bg-gradient-to-r from-blue-700 via-indigo-600 to-emerald-600 bg-clip-text text-transparent">
                PiT-HAF Platform
              </h1>
              <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-blue-100 text-blue-800 border border-blue-200">
                Next.js + FastAPI
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Point-in-Time Hierarchical Agentic-RAG Framework cho Chứng khoán Việt Nam
            </p>
          </div>

          {/* Quick Controls Bar */}
          <div className="flex flex-wrap items-center gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Cổ phiếu</label>
              <select
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                className="bg-slate-50 border border-slate-300 rounded-lg px-3 py-1.5 text-sm font-bold text-slate-800 focus:ring-2 focus:ring-blue-500 focus:outline-none"
              >
                <option value="FPT">FPT — Công nghệ</option>
                <option value="HPG">HPG — Thép chu kỳ</option>
                <option value="VNM">VNM — Tiêu dùng / Sữa</option>
                <option value="SSI">SSI — Chứng khoán</option>
                <option value="VCB">VCB — Ngân hàng</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Mốc quyết định (as_of)</label>
              <input
                type="date"
                value={asOfDate}
                onChange={(e) => setAsOfDate(e.target.value)}
                className="bg-slate-50 border border-slate-300 rounded-lg px-3 py-1.5 text-xs font-medium text-slate-700 focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>

            <button
              onClick={onRefresh}
              disabled={loading}
              className="mt-5 bg-blue-600 hover:bg-blue-700 text-white font-medium px-4 py-2 rounded-lg text-xs transition shadow flex items-center gap-1.5 disabled:opacity-50"
            >
              <TrendingUp className="w-3.5 h-3.5" />
              {loading ? "Đang xử lý..." : "Chạy Phân tích"}
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
