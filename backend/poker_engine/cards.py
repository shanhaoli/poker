from __future__ import annotations

from dataclasses import dataclass
import random


RANKS = "23456789TJQKA"
SUITS = "cdhs"
RANK_VALUE = {rank: index + 2 for index, rank in enumerate(RANKS)}
VALUE_RANK = {value: rank for rank, value in RANK_VALUE.items()}
SUIT_SYMBOL = {"c": "clubs", "d": "diamonds", "h": "hearts", "s": "spades"}


@dataclass(frozen=True, order=True)
class Card:
    rank: str
    suit: str

    def __post_init__(self) -> None:
        if self.rank not in RANK_VALUE:
            raise ValueError(f"Invalid card rank: {self.rank}")
        if self.suit not in SUITS:
            raise ValueError(f"Invalid card suit: {self.suit}")

    @property
    def value(self) -> int:
        return RANK_VALUE[self.rank]

    @property
    def code(self) -> str:
        return f"{self.rank}{self.suit}"

    @classmethod
    def from_code(cls, code: str) -> "Card":
        if len(code) != 2:
            raise ValueError(f"Invalid card code: {code}")
        return cls(code[0].upper(), code[1].lower())


class Deck:
    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)
        self.cards = [Card(rank, suit) for suit in SUITS for rank in RANKS]
        self._rng.shuffle(self.cards)

    def draw(self, count: int = 1) -> list[Card]:
        if count > len(self.cards):
            raise ValueError("Not enough cards left in deck")
        drawn = self.cards[:count]
        self.cards = self.cards[count:]
        return drawn
