from datetime import date

import streamlit as st

from pit_haf.data.vnstock_provider import MarketDataError, VietnamMarketDataProvider
from pit_haf.evaluation.buy_and_hold import compare_buy_and_hold

st.set_page_config(page_title="PiT-HAF Việt Nam", page_icon="📈", layout="wide")


@st.cache_data(ttl=3600, show_spinner=False)
def load_market_data(symbol: str, start: str, end: str):
    """Load one stock and VNINDEX through the validated project data layer."""
    provider = VietnamMarketDataProvider()
    stock = provider.get_prices(symbol, start, end)
    benchmark = provider.get_prices("VNINDEX", start, end, asset_type="index")
    return stock, benchmark


st.title("PiT-HAF — Phân tích cổ phiếu Việt Nam")
st.caption("Mốc M2.1: dữ liệu Vnstock/KBS → Buy & Hold → so sánh VNINDEX")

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
    run_button = st.button(
        "Tải dữ liệu và chạy Buy & Hold",
        type="primary",
        width="stretch",
    )

if not run_button:
    st.info("Chọn cấu hình rồi nhấn **Tải dữ liệu và chạy Buy & Hold**.")
    st.markdown(
        "Dữ liệu giá đã được nối với thị trường Việt Nam. "
        "Mốc này chưa có Technical Agent, RAG hoặc giao dịch thật."
    )
    st.stop()

if start_date >= end_date:
    st.error("Ngày bắt đầu phải nhỏ hơn ngày kết thúc.")
    st.stop()

start, end = start_date.isoformat(), end_date.isoformat()
try:
    with st.spinner(f"Đang tải {ticker} và VNINDEX từ Vnstock/KBS..."):
        prices, benchmark = load_market_data(ticker, start, end)
        comparison = compare_buy_and_hold(prices, benchmark, float(initial_cash))
except (MarketDataError, ValueError) as exc:
    st.error(f"Không thể chạy phép so sánh: {exc}")
    st.stop()

metric1, metric2, metric3, metric4, metric5 = st.columns(5)
metric1.metric("Mã", ticker)
metric2.metric("Số phiên chung", comparison.sessions)
metric3.metric("Buy & Hold", f"{comparison.stock_return:+.2%}")
metric4.metric("VNINDEX", f"{comparison.benchmark_return:+.2%}")
metric5.metric("Alpha", f"{comparison.alpha:+.2%}")

st.subheader("Hiệu suất chuẩn hóa")
st.caption("Cả hai đường bắt đầu tại 100 và chỉ dùng các phiên có ở cả hai chuỗi.")
st.line_chart(comparison.performance, x_label="Phiên", y_label="Giá trị chuẩn hóa")

summary, data_tab, audit_tab = st.tabs(["Kết quả", "Dữ liệu", "Kiểm soát thời gian"])
with summary:
    st.metric("Giá trị danh mục cuối kỳ", f"{comparison.final_value:,.0f} VND")
    st.write(
        f"Nếu mua **{ticker}** tại giá đóng cửa của phiên chung đầu tiên và giữ "
        f"đến phiên chung cuối, {initial_cash:,.0f} VND trở thành "
        f"{comparison.final_value:,.0f} VND."
    )

with data_tab:
    st.write(f"**{ticker} — giá cổ phiếu (VND)**")
    st.dataframe(prices.tail(30), width="stretch")
    st.write("**VNINDEX — điểm chỉ số**")
    st.dataframe(benchmark.tail(30), width="stretch")

with audit_tab:
    st.warning(
        "Mức kiểm soát hiện tại: chỉ giới hạn theo session_date. "
        "Đây chưa phải Point-in-Time Guard hoàn chỉnh."
    )
    st.write(f"Khoảng yêu cầu: `{start}` → `{end}`")
    st.write(f"Nguồn: `{prices.attrs['provider']}/{prices.attrs['source']}`")
    st.write(f"Đơn vị cổ phiếu: `{prices.attrs['price_unit']}`")
    st.write(f"Trạng thái điều chỉnh giá: `{prices.attrs['adjustment_status']}`")
    st.write(
        "`session_date` là nhãn phiên giao dịch; chưa mô tả thời điểm dữ liệu thực sự "
        "có thể được sử dụng (`available_at`)."
    )

st.success("Đã hoàn thành baseline Buy & Hold cho cổ phiếu Việt Nam và VNINDEX.")
