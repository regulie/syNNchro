from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Iterable, Optional

import pandas as pd
import numpy as np
import plotly.graph_objects as go


from data.features import set_at_fountain
from graphics.utils import _hsl_palette, _format_mmss_array

try:
    import pyarrow.parquet as pq  # optional, only needed for parquet
    _HAVE_PARQUET = True
except Exception:
    _HAVE_PARQUET = False

A = 3
B = 6

af_col = "at_fountain"
time_col = "gameTime"
name_col = "summonerName"
side_col = "side"

class Side(Enum):
    BLUE = "blue"
    RED = "red"
    BOTH = "both"

    @property
    def teams(self) -> Iterable[str]:
        if self is Side.BLUE:
            return ("ORDER",)
        if self is Side.RED:
            return ("CHAOS",)
        return ("ORDER", "CHAOS")
    @property
    def side_list_str(self) -> list[str]:
        if self is Side.BLUE:
            return ["blue"]
        if self is Side.RED:
            return ["red"]
        return ["blue","red"]


@dataclass(frozen=True)
class GraphicConfig:
    side: Side = Side.BOTH
    # add other knobs (e.g., columns, filters) here


class Graphic:
    """
    Build charts from a players dataset (CSV or Parquet).
    - Call .load() to read data.
    - Call .filtered_frame() to apply side filter.
    - Call .build_chart() to return a chart object.
    """

    def __init__(self, config: GraphicConfig, df: Optional[pd.DataFrame] = None):
        self.config = config
        self._df: Optional[pd.DataFrame] = df
        self._path: Optional[Path] = None

    # ---------- Factories ----------
    @classmethod
    def from_file(cls, path: str | Path, config: Optional[GraphicConfig] = None, **read_csv_kwargs) -> "Graphic":
        g = cls(config or GraphicConfig())
        g._path = Path(path)
        g._read_csv_kwargs = read_csv_kwargs  # only used if .csv
        return g

    # ---------- IO ----------
    def load(self) -> "Graphic":
        if self._df is not None:
            return self
        if self._path is None:
            raise RuntimeError("No data source set. Use from_file() or pass a DataFrame in __init__.")

        path = self._path
        suffix = path.suffix.lower()

        if suffix == ".csv":
            # sensible defaults; user can override via read_csv_kwargs
            kwargs = {
                "low_memory": False,
                "encoding": self._read_csv_kwargs.pop("encoding", None) or "utf-8",
                "engine": self._read_csv_kwargs.pop("engine", None) or None,  # try 'pyarrow' if you want speed
            }
            kwargs.update(self._read_csv_kwargs)
            df = pd.read_csv(path, **{k: v for k, v in kwargs.items() if v is not None})

        # elif suffix == ".parquet":
        #     if not _HAVE_PARQUET:
        #         raise RuntimeError("pyarrow is not installed; cannot read parquet.")
        #     df = pq.read_table(path).to_pandas()
        # else:
        #     raise RuntimeError(f"Unsupported file type: {suffix}. Use .csv or .parquet")

        # Normalize once: team -> side
        mapping = {"ORDER": "blue", "CHAOS": "red"}
        if "team" in df.columns and "side" not in df.columns:
            df["side"] = df["team"].map(mapping)

        df = set_at_fountain(df,A,B)

        df = df.drop_duplicates(subset=[time_col, name_col, side_col])

        self._df = df
        return self

    def filter_teams(self) -> pd.DataFrame:
        df = self._df
        if "side" not in df.columns:
            return df  # nothing to filter; better than crashing
        sides = {self.config.side.value} if self.config.side != Side.BOTH else {"blue", "red"}
        return df[df["side"].isin(sides)]
    

    
    # ---------- Visualization ----------
    def build_chart_player_at_fountain(self):
        self.load()
        d = self.filter_teams().copy()
        d[time_col] = pd.to_numeric(d[time_col], errors="coerce")
        d = d.dropna(subset=[time_col])
        d[af_col] = d[af_col].astype(bool)
        d["_y"] = d[af_col].astype(int)
        d = d.sort_values([side_col, name_col, time_col])

        fig = go.Figure()

        # One palette per side (blue hue ≈ 210°, red hue ≈ 0°)
        HUES = {"blue": 210, "red": 0}

        for side, side_group in d.groupby(side_col, dropna=False):
            players = list(side_group[name_col].unique())
            hue = HUES.get(str(side).lower(), 210)  # default to blue-ish if unknown
            palette = _hsl_palette(len(players), hue_deg=hue)
            color_map = {p: palette[i % len(palette)] for i, p in enumerate(players)}

            for player, g in side_group.groupby(name_col):
                g = g[[time_col, "_y"]].sort_values(time_col)

                if g.shape[0] == 1:  # ensure at least 2 points so a line appears
                    g = pd.concat([g, g], ignore_index=True)
                    g.iloc[-1, g.columns.get_loc(time_col)] += 1e-6

                mmss = _format_mmss_array(g[time_col].values)

                fig.add_trace(
                    go.Scatter(
                        x=g[time_col].values,
                        y=g["_y"].values,
                        mode="lines",
                        line=dict(
                            color=color_map[player],
                            width=2.6,
                            shape="hv"   # crisp steps
                        ),
                        name=str(player),
                        legendgroup=str(side),
                        hovertemplate=(
                            "<b>%{customdata[0]}</b><br>"
                            "Side: %{customdata[1]}<br>"
                            "Time: %{customdata[2]}<br>"
                            "State: %{customdata[3]}<extra></extra>"
                        ),
                        customdata=np.stack([
                            np.array([player] * len(g)),
                            np.array([side] * len(g)),
                            np.array(mmss),
                            np.where(g["_y"].values == 1, "At Fountain", "Away from Fountain")
                        ], axis=1),
                    )
                )

        # Layout & axes
        fig.update_layout(
            template="plotly_white",
            width=1100, height=520,
            title=dict(text="Players at Fountain Over Time", x=0.0, xanchor="left"),
            margin=dict(l=60, r=220, t=60, b=60),
            legend=dict(
                title="Players",
                yanchor="middle", y=0.5,
                xanchor="left", x=1.01,
                bgcolor="rgba(0,0,0,0)"
            ),
            hoverlabel=dict(align="left")
        )

        def _format_mmss(x):
            x = 0 if (x is None or not np.isfinite(x)) else int(max(0, x))
            return f"{x//60:02d}:{x%60:02d}"

        if len(d):
            xmax = float(np.nanmax(d[time_col]))
            dtick = max(30, round(xmax / 8 / 5) * 5)  # ~8 ticks, rounded to 5s
            xticks = np.arange(0, xmax + 1e-9, dtick)
            fig.update_xaxes(
                title_text="Game Time (MM:SS)",
                tickmode="array",
                tickvals=xticks,
                ticktext=[_format_mmss(v) for v in xticks],
                showgrid=True, gridcolor="rgba(0,0,0,0.1)"
            )

        fig.update_yaxes(
            title_text="Fountain State",
            tickmode="array",
            tickvals=[0, 1],
            ticktext=["Away from Fountain", "At Fountain"],
            range=[-0.15, 1.15],
            showgrid=False
        )

        # gentle banding for readability
        fig.add_hrect(y0=0.5, y1=1.15, fillcolor="rgba(0,0,0,0.03)", line_width=0)
        fig.add_hrect(y0=-0.15, y1=0.5, fillcolor="rgba(0,0,0,0.02)", line_width=0)

        return fig




    def build_chart_fountain_counts_interactive(self):
        wanted = self.config.side.side_list_str

        self.load()
        d = self.filter_teams().copy()
        d[time_col] = pd.to_numeric(d[time_col], errors="coerce")
        d = d.dropna(subset=[time_col])
        d[af_col] = d[af_col].astype(bool)

        # time grid
        T = np.sort(d[time_col].unique())
        if len(T) == 0:
            return go.Figure()

        def mmss_arr(x):
            x = np.asarray(x, dtype=float)
            x = np.clip(np.nan_to_num(x, nan=0.0), 0, None)
            mm = (x // 60).astype(int)
            ss = (x % 60).astype(int)
            return [f"{m:02d}:{s:02d}" for m, s in zip(mm, ss)]

        # rosters (first-seen order)
        all_sides = ["blue", "red"]
        side_players = {}
        for s in all_sides:
            seen = []
            for p in d.loc[d[side_col].str.lower()==s, name_col]:
                if p not in seen:
                    seen.append(p)
            side_players[s] = seen

        # forward-fill per player, sum per side
        counts, who_is_in = {}, {}
        for s in wanted:
            players = side_players[s]
            if not players:
                counts[s] = np.zeros(len(T), dtype=int)
                who_is_in[s] = ["—"] * len(T)
                continue

            M = np.zeros((len(T), len(players)), dtype=int)
            for j, p in enumerate(players):
                g = d[(d[side_col].str.lower()==s) & (d[name_col]==p)][[time_col, af_col]].sort_values(time_col)
                if g.empty: 
                    continue
                s_series = (
                    g.set_index(time_col)[af_col].astype(int)
                    .reindex(T, method="ffill").fillna(0).astype(int)
                )
                M[:, j] = s_series.to_numpy()

            counts[s] = M.sum(axis=1)
            who_is_in[s] = [
                ", ".join(players[j] for j in range(len(players)) if M[i, j] == 1) or "—"
                for i in range(len(T))
            ]

        fig = go.Figure()

        # traces (clean step lines, no markers)
        for s in wanted:
            x = T
            y = counts.get(s, np.zeros(len(T)))
            fig.add_trace(
                go.Scatter(
                    x=x, y=y,
                    mode="lines",
                    line=dict(color=s, width=3, shape="hv"),
                    name=f"{s} side",
                    hovertemplate=(
                        "Side: <b>%{customdata[0]}</b><br>"
                        "Time: %{customdata[1]}<br>"
                        "# At Fountain: <b>%{y}</b><br>"
                        "Players: %{customdata[2]}<extra></extra>"
                    ),
                    customdata=np.stack(
                        [np.array([s]*len(x)), np.array(mmss_arr(x)), np.array(who_is_in[s])],
                        axis=1
                    ),
                )
            )

        # roster boxes (only for selected sides), outside the axes
        annotations = []
        y_slots = {("blue","red"): (0.80, 0.42), ("blue",): (0.80,), ("red",): (0.80,)}
        slot_key = tuple(wanted) if tuple(wanted) in y_slots else ("blue","red")
        slots = y_slots[slot_key]

        def roster_box(side, y):
            players_text = "<br>".join(side_players[side]) if side_players[side] else "—"
            tint = "rgba(0, 102, 204, 0.08)" if side=="blue" else "rgba(204, 0, 0, 0.08)"
            border = "rgba(0, 102, 204, 0.35)" if side=="blue" else "rgba(204, 0, 0, 0.35)"
            return dict(
                x=1.02, y=y, xref="paper", yref="paper",
                xanchor="left", yanchor="top", showarrow=False, align="left",
                text=f"<b><span style='color:{side}'>{side.capitalize()} roster</span></b><br>{players_text}",
                bgcolor=tint, bordercolor=border, borderwidth=1, borderpad=6,
                font=dict(size=12)
            )

        for side, y in zip(wanted, slots):
            annotations.append(roster_box(side, y))

        # layout (kept identical to the “both sides” look)
        fig.update_layout(
            template="plotly_white",  # keep your template; switch to "plotly_dark" if your app theme sets it
            width=1100, height=420,
            title=dict(text="Number of Players at Fountain Over Time", x=0.0, xanchor="left"),
            margin=dict(l=60, r=260, t=60, b=60),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
            hoverlabel=dict(align="left"),
            hovermode="x unified",
            annotations=annotations
        )

        # axes
        xmax = float(np.nanmax(T))
        dtick = max(30, round(xmax / 8 / 5) * 5)
        xticks = np.arange(0, xmax + 1e-9, dtick)
        fig.update_xaxes(
            title_text="Game Time (MM:SS)",
            tickmode="array", tickvals=xticks,
            ticktext=[f"{int(v//60):02d}:{int(v%60):02d}" for v in xticks],
            showgrid=True, gridcolor="rgba(0,0,0,0.1)"
        )

        ymax = int(max(5, *(counts[s].max() for s in wanted))) if counts else 5
        fig.update_yaxes(
            title_text="# Players at Fountain",
            range=[-0.25, ymax + 0.75],
            tick0=0, dtick=1,
            showgrid=True, gridcolor="rgba(0,0,0,0.1)"
        )

        return fig
