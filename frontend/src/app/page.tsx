"use client";

import React, { useEffect, useState } from "react";
import Header from "@/components/Header";
import DecisionHero from "@/components/DecisionHero";
import SpecialistCards from "@/components/SpecialistCards";
import BacktestView from "@/components/BacktestView";
import TechnicalChartView from "@/components/TechnicalChartView";
import AblationView from "@/components/AblationView";
import {
  AgentDecisionResponse,
  BacktestResponse,
  MarketPricesResponse,
  fetchAgentDecision,
  fetchMarketPrices,
  runBacktest,
} from "@/lib/api";
import { Activity, BarChart2, FlaskConical, Shield, Layers } from "lucide-react";

export default function DashboardPage() {
  const [symbol, setSymbol] = useState("FPT");
  const [startDate, setStartDate] = useState("2024-01-01");
  const [endDate, setEndDate] = useState("2024-06-30");
  const [asOfDate, setAsOfDate] = useState("2024-06-30");

  const [activeTab, setActiveTab] = useState<"decision" | "baselines" | "technical" | "ablation">("decision");
  const [loading, setLoading] = useState(false);

  const [decision, setDecision] = useState<AgentDecisionResponse | null>(null);
  const [backtest, setBacktest] = useState<BacktestResponse | null>(null);
  const [marketPrices, setMarketPrices] = useState<MarketPricesResponse | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setConnectionError(null);
    try {
      const asOfTime = `${asOfDate}T15:00:00+07:00`;
      const [decRes, btRes, mpRes] = await Promise.all([
        fetchAgentDecision(symbol, asOfTime, startDate),
        runBacktest(symbol, startDate, endDate, asOfDate),
        fetchMarketPrices(symbol, startDate, endDate, asOfDate),
      ]);
      setDecision(decRes);
      setBacktest(btRes);
      setMarketPrices(mpRes);
    } catch (err: any) {
      console.error("Error loading dashboard data:", err);
      setConnectionError(
        err.message || "Không thể kết nối đến Backend FastAPI tại http://127.0.0.1:8000."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [symbol, asOfDate]);

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <Header
        symbol={symbol}
        setSymbol={setSymbol}
        startDate={startDate}
        setStartDate={setStartDate}
        endDate={endDate}
        setEndDate={setEndDate}
        asOfDate={asOfDate}
        setAsOfDate={setAsOfDate}
        onRefresh={loadData}
        loading={loading}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {/* Connection Error Banner */}
        {connectionError && (
          <div className="bg-rose-50 border-l-4 border-rose-500 p-4 rounded-r-xl shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h4 className="text-sm font-bold text-rose-900 flex items-center gap-2">
                <span>⚠️</span> Chưa kết nối được với Backend FastAPI
              </h4>
              <p className="text-xs text-rose-700 mt-1">{connectionError}</p>
              <div className="mt-2 bg-rose-100/80 p-2 rounded text-xs font-mono text-rose-900">
                Hãy mở PowerShell tại thư mục dự án và chạy: <b>.\run.ps1 api</b>
              </div>
            </div>
            <button
              onClick={loadData}
              className="bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold px-4 py-2 rounded-lg shadow-sm transition whitespace-nowrap self-start sm:self-center"
            >
              Thử lại kết nối
            </button>
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="flex border-b border-slate-200 gap-6 text-sm font-bold">
          <button
            onClick={() => setActiveTab("decision")}
            className={`pb-3 flex items-center gap-2 border-b-2 transition ${
              activeTab === "decision"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Shield className="w-4 h-4" />
            1. Quyết định Agentic AI & Audit
          </button>

          <button
            onClick={() => setActiveTab("baselines")}
            className={`pb-3 flex items-center gap-2 border-b-2 transition ${
              activeTab === "baselines"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <BarChart2 className="w-4 h-4" />
            2. So sánh Chiến lược Baseline
          </button>

          <button
            onClick={() => setActiveTab("technical")}
            className={`pb-3 flex items-center gap-2 border-b-2 transition ${
              activeTab === "technical"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Activity className="w-4 h-4" />
            3. Biểu đồ Kỹ thuật OHLCV
          </button>

          <button
            onClick={() => setActiveTab("ablation")}
            className={`pb-3 flex items-center gap-2 border-b-2 transition ${
              activeTab === "ablation"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <FlaskConical className="w-4 h-4" />
            4. Thí nghiệm Bóc tách (Ablation)
          </button>
        </div>

        {/* Tab 1: Agent Decision & Specialist Memos */}
        {activeTab === "decision" && (
          <div className="space-y-6">
            <DecisionHero decision={decision} loading={loading} />
            {decision && (
              <SpecialistCards memos={decision.memos} auditRecord={decision.audit_record} />
            )}
          </div>
        )}

        {/* Tab 2: Look-Ahead-Bench Baselines */}
        {activeTab === "baselines" && <BacktestView data={backtest} loading={loading} />}

        {/* Tab 3: Technical Indicators */}
        {activeTab === "technical" && (
          <TechnicalChartView data={marketPrices?.data || []} symbol={symbol} />
        )}

        {/* Tab 4: Empirical Ablation Benchmark */}
        {activeTab === "ablation" && (
          <AblationView symbol={symbol} startDate={startDate} endDate={endDate} />
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-white py-6 mt-12">
        <div className="max-w-7xl mx-auto px-4 text-center text-xs text-slate-400">
          PiT-HAF: Point-in-Time Hierarchical Agentic-RAG Framework &copy; 2026. Khóa luận Tốt nghiệp.
        </div>
      </footer>
    </div>
  );
}
