"""
utils.py - Trading performance metrics, AI journal coach feedback,
and dark-slate / neon-emerald Plotly chart builders.
"""

from __future__ import annotations

import calendar as pycal
from datetime import date, datetime
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go

BG_CARD = "#161B22"
BG_TRACK = "#262D38"
EMERALD = "#00E676"
CYAN = "#00E5FF"
CORAL = "#FF5252"
TEXT_PRIMARY = "#F0F6FC"
TEXT_MUTED = "#8B949E"
GRID_COLOR = "rgba(139, 148, 158, 0.14)"


def format_currency(amount: float, symbol: str = "₹", signed: bool = False) -&gt; str:
    """Format currency cleanly with sign support."""
    val = float(amount or 0.0)
    abs_str = f"{abs(val):,.2f}"
    if signed:
        prefix = "+" if val &gt;= 0 else "-"
        return f"{prefix}{symbol}{abs_str}"
    return f"-{symbol}{abs_str}" if val &lt; 0 else f"{symbol}{abs_str}"


def compute_metrics(df: pd.DataFrame, starting_balance: float = 250000.0) -&gt; Dict[str, Any]:
    """Compute core KPIs, 5-axis Trade Score radar metrics, and equity series."""
    if df.empty:
        return {
            "total_trades": 0,
            "wins": 0,
            "losses": 0,
            "win_rate": 0.0,
            "net_pnl": 0.0,
            "return_pct": 0.0,
            "current_balance": starting_balance,
            "profit_factor": 0.0,
            "avg_r": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "max_drawdown": 0.0,
            "trade_score": 0,
            "radar_axes": {
                "Win Rate": 0.0,
                "Profit Factor": 0.0,
                "Risk/Reward": 0.0,
                "Discipline": 0.0,
                "Consistency": 0.0,
            },
            "equity_df": pd.DataFrame(columns=["step", "date", "cum_pnl", "equity"]),
        }

    work = df.copy().sort_values(["trade_date", "entry_time", "id"]).reset_index(drop=True)
    total_trades = len(work)
    wins_df = work[work["pnl"] &gt; 0]
    losses_df = work[work["pnl"] &lt; 0]

    wins = len(wins_df)
    losses = len(losses_df)
    win_rate = (wins / total_trades) * 100.0 if total_trades else 0.0

    net_pnl = float(work["pnl"].sum())
    return_pct = (net_pnl / starting_balance * 100.0) if starting_balance &gt; 0 else 0.0
    current_balance = starting_balance + net_pnl

    gross_profit = float(wins_df["pnl"].sum()) if not wins_df.empty else 0.0
    gross_loss = abs(float(losses_df["pnl"].sum())) if not losses_df.empty else 0.0
    if gross_loss &gt; 0:
        profit_factor = gross_profit / gross_loss
    else:
        profit_factor = 3.0 if gross_profit &gt; 0 else 0.0

    avg_win = float(wins_df["pnl"].mean()) if not wins_df.empty else 0.0
    avg_loss = abs(float(losses_df["pnl"].mean())) if not losses_df.empty else 0.0
    rr_ratio = (avg_win / avg_loss) if avg_loss &gt; 0 else (2.5 if avg_win &gt; 0 else 0.0)
    avg_r = float(work["r_multiple"].mean()) if "r_multiple" in work.columns else 0.0

    # Equity curve &amp; max drawdown
    work["cum_pnl"] = work["pnl"].cumsum()
    work["equity"] = starting_balance + work["cum_pnl"]
    rolling_peak = work["equity"].cummax()
    drawdowns = rolling_peak - work["equity"]
    max_drawdown = float(drawdowns.max()) if not drawdowns.empty else 0.0

    # 5-axis normalized scores (0..100)
    s_win_rate = min(100.0, max(0.0, (win_rate / 75.0) * 100.0))
    s_pf = min(100.0, max(0.0, (profit_factor / 2.6) * 100.0))
    s_rr = min(100.0, max(0.0, (rr_ratio / 2.5) * 100.0))
    avg_disc = float(work["discipline_score"].mean()) if "discipline_score" in work.columns else 4.0
    s_discipline = min(100.0, max(0.0, (avg_disc / 5.0) * 100.0))

    daily_pnl = work.groupby(work["trade_date"].dt.date)["pnl"].sum()
    green_days = int((daily_pnl &gt; 0).sum())
    total_days = len(daily_pnl)
    s_consistency = min(100.0, max(0.0, (green_days / total_days) * 100.0)) if total_days else 0.0

    radar_axes = {
        "Win Rate": round(s_win_rate, 1),
        "Profit Factor": round(s_pf, 1),
        "Risk/Reward": round(s_rr, 1),
        "Discipline": round(s_discipline, 1),
        "Consistency": round(s_consistency, 1),
    }
    trade_score = int(round(sum(radar_axes.values()) / 5.0))

    equity_df = pd.DataFrame(
        {
            "step": np.arange(1, total_trades + 1),
            "date": work["trade_date"],
            "symbol": work["symbol"],
            "pnl": work["pnl"],
            "cum_pnl": work["cum_pnl"],
            "equity": work["equity"],
        }
    )

    return {
        "total_trades": total_trades,
        "wins": wins,
        "losses": losses,
        "win_rate": round(win_rate, 1),
        "net_pnl": round(net_pnl, 2),
        "return_pct": round(return_pct, 1),
        "current_balance": round(current_balance, 2),
        "profit_factor": round(profit_factor, 2),
        "rr_ratio": round(rr_ratio, 2),
        "avg_r": round(avg_r, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "max_drawdown": round(max_drawdown, 2),
        "trade_score": trade_score,
        "radar_axes": radar_axes,
        "equity_df": equity_df,
    }


def generate_ai_journal_rating(df: pd.DataFrame, metrics: Dict[str, Any]) -&gt; Tuple[str, str]:
    """Generate an actionable AI grade (A+ to C) and tailored coaching note from trade patterns."""
    if df.empty:
        return "N/A", "Log your first trade to unlock AI behavioral feedback and discipline scoring."

    score = metrics["trade_score"]
    if score &gt;= 90:
        grade = "A+ Rating"
    elif score &gt;= 82:
        grade = "A- Rating"
    elif score &gt;= 74:
        grade = "B+ Rating"
    elif score &gt;= 65:
        grade = "B Rating"
    else:
        grade = "C+ Rating"

    work = df.copy()
    work["weekday"] = work["trade_date"].dt.day_name()
    by_day = work.groupby("weekday")["pnl"].sum()
    weakest_day = by_day.idxmin() if not by_day.empty else "Fridays"
    weakest_val = float(by_day.min()) if not by_day.empty else 0.0

    mistakes = work[work["mistake_tag"].fillna("None") != "None"]["mistake_tag"].value_counts()
    top_mistake = mistakes.index[0] if not mistakes.empty else None

    strengths: List[str] = []
    if metrics["radar_axes"]["Discipline"] &gt;= 80:
        strengths.append("Discipline")
    if metrics["rr_ratio"] &gt;= 1.8:
        strengths.append("R/R")
    if metrics["win_rate"] &gt;= 60:
        strengths.append("Win Rate")
    strength_txt = " &amp; ".join(strengths[:2]) if strengths else "Execution"

    if weakest_val &lt; 0:
        focus_txt = f"Focus on Consistency on {weakest_day}s"
    elif top_mistake:
        focus_txt = f"Eliminate {top_mistake} setups"
    else:
        focus_txt = "Scale A+ setups gradually while keeping risk capped"

    return grade, f"Great {strength_txt}; {focus_txt}."


# ---------------------------------------------------------------------------
# Plotly Dark-Slate Visual Builders
# ---------------------------------------------------------------------------

def build_goal_ring_chart(pct: float) -&gt; go.Figure:
    """Donut progress ring matching the Plan X25 neon-emerald radial gauge."""
    clamped = max(0.0, min(100.0, float(pct)))
    fig = go.Figure(
        data=[
            go.Pie(
                values=[clamped, max(0.0, 100.0 - clamped)],
                hole=0.76,
                sort=False,
                direction="clockwise",
                textinfo="none",
                hoverinfo="skip",
                marker=dict(colors=[EMERALD, BG_TRACK], line=dict(width=0)),
            )
        ]
    )
    fig.update_layout(
        showlegend=False,
        margin=dict(l=4, r=4, t=4, b=4),
        height=145,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        annotations=[
            dict(
                text=f"&lt;b&gt;{int(round(clamped))}%&lt;/b&gt;",
                x=0.5,
                y=0.5,
                font=dict(size=24, color=TEXT_PRIMARY, family="Inter, sans-serif"),
                showarrow=False,
            )
        ],
    )
    return fig


def build_net_pnl_sparkline(equity_df: pd.DataFrame) -&gt; go.Figure:
    """Borderless cumulative P&amp;L area sparkline for the Total Net P&amp;L card."""
    fig = go.Figure()
    if equity_df.empty:
        x_vals = [0, 1]
        y_vals = [0, 0]
        line_color = EMERALD
        fill_rgba = "rgba(0, 230, 118, 0.18)"
    else:
        x_vals = equity_df["step"].tolist()
        y_vals = equity_df["cum_pnl"].tolist()
        is_pos = y_vals[-1] &gt;= 0
        line_color = EMERALD if is_pos else CORAL
        fill_rgba = "rgba(0, 230, 118, 0.20)" if is_pos else "rgba(255, 82, 82, 0.20)"

    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=y_vals,
            mode="lines",
            line=dict(color=line_color, width=2.6, shape="spline"),
            fill="tozeroy",
            fillcolor=fill_rgba,
            hovertemplate="Trade #%{x}&lt;br&gt;Cum P&amp;L: %{y:,.2f}&lt;extra&gt;&lt;/extra&gt;",
        )
    )
    fig.update_layout(
        height=95,
        margin=dict(l=0, r=0, t=6, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        xaxis=dict(visible=False, showgrid=False),
        yaxis=dict(visible=False, showgrid=False),
    )
    return fig


def build_trade_score_radar(radar_axes: Dict[str, float]) -&gt; go.Figure:
    """5-Axis Scatterpolar radar chart (Win Rate, Profit Factor, Risk/Reward, Discipline, Consistency)."""
    categories = list(radar_axes.keys())
    values = list(radar_axes.values())
    categories_closed = categories + [categories[0]]
    values_closed = values + [values[0]]

    fig = go.Figure(
        data=[
            go.Scatterpolar(
                r=values_closed,
                theta=categories_closed,
                fill="toself",
                fillcolor="rgba(0, 230, 118, 0.22)",
                line=dict(color=EMERALD, width=2.2),
                marker=dict(size=6, color=EMERALD),
                hovertemplate="%{theta}: %{r:.1f}/100&lt;extra&gt;&lt;/extra&gt;",
            )
        ]
    )
    fig.update_layout(
        height=240,
        margin=dict(l=38, r=38, t=22, b=22),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                showticklabels=False,
                gridcolor=GRID_COLOR,
                linecolor=GRID_COLOR,
            ),
            angularaxis=dict(
                tickfont=dict(size=11, color=TEXT_PRIMARY),
                gridcolor=GRID_COLOR,
                linecolor=GRID_COLOR,
            ),
        ),
    )
    return fig


