# streamlit_app.py
import math
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st

from data import default_tasks, STATIONS
from model import AssemblyLineSim, ShiftCalendar
from scenarios import make_batch_75, make_batch_100_with_sa103, scenario_set


def minutes_to_days(x: float) -> float:
    return x / 60.0 / 24.0


def step_series_from_events(event_times_min, start_value: float, step: float = 0.25):
    """Ступенчатая аппроксимация WIP(t). step — шаг по времени в днях."""
    if not event_times_min:
        return [0.0], [start_value]

    t_end_days = minutes_to_days(event_times_min[-1])
    n = int(max(1, math.ceil(t_end_days / step))) + 1
    t_grid = [i * step for i in range(n)]

    ev_days = [minutes_to_days(x) for x in event_times_min]
    out = []
    j = 0
    for t in t_grid:
        while j < len(ev_days) and ev_days[j] <= t:
            j += 1
        out.append(start_value - j)
    return t_grid, out


@st.cache_data(show_spinner=False)
def run_all(batch_kind: str, shared: bool, seed: int):
    tasks = default_tasks()
    cal = ShiftCalendar()

    batch = make_batch_75(seed=seed) if batch_kind.startswith("75") else make_batch_100_with_sa103(seed=seed)
    N = len(batch)

    scenarios = scenario_set(shared_workforce=shared)

    rows = []
    cycle_times = {}
    completions = {}
    station_util = []

    for scen in scenarios:
        sim = AssemblyLineSim(tasks, cal, scen.cfg)
        res = sim.run(batch)

        # аккуратные квантили без падения на маленьких выборках
        ct_sorted = sorted(res.cycle_times)
        p90 = ct_sorted[max(0, int(math.ceil(0.9 * len(ct_sorted))) - 1)] if ct_sorted else 0.0
        avg_ct = (sum(res.cycle_times) / len(res.cycle_times)) if res.cycle_times else 0.0

        rows.append({
            "Сценарий": scen.name,
            "Время завершения партии, дни": minutes_to_days(res.makespan_min),
            "Среднее время цикла, дни": minutes_to_days(avg_ct),
            "90% квантиль времени цикла, дни": minutes_to_days(p90),
            "Средний WIP": res.avg_wip,
            "Использование рабочей силы, %": res.labor_utilization * 100,
        })

        cycle_times[scen.name] = [minutes_to_days(x) for x in res.cycle_times]
        completions[scen.name] = res.completion_times  # в минутах
        for stn, x in res.station_stats.items():
            total = x.busy_working_min + x.blocked_working_min + x.idle_working_min
            station_util.append({
                "Сценарий": scen.name,
                "Участок": stn,
                "Работа, %": 100 * x.busy_working_min / total if total else 0,
                "Блокировка, %": 100 * x.blocked_working_min / total if total else 0,
                "Простой, %": 100 * x.idle_working_min / total if total else 0,
            })

    metrics = pd.DataFrame(rows).sort_values("Сценарий")
    util_df = pd.DataFrame(station_util).sort_values(["Сценарий", "Участок"])

    return metrics, cycle_times, completions, util_df, N


# ---------------- UI ----------------
st.set_page_config(page_title="SimAero – анализ", layout="wide")
st.title("Имитационная модель линии окончательной сборки самолётов")

# Инициализация session_state
if "results" not in st.session_state:
    st.session_state.results = None
if "run_params" not in st.session_state:
    st.session_state.run_params = None

with st.sidebar:
    st.header("Параметры расчёта")
    batch_kind = st.selectbox("Размер и состав партии", [
        "75 самолётов (SA101 / SA102)",
        "100 самолётов (с добавлением SA103)"
    ])
    shared = st.checkbox("Единая бригада из 40 рабочих (вместо 5×8)", value=False)
    seed = st.number_input("Seed последовательности", 0, 9999, 2)

    col1, col2 = st.columns(2)
    with col1:
        run_clicked = st.button("Запустить", type="primary")
    with col2:
        reset_clicked = st.button("Сбросить")

    if reset_clicked:
        st.session_state.results = None
        st.session_state.run_params = None
        st.rerun()

    if run_clicked:
        with st.spinner("Считаю сценарии…"):
            metrics, cycle_map, completion_map, util_df, N = run_all(batch_kind, shared, int(seed))
        st.session_state.results = {
            "metrics": metrics,
            "cycle_map": cycle_map,
            "completion_map": completion_map,
            "util_df": util_df,
            "N": N,
        }
        st.session_state.run_params = {"batch_kind": batch_kind, "shared": shared, "seed": int(seed)}
        st.success("Расчёт завершён. Можно крутить графики без перезапуска.")

