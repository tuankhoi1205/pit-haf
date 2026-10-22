import React from "react";
import { BacktestResponse } from "@/lib/api";
import { BarChart3, TrendingUp, ShieldCheck, ArrowDownRight, Layers } from "lucide-react";

interface BacktestViewProps {
  data: BacktestResponse | null;
  loading: boolean;
}

export default function BacktestView({ data, loading }: BacktestViewProps) {
  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-500 animate-pulse">
        Đang chạy mô phỏng backtest 5 chiến lược định lượng...
      </div>
    );
  }

  if (!data || !data.strategies) return null;

  const bh = data.strategies.buy_and_hold?.metrics;

  const strategiesList = Object.values(data.strategies);

  // Helper for simple SVG chart normalization
  const firstStrategy = strategiesList[0];
  const dates = firstStrategy?.dates || [];
  const maxEquity = Math.max(...strategiesList.flatMap((s) => s.equity || [100000000]));
  const minEquity = Math.min(...strategiesList.flatMap((s) => s.equity || [100000000]));
  const range = maxEquity - minEquity || 1;

  const colors: Record<string, string> = {
    buy_and_hold: "#2563eb",
    vnindex_benchmark: "#64748b",
    ma_crossover: "#10b981",
    momentum: "#f59e0b",
    mean_reversion: "#8b5cf6",
  };

  return (
    <div className="space-y-6">
      {/* Top Metrics Cards */}
      {bh && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-xs text-slate-400 font-medium block">Lợi suất Buy & Hold</span>
            <span className={`text-xl font-black ${bh.total_return >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
              {(bh.total_return * 100).toFixed(2)}%
            </span>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-xs text-slate-400 font-medium block">Lợi suất năm (CAGR)</span>
            <span className="text-xl font-black text-slate-800">
              {(bh.annualized_return * 100).toFixed(2)}%
            </span>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-xs text-slate-400 font-medium block">Sharpe Ratio (Rf=4%)</span>
            <span className="text-xl font-black text-indigo-600">
              {bh.sharpe_ratio.toFixed(2)}
            </span>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-xs text-slate-400 font-medium block">Sortino Ratio</span>
            <span className="text-xl font-black text-blue-600">
              {bh.sortino_ratio.toFixed(2)}
            </span>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <span className="text-xs text-slate-400 font-medium block">Max Drawdown</span>
            <span className="text-xl font-black text-rose-600">
              {(bh.max_drawdown * 100).toFixed(2)}%
            </span>
          </div>
        </div>
      )}

      {/* Comparative Equity Chart (Clean SVG) */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-slate-100 gap-2">
          <div className="flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-blue-600" />
            <h3 className="font-bold text-slate-800 text-sm">
              Đường cong Tăng trưởng Tài sản (Equity Curves - VND)
            </h3>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-xs">
            {Object.entries(data.strategies).map(([k, s]) => (
              <span key={k} className="flex items-center gap-1 font-medium text-slate-600">
                <span className="w-3 h-3 rounded-full" style={{ backgroundColor: colors[k] || "#000" }} />
                {s.strategy_name}
              </span>
            ))}
          </div>
        </div>

        <div className="mt-4 relative h-64 w-full">
          <svg className="w-full h-full" viewBox="0 0 1000 300" preserveAspectRatio="none">
            {/* Grid lines */}
            <line x1="0" y1="50" x2="1000" y2="50" stroke="#f1f5f9" strokeWidth="1" />
            <line x1="0" y1="150" x2="1000" y2="150" stroke="#f1f5f9" strokeWidth="1" />
            <line x1="0" y1="250" x2="1000" y2="250" stroke="#f1f5f9" strokeWidth="1" />

            {/* Lines for each strategy */}
            {Object.entries(data.strategies).map(([k, s]) => {
              if (!s.equity || s.equity.length === 0) return null;
              const points = s.equity.map((val, i) => {
                const x = (i / (s.equity.length - 1)) * 1000;
                const y = 280 - ((val - minEquity) / range) * 260;
                return `${x},${y}`;
              }).join(" ");

              return (
                <polyline
                  key={k}
                  fill="none"
                  stroke={colors[k] || "#3b82f6"}
                  strokeWidth={k === "buy_and_hold" ? "3" : "1.8"}
                  strokeDasharray={k === "vnindex_benchmark" ? "4" : "none"}
                  points={points}
                />
              );
            })}
          </svg>
        </div>
        <div className="flex justify-between text-[11px] text-slate-400 mt-2 px-1">
          <span>{dates[0]}</span>
          <span>{dates[Math.floor(dates.length / 2)]}</span>
          <span>{dates[dates.length - 1]}</span>
        </div>
      </div>

      {/* Comparison Table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center gap-2">
          <BarChart3 className="w-4 h-4 text-slate-500" />
          <h3 className="font-bold text-slate-800 text-sm">
            Bảng Đối chiếu Hiệu suất Khoa học (Look-Ahead-Bench Standards)
          </h3>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-200">
              <tr>
                <th className="px-5 py-3">Chiến lược</th>
                <th className="px-4 py-3">Lợi suất tổng</th>
                <th className="px-4 py-3">CAGR</th>
                <th className="px-4 py-3">Biến động năm</th>
                <th className="px-4 py-3">Sharpe (4%)</th>
                <th className="px-4 py-3">Sortino</th>
                <th className="px-4 py-3">Max Drawdown</th>
                <th className="px-4 py-3">Số lệnh</th>
                <th className="px-5 py-3 text-right">Tài sản cuối (VND)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {Object.entries(data.strategies).map(([k, s]) => {
                const m = s.metrics;
                return (
                  <tr key={k} className="hover:bg-slate-50 transition">
                    <td className="px-5 py-3.5 font-bold text-slate-800 flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: colors[k] || "#000" }} />
                      {s.strategy_name}
                    </td>
                    <td className={`px-4 py-3.5 font-bold ${m.total_return >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                      {(m.total_return * 100).toFixed(2)}%
                    </td>
                    <td className="px-4 py-3.5 text-slate-700">{(m.annualized_return * 100).toFixed(2)}%</td>
                    <td className="px-4 py-3.5 text-slate-700">{(m.annualized_volatility * 100).toFixed(2)}%</td>
                    <td className="px-4 py-3.5 font-semibold text-slate-800">{m.sharpe_ratio.toFixed(2)}</td>
                    <td className="px-4 py-3.5 text-slate-700">{m.sortino_ratio.toFixed(2)}</td>
                    <td className="px-4 py-3.5 text-rose-600 font-semibold">{(m.max_drawdown * 100).toFixed(2)}%</td>
                    <td className="px-4 py-3.5 text-slate-600">{m.trades_count}</td>
                    <td className="px-5 py-3.5 text-right font-bold text-slate-900">
                      {Math.round(m.final_equity).toLocaleString()} VND
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
