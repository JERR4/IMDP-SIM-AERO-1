# model.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional, Deque
from collections import deque
import math

from data import STATIONS, labor_hours_by_sequence, Task

MIN_PER_HOUR = 60.0
INF = 10**18


@dataclass(frozen=True)
class ShiftCalendar:
    """
    Календарь работы:
    Пн-Пт.
    1 смена: 06:00-10:00 и 10:30-14:30
    2 смена: 14:30-18:30 и 19:00-22:00
    Время в минутах от t=0, где t=0 = Пн 00:00.
    """

    def _day_of_week(self, t_min: float) -> int:
        return int(math.floor(t_min / (24 * 60))) % 7  # 0..6 (0=Пн)

    def _time_in_day(self, t_min: float) -> float:
        return t_min % (24 * 60)

    def is_working(self, t_min: float) -> bool:
        dow = self._day_of_week(t_min)
        if dow >= 5:
            return False
        tod = self._time_in_day(t_min)
        intervals = [
            (6 * 60, 10 * 60),
            (10 * 60 + 30, 14 * 60 + 30),
            (14 * 60 + 30, 18 * 60 + 30),
            (19 * 60, 22 * 60),
        ]
        return any(a <= tod < b for a, b in intervals)

    def next_boundary(self, t_min: float) -> float:
        """Ближайшая граница (начало/конец интервала) строго после t_min."""
        base_day = math.floor(t_min / (24 * 60))
        for k in range(0, 14):  # хватает, чтобы перепрыгнуть выходные
            day = base_day + k
            dow = day % 7
            day_start = day * 24 * 60
            if dow >= 5:
                continue
            bounds = [
                6 * 60, 10 * 60,
                10 * 60 + 30, 14 * 60 + 30,
                14 * 60 + 30, 18 * 60 + 30,
                19 * 60, 22 * 60,
            ]
            for b in bounds:
                tb = day_start + b
                if tb > t_min + 1e-9:
                    return tb
        return t_min + 24 * 60  # fallback

    def add_working_minutes(self, start_t: float, work_min: float) -> float:
        """Время окончания, если нужно отработать work_min минут *в рабочие интервалы*."""
        t = start_t
        remaining = work_min
        while remaining > 1e-9:
            if not self.is_working(t):
                t = self.next_boundary(t)
                continue
            b = self.next_boundary(t)  # конец текущего интервала
            chunk = min(remaining, b - t)
            t += chunk
            remaining -= chunk
        return t

    def working_minutes_between(self, t0: float, t1: float) -> float:
        """Сколько рабочих минут попадает в (t0, t1]."""
        if t1 <= t0:
            return 0.0
        t = t0
        acc = 0.0
        while t < t1 - 1e-9:
            nb = min(self.next_boundary(t), t1)
            if self.is_working(t):
                acc += nb - t
            t = nb
        return acc


@dataclass
class Aircraft:
    idx: int
    a_type: str
    enter_time: float = 0.0
    exit_time: float = 0.0


@dataclass
class Config:
    buffer_capacity: Optional[int]  # None => бесконечно, 0 => нулевой буфер (rendezvous)
    station_slots: int              # 1 или 2 (физическая ёмкость участка)
    mechanics_per_station: int      # обычно 8
    shared_workforce: bool          # True => единая бригада
    shared_workforce_size: int = 40
    start_empty: bool = True


@dataclass
class StationStats:
    busy_working_min: float = 0.0
    blocked_working_min: float = 0.0
    idle_working_min: float = 0.0


@dataclass
class Results:
    completion_times: List[float]
    cycle_times: List[float]
    makespan_min: float
    avg_wip: float
    labor_utilization: float
    station_stats: Dict[int, StationStats]


