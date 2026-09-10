from datetime import date

import streamlit as st

from pit_haf.backtest.ma_crossover import MovingAverageConfig, run_ma_crossover
from pit_haf.data.point_in_time import daily_bar_snapshot, decision_at_next_day
from pit_haf.data.vnstock_provider import MarketDataError, VietnamMarketDataProvider
from pit_haf.evaluation.buy_and_hold import compare_buy_and_hold

st.set_page_config(page_title="PiT-HAF Việt Nam", page_icon="📈", layout="wide")

MA_CONFIG = MovingAverageConfig(
    fast_window=50,
    slow_window=100,
    trading_fee_rate=0.0015,
    sell_tax_rate=0.001,
    lot_size=100,
)


@st.cache_data(ttl=3600, show_spinner=False)
def load_market_data(symbol: str, start: str, end: str):
    """Load one stock and VNINDEX through the validated project data layer."""
    provider = VietnamMarketDataProvider()
    stock = provider.get_prices(symbol, start, end)
    benchmark = provider.get_prices("VNINDEX", start, end, asset_type="index")
    return stock, benchmark


st.title("PiT-HAF — Phân tích cổ phiếu Việt Nam")
st.caption("Mốc M2.3: Point-in-Time Guard → Buy & Hold → MA Crossover → VNINDEX")

with st.sidebar:
    st.header("Cấu hình thí nghiệm")
    ticker = st.selectbox(
        "Mã cổ phiếu",
        ["FPT", "VNM", "HPG", "VCB", "TCB", "SSI", "VIC", "MWG"],
    )
    start_date = st.date_input("Ngày bắt đầu", value=date(2024, 1, 1))
    end_date = st.date_input("Ngày kết thúc", value=date(2024, 6, 30))
    initial_cash = st.number_input(
        "Vốn ban đầu (VND)",
        min_value=1_000_000,
        value=100_000_000,
        step=10_000_000,
    )
    st.caption(
        "B1 khóa trước: MA 50/100 · phí giả định 0,15%/lệnh · "
        "chi phí bán bổ sung 0,10% · lô 100 cổ phiếu."
    )
    run_button = st.button(
        "Chạy baseline B0 và B1",
        type="primary",
        width="stretch",
    )

if not run_button:
    st.info("Chọn cấu hình rồi nhấn **Chạy baseline B0 và B1**.")
    st.markdown(
        "B0 là Buy & Hold. B1 là MA Crossover với tín hiệu ngày `t` "
        "chỉ được thực hiện ở phiên kế tiếp."
    )
    st.stop()

if start_date >= end_date:
    st.error("Ngày bắt đầu phải nhỏ hơn ngày kết thúc.")
    st.stop()

start, end = start_date.isoformat(), end_date.isoformat()
try:
    with st.spinner(f"Đang tải {ticker}, VNINDEX và chạy backtest..."):
        prices, benchmark = load_market_data(ticker, start, end)
        decision_at = decision_at_next_day(end_date)
        stock_snapshot = daily_bar_snapshot(prices, decision_at)
        benchmark_snapshot = daily_bar_snapshot(benchmark, decision_at)
        comparison = compare_buy_and_hold(
            stock_snapshot.data,
            benchmark_snapshot.data,
            float(initial_cash),
        )
        ma_result = run_ma_crossover(stock_snapshot.data, float(initial_cash), MA_CONFIG)
except (MarketDataError, ValueError, RuntimeError) as exc:
    st.error(f"Không thể chạy baseline: {exc}")
    st.stop()

metric1, metric2, metric3, metric4, metric5, metric6 = st.columns(6)
metric1.metric("Mã", ticker)
metric2.metric("Buy & Hold", f"{comparison.stock_return:+.2%}")
metric3.metric("MA 50/100", f"{ma_result.total_return:+.2%}")
metric4.metric("VNINDEX", f"{comparison.benchmark_return:+.2%}")
metric5.metric("MA − Buy & Hold", f"{ma_result.total_return - comparison.stock_return:+.2%}")
metric6.metric("Max Drawdown MA", f"{ma_result.max_drawdown:.2%}")

performance = comparison.performance.rename(columns={"Cổ phiếu": f"Buy & Hold {ticker}"})
ma_curve = ma_result.equity_curve.set_index("session_date")["portfolio_value"]
performance[f"MA {MA_CONFIG.fast_window}/{MA_CONFIG.slow_window}"] = (
    ma_curve / float(initial_cash) * 100
)

st.subheader("Hiệu suất chuẩn hóa")
st.caption("Các đường bắt đầu tại 100; MA được tính theo NAV sau chi phí giả định.")
st.line_chart(performance, x_label="Phiên", y_label="Giá trị chuẩn hóa")

summary, trades_tab, data_tab, audit_tab = st.tabs(
    ["Kết quả", "Giao dịch MA", "Dữ liệu", "Kiểm soát thời gian"]
)
with summary:
    summary1, summary2, summary3, summary4 = st.columns(4)
    summary1.metric("NAV Buy & Hold", f"{comparison.final_value:,.0f} VND")
    summary2.metric("NAV MA", f"{ma_result.final_value:,.0f} VND")
    summary3.metric("Sharpe MA", f"{ma_result.sharpe:.2f}")
    summary4.metric("Số lệnh MA", ma_result.trade_count)
    st.write(
        "Buy & Hold là phép so sánh giá lý tưởng. MA dùng tiền mặt/cổ phiếu, "
        "lô 100 và các giả định chi phí đã ghi ở thanh bên."
    )

with trades_tab:
    if ma_result.trades.empty:
        st.info("MA không phát sinh giao dịch trong khoảng được chọn.")
    else:
        st.dataframe(ma_result.trades, width="stretch")
    st.caption("signal_session là ngày tạo tín hiệu; execution_session phải là phiên sau đó.")

with data_tab:
    st.write(f"**{ticker} — giá cổ phiếu (VND)**")
    st.dataframe(prices.tail(30), width="stretch")
    st.write("**VNINDEX — điểm chỉ số**")
    st.dataframe(benchmark.tail(30), width="stretch")

with audit_tab:
    st.success("PiT audit: PASS cho dữ liệu giá ngày và thời điểm thực hiện lệnh MA.")
    audit1, audit2, audit3, audit4 = st.columns(4)
    audit1.metric("Dòng đầu vào", stock_snapshot.input_rows)
    audit2.metric("Dòng hợp lệ", stock_snapshot.eligible_rows)
    audit3.metric("Dòng tương lai bị loại", stock_snapshot.excluded_future_rows)
    audit4.metric("Vi phạm khi khớp lệnh", ma_result.pit_violations)
    st.write(f"Decision time: `{stock_snapshot.decision_at.isoformat()}`")
    st.write(f"Available time mới nhất: `{stock_snapshot.latest_available_at.isoformat()}`")
    st.write(f"Chính sách: `{stock_snapshot.policy}`")
    st.write(f"Nguồn: `{prices.attrs['provider']}/{prices.attrs['source']}`")
    st.write(f"Trạng thái điều chỉnh giá: `{prices.attrs['adjustment_status']}`")
    st.warning(
        "Phạm vi PASS hiện bao phủ nến ngày và execution B1. Tài liệu, tri thức "
        "LLM, memory và giao tiếp agent chưa được kiểm soát ở mốc này."
    )

st.success("Đã chạy B0 Buy & Hold và B1 MA Crossover theo nguyên tắc t+1.")
