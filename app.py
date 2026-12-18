Complete Streamlit Trading Journal (copy-ready, zero HTML entities)
​import datetime
import pandas as pd
import streamlit as st
​st.set_page_config(
page_title="Trading Journal",
page_icon="📈",
layout="wide",
initial_sidebar_state="expanded",
)
​st.markdown(
"""
<style>
.stApp {
background-color: #0f172a;
color: #f8fafc;
}
[data-testid="stSidebar"] {
background-color: #1e293b;
}
</style>
""",
unsafe_allow_html=True,
)
​SETUPS = ["Breakout", "Pullback", "VWAP Rejection", "Gap Fill", "Reversal", "Other"]
​def get_default_trades():
data = [
{
"id": 1,
"date": datetime.date(2026, 6, 1),
"symbol": "AAPL",
"side": "Long",
"setup": "Breakout",
"entry_price": 192.50,
"exit_price": 197.31,
"shares": 10,
"pnl": 48.10,
"return_pct": 2.50,
"notes": "Clean opening range breakout with strong volume.",
},
{
"id": 2,
"date": datetime.date(2026, 6, 2),
"symbol": "TSLA",
"side": "Short",
"setup": "VWAP Rejection",
"entry_price": 180.00,
"exit_price": 182.16,
"shares": 5,
"pnl": -10.80,
"return_pct": -1.20,
"notes": "Stopped out on midday reversal; entered too early.",
},
{
"id": 3,
"date": datetime.date(2026, 6, 3),
"symbol": "NVDA",
"side": "Long",
"setup": "Pullback",
"entry_price": 115.00,
"exit_price": 119.60,
"shares": 15,
"pnl": 69.00,
"return_pct": 4.00,
"notes": "Held support at 20 EMA and trailed stop cleanly.",
},
{
"id": 4,
"date": datetime.date(2026, 6, 5),
"symbol": "MSFT",
"side": "Long",
"setup": "Breakout",
"entry_price": 420.00,
"exit_price": 428.40,
"shares": 8,
"pnl": 67.20,
"return_pct": 2.00,
"notes": "Followed plan; exited near daily resistance.",
},
{
"id": 5,
"date": datetime.date(2026, 6, 8),
"symbol": "AMD",
"side": "Short",
"setup": "Gap Fill",
"entry_price": 164.00,
"exit_price": 160.72,
"shares": 12,
"pnl": 39.36,
"return_pct": 2.00,
"notes": "Smooth fade after morning exhaustion candle.",
},
]
return pd.DataFrame(data)
​def init_state():
if "trades" not in st.session_state:
st.session_state.trades = get_default_trades()
if "settings" not in st.session_state:
st.session_state.settings = {
"starting_capital": 10000.0,
"risk_per_trade_pct": 1.0,
"currency": "$",
"default_setup": "Breakout",
}
​def compute_metrics(df, starting_capital):
if df.empty:
return {
"total_pnl": 0.0,
"win_rate": 0.0,
"total_trades": 0,
"avg_return_pct": 0.0,
"profit_factor": 0.0,
"current_equity": starting_capital,
}
total_pnl = float(df["pnl"].sum())
total_trades = len(df)
wins = df[df["pnl"] > 0]
losses = df[df["pnl"] < 0]
win_rate = (len(wins) / total_trades) * 100.0 if total_trades > 0 else 0.0
avg_return_pct = float(df["return_pct"].mean())
gross_profit = float(wins["pnl"].sum()) if not wins.empty else 0.0
gross_loss = abs(float(losses["pnl"].sum())) if not losses.empty else 0.0
profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else gross_profit
return {
"total_pnl": total_pnl,
"win_rate": win_rate,
"total_trades": total_trades,
"avg_return_pct": avg_return_pct,
"profit_factor": profit_factor,
"current_equity": starting_capital + total_pnl,
}
​def render_dashboard_view(df, settings):
st.header("📊 Trading Dashboard")
currency = settings["currency"]
metrics = compute_metrics(df, settings["starting_capital"])
​def render_analysis_view(df, settings):
st.header("🔍 Trading Analysis")
if df.empty:
st.info("No trades available for analysis.")
return
​def render_journal_view(df, settings):
st.header("📓 Trade Journal")
currency = settings["currency"]
​def render_settings_view(df, settings):
st.header("⚙️ Settings")
​def main():
init_state()
df = st.session_state.trades
settings = st.session_state.settings
​if name == "main":
main()