class AssemblyLineSim:
    def __init__(
        self,
        tasks_by_type_station: Dict[str, Dict[int, List[Task]]],
        calendar: ShiftCalendar,
        cfg: Config,
    ):
        self.tasks = tasks_by_type_station
        self.cal = calendar
        self.cfg = cfg

        # Буферы: 0 = вход, 1..4 межоперационные, 5 = готовые
        self.buffers: List[Deque[Aircraft]] = [deque() for _ in range(6)]
        self.mid_cap = cfg.buffer_capacity
        self.station_slots = cfg.station_slots

        # Слоты на участках
        self.slot_aircraft: Dict[int, List[Optional[Aircraft]]] = {s: [None] * self.station_slots for s in STATIONS}
        self.slot_done_time: Dict[int, List[float]] = {s: [INF] * self.station_slots for s in STATIONS}

        self.stats: Dict[int, StationStats] = {s: StationStats() for s in STATIONS}

        # WIP (среднее по времени)
        self._wip_area = 0.0
        self._last_t = 0.0
        self._wip = 0

        self.completions: List[float] = []

    def _buffer_cap(self, buf_idx: int) -> Optional[int]:
        # вход и выход считаем бесконечными
        if buf_idx in (0, 5):
            return None
        return self.mid_cap

    def _buffer_full(self, buf_idx: int) -> bool:
        cap = self._buffer_cap(buf_idx)
        return cap is not None and len(self.buffers[buf_idx]) >= cap

    def _update_wip_area(self, t: float):
        dt = t - self._last_t
        if dt > 0:
            self._wip_area += self._wip * dt
            self._last_t = t

    def _set_wip(self, t: float, new_wip: int):
        self._update_wip_area(t)
        self._wip = new_wip

    def _proc_work_minutes(self, a_type: str, station: int, eff_mechanics: float) -> float:
        seq_sums = labor_hours_by_sequence(self.tasks[a_type][station])
        total = 0.0
        for _, labor_h in seq_sums:
            labor_min = labor_h * MIN_PER_HOUR
            total += labor_min / eff_mechanics
        return total

    def _effective_mechanics_for_station(self, station: int) -> float:
        if self.cfg.shared_workforce:
            active = 0
            for s in STATIONS:
                if any(self.slot_aircraft[s][k] is not None for k in range(self.station_slots)) or len(self.buffers[s - 1]) > 0:
                    active += 1
            active = max(active, 1)
            return self.cfg.shared_workforce_size / active

        # Важно: если station_slots=2, мы НЕ создаём “магически” 16 механиков.
        # Делим 8 на 2 слота (можно поменять политику позже).
        return self.cfg.mechanics_per_station / self.station_slots

    def _advance_station_timers(self, t0: float, t1: float):
        work_dt = self.cal.working_minutes_between(t0, t1)
        if work_dt <= 0:
            return

        for s in STATIONS:
            st = self.stats[s]
            for k in range(self.station_slots):
                a = self.slot_aircraft[s][k]
                if a is None:
                    st.idle_working_min += work_dt
                    continue

                done_t = self.slot_done_time[s][k]
                if done_t <= t0 + 1e-9:
                    st.blocked_working_min += work_dt
                else:
                    if done_t >= t1 - 1e-9:
                        st.busy_working_min += work_dt
                    else:
                        busy_part = self.cal.working_minutes_between(t0, done_t)
                        block_part = self.cal.working_minutes_between(done_t, t1)
                        st.busy_working_min += busy_part
                        st.blocked_working_min += block_part

    def _start_aircraft_in_slot(self, t: float, station: int, slot_k: int, a: Aircraft):
        """Положить самолёт прямо в слот участка и запланировать завершение."""
        eff_m = self._effective_mechanics_for_station(station)
        work_min = self._proc_work_minutes(a.a_type, station, eff_m)
        done_t = self.cal.add_working_minutes(t, work_min)
        self.slot_aircraft[station][slot_k] = a
        self.slot_done_time[station][slot_k] = done_t

    def _try_start_work(self, t: float, station: int):
        """Запустить работу в свободных слотах, если есть самолёты во входной очереди."""
        in_buf = station - 1
        for k in range(self.station_slots):
            if self.slot_aircraft[station][k] is not None:
                continue
            if not self.buffers[in_buf]:
                continue
            a = self.buffers[in_buf].popleft()
            self._start_aircraft_in_slot(t, station, k, a)

    def _try_unload_finished(self, t: float, station: int):
        """
        Если слот закончил работу — пытаемся выгрузить.
        Для buffer_capacity=0 это НЕ очередь, а hand-off: можно передать только если на следующем участке есть слот.
        """
        out_buf = station  # 1 между 1 и 2; ...; 5 = готовые

        for k in range(self.station_slots):
            a = self.slot_aircraft[station][k]
            if a is None:
                continue
            if self.slot_done_time[station][k] > t + 1e-9:
                continue

            # последний участок -> готовые
            if station == 5:
                self.buffers[5].append(a)
                self.slot_aircraft[station][k] = None
                self.slot_done_time[station][k] = INF
                continue

            cap = self._buffer_cap(out_buf)

            # НУЛЕВОЙ БУФЕР: прямой hand-off в следующий участок
            if cap == 0:
                next_station = station + 1
                free_slot = None
                for kk in range(self.station_slots):
                    if self.slot_aircraft[next_station][kk] is None:
                        free_slot = kk
                        break
                if free_slot is None:
                    # блокировка: некуда передать
                    continue

                # освободили текущий слот
                self.slot_aircraft[station][k] = None
                self.slot_done_time[station][k] = INF

                # сразу запустили обработку на следующем участке
                self._start_aircraft_in_slot(t, next_station, free_slot, a)
                continue

            # cap>0 или cap=None: обычный буфер
            if self._buffer_full(out_buf):
                continue

            self.buffers[out_buf].append(a)
            self.slot_aircraft[station][k] = None
            self.slot_done_time[station][k] = INF

    def run(self, batch: List[str], start_t: float = 0.0) -> Results:
        # входная очередь
        for i, a_type in enumerate(batch, start=1):
            self.buffers[0].append(Aircraft(idx=i, a_type=a_type, enter_time=start_t))

        # WIP: вся партия в системе с начала (включая входную очередь)
        self._set_wip(start_t, len(batch))

        t = start_t
        self._try_start_work(t, 1)

        total_done = 0
        target = len(batch)

        guard = 0
        while total_done < target:
            guard += 1
            if guard > 5_000_000:
                raise RuntimeError("Guard triggered: слишком много итераций, вероятно логическая ошибка/дедлок.")

            next_done = INF
            for s in STATIONS:
                for k in range(self.station_slots):
                    next_done = min(next_done, self.slot_done_time[s][k])

            next_boundary = self.cal.next_boundary(t)
            candidates = []

            if next_done > t + 1e-9:
                candidates.append(next_done)

            if next_boundary > t + 1e-9:
                candidates.append(next_boundary)

            if not candidates:
                raise RuntimeError(
                    f"Deadlock at t={t:.2f} min: "
                    f"no future events (all done times <= current time and no calendar boundary)"
                )

            t_next = min(candidates)

            if t_next >= INF / 2:
                raise RuntimeError("Симуляция застопорилась: нет будущих событий (deadlock).")

            self._advance_station_timers(t, t_next)
            self._update_wip_area(t_next)
            t = t_next

            # 1) выгрузка готовых (с конца)
            for s in reversed(STATIONS):
                self._try_unload_finished(t, s)

            # 2) фиксация выходов
            while self.buffers[5]:
                a = self.buffers[5].popleft()
                a.exit_time = t
                self.completions.append(t)
                total_done += 1
                self._set_wip(t, self._wip - 1)

            # 3) запуск новых работ из очередей
            for s in STATIONS:
                self._try_start_work(t, s)

        completion_times = sorted(self.completions)
        cycle_times = [completion_times[i] - completion_times[i - 1] for i in range(1, len(completion_times))]
        makespan = completion_times[-1] - start_t

        avg_wip = self._wip_area / (completion_times[-1] - start_t)

        # Трудовая утилизация: требуемые чел-мин / доступные чел-мин в рабочее время
        total_labor_min = 0.0
        for a_type in batch:
            for s in STATIONS:
                for _, labor_h in labor_hours_by_sequence(self.tasks[a_type][s]):
                    total_labor_min += labor_h * MIN_PER_HOUR

        total_working_min = self.cal.working_minutes_between(start_t, completion_times[-1])
        if self.cfg.shared_workforce:
            avail_labor_min = self.cfg.shared_workforce_size * total_working_min
        else:
            avail_labor_min = len(STATIONS) * self.cfg.mechanics_per_station * total_working_min

        labor_util = total_labor_min / avail_labor_min if avail_labor_min > 0 else 0.0

        return Results(
            completion_times=completion_times,
            cycle_times=cycle_times,
            makespan_min=makespan,
            avg_wip=avg_wip,
            labor_utilization=labor_util,
            station_stats=self.stats,
        )
