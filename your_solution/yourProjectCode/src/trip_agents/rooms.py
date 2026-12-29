from __future__ import annotations

from itertools import combinations
from typing import Any


def odd_one_out_assignments(traveler_ids: list[str]) -> list[list[dict[str, Any]]]:
    """Enumerate 2-double + 1-single assignments for 5 travelers, plus all-singles fallback."""
    ids = list(traveler_ids)
    n = len(ids)
    results: list[list[dict[str, Any]]] = []
    if n == 0:
        return results
    if n == 1:
        return [[{"room_type": "single", "traveler_ids": ids}]]
    # all singles always legal capacity-wise
    results.append([{"room_type": "single", "traveler_ids": [tid]} for tid in ids])
    if n >= 2:
        for pair in combinations(ids, 2):
            rest = [tid for tid in ids if tid not in pair]
            rooms = [{"room_type": "double", "traveler_ids": list(pair)}]
            rooms.extend({"room_type": "single", "traveler_ids": [tid]} for tid in rest)
            results.append(rooms)
    if n >= 4:
        for first in combinations(ids, 2):
            remain = [tid for tid in ids if tid not in first]
            for second in combinations(remain, 2):
                leftover = [tid for tid in remain if tid not in second]
                # canonical order to drop permutations of the same two pairs
                if list(first) > list(second):
                    continue
                rooms = [
                    {"room_type": "double", "traveler_ids": list(first)},
                    {"room_type": "double", "traveler_ids": list(second)},
                ]
                if len(leftover) == 1:
                    rooms.append({"room_type": "single", "traveler_ids": leftover})
                elif len(leftover) == 0:
                    pass
                else:
                    rooms.extend({"room_type": "single", "traveler_ids": [tid]} for tid in leftover)
                results.append(rooms)
    # unique by frozen representation
    unique = []
    seen = set()
    for rooms in results:
        key = tuple(sorted((r["room_type"], tuple(sorted(r["traveler_ids"]))) for r in rooms))
        if key not in seen:
            seen.add(key)
            unique.append(rooms)
    return unique


def split_hotel_assignments(
    quiet_ids: list[str],
    other_ids: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return _pack_group(quiet_ids), _pack_group(other_ids)


def _pack_group(ids: list[str]) -> list[dict[str, Any]]:
    ids = list(ids)
    rooms: list[dict[str, Any]] = []
    while len(ids) >= 2:
        rooms.append({"room_type": "double", "traveler_ids": [ids.pop(0), ids.pop(0)]})
    if ids:
        rooms.append({"room_type": "single", "traveler_ids": [ids.pop(0)]})
    return rooms