# Если расчёта ещё не было — не убиваем приложение, а показываем подсказку
if st.session_state.results is None:
    st.info("Нажми «Запустить» в сайдбаре. После расчёта можно менять параметры графиков без пересчёта модели.")
    st.stop()

# Достаём сохранённые результаты
metrics = st.session_state.results["metrics"]
cycle_map = st.session_state.results["cycle_map"]
completion_map = st.session_state.results["completion_map"]
util_df = st.session_state.results["util_df"]
N = st.session_state.results["N"]

params = st.session_state.run_params
st.caption(f"Последний расчёт: партия = {params['batch_kind']}, общая бригада = {params['shared']}, seed = {params['seed']}")

# ---------------- Таблица сравнения ----------------
st.subheader("Сравнение сценариев (ключевые показатели)")
st.dataframe(metrics.set_index("Сценарий").style.format("{:.2f}"), use_container_width=True)

# ---------------- Время завершения партии ----------------
st.subheader("Время завершения всей партии самолётов")
fig, ax = plt.subplots()
ax.bar(metrics["Сценарий"], metrics["Время завершения партии, дни"])
ax.set_ylabel("Дни")
ax.set_title("Длительность выполнения производственной партии")
ax.tick_params(axis="x", rotation=25)
st.pyplot(fig)

# ---------------- Средний WIP ----------------
st.subheader("Средний объём незавершённого производства (WIP)")
fig, ax = plt.subplots()
ax.bar(metrics["Сценарий"], metrics["Средний WIP"])
ax.set_ylabel("Самолёты")
ax.set_title("Среднее количество самолётов в системе")
ax.tick_params(axis="x", rotation=25)
st.pyplot(fig)

# ---------------- Распределение времени цикла ----------------
st.subheader("Распределение времени цикла (между выходами самолётов)")
labels = list(cycle_map.keys())
data = [cycle_map[k] for k in labels]

fig, ax = plt.subplots()
ax.boxplot(data, labels=labels, showfliers=False)
ax.set_ylabel("Дни")
ax.set_title("Распределение времени цикла по сценариям")
ax.tick_params(axis="x", rotation=25)
st.pyplot(fig)

# ---------------- Загрузка участков ----------------
st.subheader("Загрузка рабочих участков")
sc = st.selectbox("Сценарий для детализации участков", metrics["Сценарий"].tolist(), key="station_scenario_pick")
u = util_df[util_df["Сценарий"] == sc].copy().sort_values("Участок")

fig, ax = plt.subplots()
ax.bar(u["Участок"], u["Работа, %"], label="Работа")
ax.bar(u["Участок"], u["Блокировка, %"], bottom=u["Работа, %"], label="Блокировка")
ax.bar(
    u["Участок"],
    u["Простой, %"],
    bottom=u["Работа, %"] + u["Блокировка, %"],
    label="Простой",
)
ax.set_xticks(list(STATIONS))
ax.set_xlabel("Рабочий участок")
ax.set_ylabel("Доля рабочего времени, %")
ax.set_title(f"Структура времени работы участков — {sc}")
ax.legend()
st.pyplot(fig)

# ---------------- Временные зависимости ----------------
st.subheader("Динамика выпуска самолётов во времени (накопленный выпуск)")
fig, ax = plt.subplots()
for scen, comp in completion_map.items():
    t = [minutes_to_days(x) for x in comp]
    ax.step(t, range(1, len(t) + 1), where="post", label=scen)
ax.set_xlabel("Время, дни")
ax.set_ylabel("Выпущено самолётов, шт.")
ax.set_title("Накопленный выпуск продукции")
ax.legend()
st.pyplot(fig)

st.subheader("Динамика незавершённого производства (WIP) во времени")
step = st.slider("Шаг дискретизации по времени, дни", 0.05, 1.0, 0.25, 0.05, key="wip_step")
fig, ax = plt.subplots()
for scen, comp in completion_map.items():
    t, wip = step_series_from_events(comp, N, step)
    ax.step(t, wip, where="post", label=scen)
ax.set_xlabel("Время, дни")
ax.set_ylabel("Самолёты в системе, шт.")
ax.set_title("WIP(t): сколько самолётов одновременно находится в производстве")
ax.legend()
st.pyplot(fig)

st.subheader("Изменение времени цикла по мере выпуска (нестабильность потока)")
fig, ax = plt.subplots()
for scen, ct in cycle_map.items():
    if not ct:
        continue
    ax.plot(range(2, len(ct) + 2), ct, label=scen)
ax.set_xlabel("Номер самолёта (по порядку выхода)")
ax.set_ylabel("Время цикла, дни")
ax.set_title("Время между выходами самолётов по мере выпуска партии")
ax.legend()
st.pyplot(fig)
