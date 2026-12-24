"""Chart builders — every chart is fed by real API records."""
from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go

NAVY = "#0B2545"
TEAL = "#0FA3B1"
GREEN = "#10B981"
ORANGE = "#F59E0B"
RED = "#EF4444"

PALETTE = ["#0B2545", "#0FA3B1", "#10B981", "#F59E0B", "#6366F1",
           "#EC4899", "#14B8A6", "#8B5CF6", "#84CC16", "#F43F5E"]


def category_pie(rows: list[dict]):
    if not rows:
        return None
    fig = px.pie(
        rows, names="label", values="count", hole=0.55,
        color_discrete_sequence=PALETTE,
    )
    fig.update_traces(textposition="inside", textinfo="percent+label",
                      marker=dict(line=dict(color="white", width=2)))
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), height=330,
                      font=dict(size=12), showlegend=False)
    return fig


def entity_bar(rows: list[dict]):
    if not rows:
        return None
    rows = sorted(rows, key=lambda r: -r["count"])
    fig = go.Figure(go.Bar(
        x=[r["entity_type"].replace("_", " ").title() for r in rows],
        y=[r["count"] for r in rows],
        marker_color=TEAL, text=[r["count"] for r in rows], textposition="outside",
    ))
    fig.update_layout(margin=dict(l=10, r=10, t=24, b=10), height=300,
                      yaxis_title="Sessions", xaxis_title="",
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
    fig.update_yaxes(gridcolor="#EDF2F7")
    return fig


def readiness_gauge(score: float):
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number={"suffix": "/100", "font": {"color": NAVY, "size": 30}},
        gauge={
            "axis": {"range": [0, 100], "tickcolor": "#64748B"},
            "bar": {"color": TEAL, "thickness": 0.35},
            "steps": [
                {"range": [0, 50], "color": "#FEE2E2"},
                {"range": [50, 75], "color": "#FEF3C7"},
                {"range": [75, 100], "color": "#D1FAE5"},
            ],
            "threshold": {"line": {"color": NAVY, "width": 4}, "thickness": 0.9, "value": score},
        },
    ))
    fig.update_layout(margin=dict(l=30, r=30, t=30, b=10), height=260,
                      paper_bgcolor="rgba(0,0,0,0)")
    return fig


def status_donut(rows: list[dict], title: str = ""):
    if not rows:
        return None
    fig = px.pie(rows, names="status", values="count", hole=0.62,
                 color_discrete_sequence=PALETTE)
    fig.update_traces(textinfo="label+value",
                      marker=dict(line=dict(color="white", width=2)))
    fig.update_layout(margin=dict(l=10, r=10, t=30 if title else 10, b=10),
                      height=300, title=title, title_font_size=13,
                      showlegend=False, font=dict(size=12))
    return fig


def trend_line(rows: list[dict]):
    if not rows:
        return None
    fig = go.Figure(go.Scatter(
        x=[r["date"] for r in rows], y=[r["count"] for r in rows],
        mode="lines+markers", line=dict(color=TEAL, width=3),
        fill="tozeroy", fillcolor="rgba(15,163,177,0.12)",
        marker=dict(size=7, color=NAVY),
    ))
    fig.update_layout(margin=dict(l=10, r=10, t=24, b=10), height=280,
                      yaxis_title="New sessions", plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)")
    fig.update_yaxes(gridcolor="#EDF2F7", dtick=1)
    return fig


def horizontal_bar(rows: list[dict], label_key: str, value_key: str, title: str = ""):
    if not rows:
        return None
    rows = sorted(rows, key=lambda r: r[value_key])
    fig = go.Figure(go.Bar(
        y=[str(r[label_key]).replace("_", " ") for r in rows],
        x=[r[value_key] for r in rows],
        orientation="h", marker_color=NAVY,
    ))
    fig.update_layout(margin=dict(l=10, r=10, t=30 if title else 10, b=10),
                      height=max(240, 40 * len(rows) + 60), title=title,
                      title_font_size=13, plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", xaxis_title="Count")
    fig.update_xaxes(gridcolor="#EDF2F7")
    return fig
