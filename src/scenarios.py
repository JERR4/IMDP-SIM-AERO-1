# scenarios.py
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
import random

from model import Config


def make_batch_75(seed: int = 1) -> List[str]:
    """
    75 самолётов: 60% SA101, 40% SA102, порядок произвольный.
    """
    rnd = random.Random(seed)
    n = 75
    n101 = int(round(n * 0.60))
    n102 = n - n101
    batch = ["SA101"] * n101 + ["SA102"] * n102
    rnd.shuffle(batch)
    return batch


def make_batch_100_with_sa103(seed: int = 1) -> List[str]:
    """
    100 самолётов: первые 75 как раньше + 25 SA103.
    Порядок произвольный.
    """
    rnd = random.Random(seed)
    batch = make_batch_75(seed)
    batch += ["SA103"] * 25
    rnd.shuffle(batch)
    return batch


@dataclass(frozen=True)
class Scenario:
    name: str
    cfg: Config


def scenario_set(shared_workforce: bool = False) -> List[Scenario]:
    """
    4 конфигурации:
    1) буферы 0
    2) буферы 1
    3) буферы бесконечные
    4) слоты 2 и буферы 0
    """
    base = dict(
        mechanics_per_station=8,
        shared_workforce=shared_workforce,
        shared_workforce_size=40,
        start_empty=True,
    )

    return [
        Scenario("buffers_0_slots_1", Config(buffer_capacity=0, station_slots=1, **base)),
        Scenario("buffers_1_slots_1", Config(buffer_capacity=1, station_slots=1, **base)),
        Scenario("buffers_inf_slots_1", Config(buffer_capacity=None, station_slots=1, **base)),
        Scenario("buffers_0_slots_2", Config(buffer_capacity=0, station_slots=2, **base)),
    ]
