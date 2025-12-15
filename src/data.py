# data.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class Task:
    """Одна комплексная задача.
    labor_hours: трудоёмкость в человеко-часах.
    seq: номер последовательности (внутри seq задачи параллельны; seq+1 после завершения всех seq).
    """
    name: str
    labor_hours: float
    seq: int


# Типы самолётов
AIRCRAFT_TYPES = ("SA101", "SA102", "SA103")

# 5 участков: 1..5
STATIONS = (1, 2, 3, 4, 5)


def default_tasks() -> Dict[str, Dict[int, List[Task]]]:
    """
    Синтетические данные (похоже на реальность: 5..20 задач на участок, seq-группы).
    Замените на свои реальные трудоёмкости, когда появятся.
    """
    # Базовый профиль SA101 (и SA103 по условию можно приравнять к SA101)
    sa101: Dict[int, List[Task]] = {
        1: [
            Task("W1-A", 6.0, 1), Task("W1-B", 5.0, 1), Task("W1-C", 4.0, 1),
            Task("W1-D", 7.0, 2), Task("W1-E", 6.0, 2),
            Task("W1-F", 10.0, 3), Task("W1-G", 8.0, 3),
        ],
        2: [
            Task("W2-A", 8.0, 1), Task("W2-B", 6.0, 1), Task("W2-C", 6.0, 1),
            Task("W2-D", 9.0, 2), Task("W2-E", 7.0, 2),
            Task("W2-F", 12.0, 3),
        ],
        3: [
            Task("W3-A", 7.0, 1), Task("W3-B", 7.0, 1),
            Task("W3-C", 10.0, 2), Task("W3-D", 9.0, 2),
            Task("W3-E", 14.0, 3),
        ],
        4: [
            Task("W4-A", 9.0, 1), Task("W4-B", 8.0, 1), Task("W4-C", 6.0, 1),
            Task("W4-D", 11.0, 2),
            Task("W4-E", 10.0, 3), Task("W4-F", 9.0, 3),
        ],
        5: [
            Task("W5-A", 10.0, 1), Task("W5-B", 9.0, 1),
            Task("W5-C", 12.0, 2),
            Task("W5-D", 16.0, 3),
        ],
    }

    # SA102 — немного «тяжелее» на некоторых участках (пример)
    sa102: Dict[int, List[Task]] = {}
    for s, tasks in sa101.items():
        bump = 1.08 if s in (2, 4) else 1.03
        sa102[s] = [Task(t.name, round(t.labor_hours * bump, 2), t.seq) for t in tasks]

    sa103 = sa101  # по условию анализа

    return {"SA101": sa101, "SA102": sa102, "SA103": sa103}


def labor_hours_by_sequence(tasks: List[Task]) -> List[Tuple[int, float]]:
    """Возвращает [(seq, суммарные_чел_часы_в_seq), ...] по возрастанию seq."""
    seq_sum: Dict[int, float] = {}
    for t in tasks:
        seq_sum[t.seq] = seq_sum.get(t.seq, 0.0) + t.labor_hours
    return sorted(seq_sum.items(), key=lambda x: x[0])