def build_equity_curve_chart(equity_df: pd.DataFrame, currency_symbol: str = "₹", height: int = 230) -&gt; go.Figure:
    """Cyan/emerald area chart of cumulative account equity over trade sequence."""
    fig = go.Figure()
    if not equity_df.empty:
        fig.add_trace(
            go.Scatter(
                x=equity_df["step"],
                y=equity_df["equity"],
                mode="lines",
                line=dict(color=CYAN, width=2.4, shape="spline"),
                fill="tozeroy",
                fillcolor="rgba(0, 229, 255, 0.16)",
                hovertemplate=f"Trade #%{{x}}&lt;br&gt;Equity: {currency_symbol}%{{y:,.2f}}&lt;extra&gt;&lt;/extra&gt;",
            )
        )
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=12, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        xaxis=dict(showgrid=False, tickfont=dict(color=TEXT_MUTED, size=10)),
        yaxis=dict(showgrid=True, gridcolor=GRID_COLOR, tickfont=dict(color=TEXT_MUTED, size=10)),
    )
    return fig


def build_pnl_by_symbol_chart(df: pd.DataFrame, currency_symbol: str = "₹", height: int = 230) -&gt; go.Figure:
    """Horizontal bar breakdown of net P&amp;L by trading symbol (emerald vs coral)."""
    fig = go.Figure()
    if not df.empty:
        grouped = df.groupby("symbol", as_index=False)["pnl"].sum().sort_values("pnl", ascending=True).tail(8)
        colors = [EMERALD if v &gt;= 0 else CORAL for v in grouped["pnl"]]
        fig.add_trace(
            go.Bar(
                x=grouped["pnl"],
                y=grouped["symbol"],
                orientation="h",
                marker=dict(color=colors, line=dict(width=0)),
                hovertemplate=f"%{{y}}: {currency_symbol}%{{x:,.2f}}&lt;extra&gt;&lt;/extra&gt;",
            )
        )
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=12, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        xaxis=dict(showgrid=True, gridcolor=GRID_COLOR, zeroline=True, zerolinecolor=GRID_COLOR, tickfont=dict(color=TEXT_MUTED, size=10)),
        yaxis=dict(showgrid=False, tickfont=dict(color=TEXT_PRIMARY, size=11)),
    )
    return fig


