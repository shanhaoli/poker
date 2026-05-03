from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations

from .cards import Card, VALUE_RANK


HAND_CATEGORY_NAMES = {
    8: "straight_flush",
    7: "four_of_a_kind",
    6: "full_house",
    5: "flush",
    4: "straight",
    3: "three_of_a_kind",
    2: "two_pair",
    1: "pair",
    0: "high_card",
}


@dataclass(frozen=True, order=True)
class HandValue:
    category: int
    kickers: tuple[int, ...]

    @property
    def name(self) -> str:
        return HAND_CATEGORY_NAMES[self.category]

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "name": self.name,
            "kickers": [VALUE_RANK[value] for value in self.kickers],
        }


def evaluate(cards: list[Card]) -> HandValue:
    if len(cards) < 5:
        raise ValueError("At least five cards are required")
    return max(_evaluate_five(list(combo)) for combo in combinations(cards, 5))


def _straight_high(values: list[int]) -> int | None:
    unique = sorted(set(values), reverse=True)
    if 14 in unique:
        unique.append(1)
    for index in range(len(unique) - 4):
        window = unique[index : index + 5]
        if window[0] - window[4] == 4:
            return 5 if window[0] == 5 else window[0]
    return None


def _evaluate_five(cards: list[Card]) -> HandValue:
    values = sorted((card.value for card in cards), reverse=True)
    counts = Counter(values)
    grouped = sorted(counts.items(), key=lambda item: (item[1], item[0]), reverse=True)
    is_flush = len({card.suit for card in cards}) == 1
    straight_high = _straight_high(values)

    if is_flush and straight_high:
        return HandValue(8, (straight_high,))

    if grouped[0][1] == 4:
        quad = grouped[0][0]
        kicker = max(value for value in values if value != quad)
        return HandValue(7, (quad, kicker))

    if grouped[0][1] == 3 and grouped[1][1] == 2:
        return HandValue(6, (grouped[0][0], grouped[1][0]))

    if is_flush:
        return HandValue(5, tuple(values))

    if straight_high:
        return HandValue(4, (straight_high,))

    if grouped[0][1] == 3:
        trips = grouped[0][0]
        kickers = sorted((value for value in values if value != trips), reverse=True)
        return HandValue(3, (trips, *kickers))

    pairs = [value for value, count in grouped if count == 2]
    if len(pairs) == 2:
        high_pair, low_pair = sorted(pairs, reverse=True)
        kicker = max(value for value in values if value not in pairs)
        return HandValue(2, (high_pair, low_pair, kicker))

    if len(pairs) == 1:
        pair = pairs[0]
        kickers = sorted((value for value in values if value != pair), reverse=True)
        return HandValue(1, (pair, *kickers))

    return HandValue(0, tuple(values))
