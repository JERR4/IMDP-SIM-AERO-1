# run_experiments.py
from __future__ import annotations

from data import default_tasks
from model import AssemblyLineSim, ShiftCalendar
from scenarios import make_batch_75, make_batch_100_with_sa103, scenario_set
from analysis import summarize, print_station_stats


def run_one(title: str, batch, scen_name: str, sim):
    res = sim.run(batch, start_t=0.0)
    s = summarize(res)
    print(f"\n== {title} | {scen_name} ==")
    for k, v in s.items():
        print(f"{k:>12}: {v}")
    print_station_stats(res.station_stats)


def main():
    tasks = default_tasks()
    cal = ShiftCalendar()

    batch75 = make_batch_75(seed=2)
    batch100 = make_batch_100_with_sa103(seed=2)

    # Обычная схема (5*8 механиков по участкам)
    for scen in scenario_set(shared_workforce=False):
        sim = AssemblyLineSim(tasks, cal, scen.cfg)
        run_one("BATCH 75", batch75, scen.name, sim)

    # Общая бригада 40 (альтернатива)
    for scen in scenario_set(shared_workforce=True):
        sim = AssemblyLineSim(tasks, cal, scen.cfg)
        run_one("BATCH 75 (shared 40)", batch75, scen.name, sim)

    # С добавлением SA103 (условно = SA101 по трудоёмкости)
    for scen in scenario_set(shared_workforce=False):
        sim = AssemblyLineSim(tasks, cal, scen.cfg)
        run_one("BATCH 100 (+SA103)", batch100, scen.name, sim)


if __name__ == "__main__":
    main()
