import React from "react";
import { MarketPriceRecord } from "@/lib/api";
import { LineChart, BarChart2 } from "lucide-react";

interface TechnicalChartViewProps {
  data: MarketPriceRecord[];
  symbol: string;
}

export default function TechnicalChartView({ data, symbol }: TechnicalChartViewProps) {
  if (!data || data.length === 0) return null;

  const minPrice = Math.min(...data.map((d) => d.low));
  const maxPrice = Math.max(...data.map((d) => d.high));
  const range = maxPrice - minPrice || 1;

  const latest = data[data.length - 1];

  return (
    <div className="space-y-6">
      {/* Overview Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <span className="text-xs text-slate-400 font-medium block">Giá đóng cửa gần nhất</span>
          <span className="text-xl font-black text-slate-800">{latest.close.toLocaleString()} VND</span>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <span className="text-xs text-slate-400 font-medium block">SMA (20) / SMA (50)</span>
          <span className="text-xl font-black text-blue-600">
            {latest.sma_20.toLocaleString()} / {latest.sma_50.toLocaleString()}
          </span>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <span className="text-xs text-slate-400 font-medium block">RSI (14)</span>
          <span className="text-xl font-black text-purple-600">{latest.rsi_14.toFixed(1)}</span>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <span className="text-xs text-slate-400 font-medium block">MACD Line</span>
          <span className="text-xl font-black text-indigo-600">{latest.macd.toFixed(2)}</span>
        </div>
      </div>

      {/* Price Chart SVG */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
        <div className="flex items-center justify-between pb-4 border-b border-slate-100 mb-4">
          <div className="flex items-center gap-2">
            <LineChart className="w-5 h-5 text-blue-600" />
            <h3 className="font-bold text-slate-800 text-sm">Biểu đồ Kỹ thuật {symbol} (VND)</h3>
          </div>
          <div className="flex items-center gap-4 text-xs">
            <span className="flex items-center gap-1 text-blue-600 font-medium">
              <span className="w-3 h-0.5 bg-blue-600" /> SMA 20
            </span>
            <span className="flex items-center gap-1 text-amber-500 font-medium">
              <span className="w-3 h-0.5 bg-amber-500" /> SMA 50
            </span>
          </div>
        </div>

        <div className="relative h-72 w-full">
          <svg className="w-full h-full" viewBox="0 0 1000 300" preserveAspectRatio="none">
            {/* Grid */}
            <line x1="0" y1="75" x2="1000" y2="75" stroke="#f1f5f9" strokeWidth="1" />
            <line x1="0" y1="150" x2="1000" y2="150" stroke="#f1f5f9" strokeWidth="1" />
            <line x1="0" y1="225" x2="1000" y2="225" stroke="#f1f5f9" strokeWidth="1" />

            {/* Candlestick bars */}
            {data.map((d, i) => {
              const x = (i / (data.length - 1)) * 980 + 10;
              const yHigh = 280 - ((d.high - minPrice) / range) * 260;
              const yLow = 280 - ((d.low - minPrice) / range) * 260;
              const yOpen = 280 - ((d.open - minPrice) / range) * 260;
              const yClose = 280 - ((d.close - minPrice) / range) * 260;
              const isUp = d.close >= d.open;

              return (
                <g key={i}>
                  {/* Wick */}
                  <line x1={x} y1={yHigh} x2={x} y2={yLow} stroke={isUp ? "#10b981" : "#ef4444"} strokeWidth="1" />
                  {/* Body */}
                  <rect
                    x={x - 2.5}
                    y={Math.min(yOpen, yClose)}
                    width="5"
                    height={Math.max(Math.abs(yClose - yOpen), 1)}
                    fill={isUp ? "#10b981" : "#ef4444"}
                  />
                </g>
              );
            })}

            {/* SMA 20 Line */}
            <polyline
              fill="none"
              stroke="#2563eb"
              strokeWidth="2"
              points={data
                .map((d, i) => {
                  const x = (i / (data.length - 1)) * 980 + 10;
                  const y = 280 - ((d.sma_20 - minPrice) / range) * 260;
                  return `${x},${y}`;
                })
                .join(" ")}
            />

            {/* SMA 50 Line */}
            <polyline
              fill="none"
              stroke="#f59e0b"
              strokeWidth="1.5"
              strokeDasharray="3"
              points={data
                .map((d, i) => {
                  const x = (i / (data.length - 1)) * 980 + 10;
                  const y = 280 - ((d.sma_50 - minPrice) / range) * 260;
                  return `${x},${y}`;
                })
                .join(" ")}
            />
          </svg>
        </div>

        <div className="flex justify-between text-[11px] text-slate-400 mt-2">
          <span>{data[0]?.session_date}</span>
          <span>{data[Math.floor(data.length / 2)]?.session_date}</span>
          <span>{latest?.session_date}</span>
        </div>
      </div>
    </div>
  );
}
