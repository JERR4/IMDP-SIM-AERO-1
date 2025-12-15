# analysis.py
from __future__ import annotations
from typing import Dict
import statistics

from model import Results, StationStats


def fmt_days(minutes: float) -> str:
    return f"{minutes/60/24:.2f} дн"


def summarize(results: Results) -> Dict[str, str]:
    ct = results.cycle_times
    ct_mean = statistics.mean(ct) if ct else 0.0
    ct_p90 = statistics.quantiles(ct, n=10)[8] if len(ct) >= 10 else (max(ct) if ct else 0.0)

    out = {
        "makespan": fmt_days(results.makespan_min),
        "avg_cycle": fmt_days(ct_mean),
        "p90_cycle": fmt_days(ct_p90),
        "avg_wip": f"{results.avg_wip:.2f}",
        "labor_util": f"{results.labor_utilization*100:.1f}%",
    }
    return out


def print_station_stats(st: Dict[int, StationStats]):
    for s in sorted(st.keys()):
        x = st[s]
        total = x.busy_working_min + x.blocked_working_min + x.idle_working_min
        if total <= 0:
            print(f"  Station {s}: no working time?")
            continue
        print(
            f"  Station {s}: "
            f"busy={x.busy_working_min/total*100:5.1f}% "
            f"blocked={x.blocked_working_min/total*100:5.1f}% "
            f"idle={x.idle_working_min/total*100:5.1f}%"
        )