def build_daily_pnl_bar_chart(df: pd.DataFrame, currency_symbol: str = "₹") -&gt; go.Figure:
    """Vertical bar chart of P&amp;L day by day (green positive days, red negative days)."""
    fig = go.Figure()
    if not df.empty:
        daily = df.groupby(df["trade_date"].dt.strftime("%b %d"), sort=False)["pnl"].sum().reset_index()
        daily.columns = ["day_label", "pnl"]
        colors = [EMERALD if v &gt;= 0 else CORAL for v in daily["pnl"]]
        fig.add_trace(
            go.Bar(
                x=daily["day_label"],
                y=daily["pnl"],
                marker=dict(color=colors),
                hovertemplate=f"%{{x}}&lt;br&gt;Daily P&amp;L: {currency_symbol}%{{y:,.2f}}&lt;extra&gt;&lt;/extra&gt;",
            )
        )
    fig.update_layout(
        height=230,
        margin=dict(l=8, r=8, t=12, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        xaxis=dict(showgrid=False, tickfont=dict(color=TEXT_MUTED, size=10)),
        yaxis=dict(showgrid=True, gridcolor=GRID_COLOR, zeroline=True, zerolinecolor=GRID_COLOR, tickfont=dict(color=TEXT_MUTED, size=10)),
    )
    return fig


def render_monthly_calendar_html(df: pd.DataFrame, year: int, month: int, currency_symbol: str = "₹") -&gt; str:
    """Build a dark-themed HTML grid for the Monthly Trading Calendar with green/red day blocks."""
    daily_map: Dict[date, Tuple[float, int]] = {}
    if not df.empty:
        filtered = df[(df["trade_date"].dt.year == year) &amp; (df["trade_date"].dt.month == month)]
        for d_key, grp in filtered.groupby(filtered["trade_date"].dt.date):
            daily_map[d_key] = (float(grp["pnl"].sum()), len(grp))

    cal = pycal.Calendar(firstweekday=0)
    weeks = cal.monthdatescalendar(year, month)
    headers = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    header_html = "".join(
        f"&lt;div style='text-align:center;color:#8B949E;font-size:11px;font-weight:600;padding-bottom:6px;'&gt;{h}&lt;/div&gt;"
        for h in headers
    )

    cells: List[str] = []
    for week in weeks:
        for day_obj in week:
            if day_obj.month != month:
                cells.append("&lt;div style='background:#0E1117;border-radius:8px;min-height:52px;opacity:0.35;'&gt;&lt;/div&gt;")
                continue
            if day_obj in daily_map:
                pnl_val, cnt = daily_map[day_obj]
                if pnl_val &gt; 0:
                    bg = "rgba(0, 230, 118, 0.20)"
                    border = "1px solid rgba(0, 230, 118, 0.55)"
                    txt_color = "#00E676"
                elif pnl_val &lt; 0:
                    bg = "rgba(255, 82, 82, 0.20)"
                    border = "1px solid rgba(255, 82, 82, 0.55)"
                    txt_color = "#FF5252"
                else:
                    bg = "#21262D"
                    border = "1px solid #30363D"
                    txt_color = "#C9D1D9"
                pnl_short = f"{currency_symbol}{abs(pnl_val):,.0f}"
                sign = "+" if pnl_val &gt; 0 else ("-" if pnl_val &lt; 0 else "")
                cells.append(
                    f"&lt;div style='background:{bg};border:{border};border-radius:8px;padding:5px;min-height:52px;'&gt;"
                    f"&lt;div style='font-size:11px;color:#F0F6FC;font-weight:600;'&gt;{day_obj.day}&lt;/div&gt;"
                    f"&lt;div style='font-size:11px;color:{txt_color};font-weight:700;margin-top:2px;'&gt;{sign}{pnl_short}&lt;/div&gt;"
                    f"&lt;div style='font-size:9px;color:#8B949E;'&gt;{cnt} tr&lt;/div&gt;"
                    "&lt;/div&gt;"
                )
            else:
                cells.append(
                    f"&lt;div style='background:#161B22;border:1px solid #262D38;border-radius:8px;padding:5px;min-height:52px;'&gt;"
                    f"&lt;div style='font-size:11px;color:#8B949E;'&gt;{day_obj.day}&lt;/div&gt;"
                    "&lt;/div&gt;"
                )

    return (
        "&lt;div style='display:grid;grid-template-columns:repeat(7,1fr);gap:6px;margin-top:8px;'&gt;"
        f"{header_html}{''.join(cells)}"
        "&lt;/div&gt;"
    )
