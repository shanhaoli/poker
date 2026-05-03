from __future__ import annotations

from dataclasses import dataclass
import random

from .cards import Card, RANKS, SUITS
from .evaluator import evaluate


@dataclass(frozen=True)
class EquityEstimate:
    win: float
    tie: float
    lose: float
    equity: float
    samples: int
    hand_probabilities: dict[str, float]

    def to_dict(self) -> dict:
        return {
            "win": round(self.win, 4),
            "tie": round(self.tie, 4),
            "lose": round(self.lose, 4),
            "equity": round(self.equity, 4),
            "samples": self.samples,
            "hand_probabilities": {
                name: round(probability, 4)
                for name, probability in self.hand_probabilities.items()
            },
        }


def estimate_player_equity(
    hero_hand: list[Card],
    community_cards: list[Card],
    opponent_count: int,
    samples: int = 500,
    seed: int | None = None,
) -> EquityEstimate:
    if len(hero_hand) != 2:
        raise ValueError("Exactly two hero cards are required")
    if len(community_cards) > 5:
        raise ValueError("Community cards cannot exceed five")
    if opponent_count <= 0:
        hand_probabilities = {}
        if len(community_cards) == 5:
            hand_probabilities[evaluate([*hero_hand, *community_cards]).name] = 1.0
        return EquityEstimate(
            win=1.0,
            tie=0.0,
            lose=0.0,
            equity=1.0,
            samples=0,
            hand_probabilities=hand_probabilities,
        )

    rng = random.Random(seed if seed is not None else _stable_seed(hero_hand, community_cards, opponent_count))
    known = {*hero_hand, *community_cards}
    deck = [Card(rank, suit) for suit in SUITS for rank in RANKS if Card(rank, suit) not in known]
    cards_needed = opponent_count * 2 + (5 - len(community_cards))
    if cards_needed > len(deck):
        raise ValueError("Not enough unseen cards to estimate equity")

    wins = 0
    ties = 0
    losses = 0
    equity_total = 0.0
    hand_counts: dict[str, int] = {}

    for _ in range(samples):
        draw = rng.sample(deck, cards_needed)
        cursor = 0
        opponents: list[list[Card]] = []
        for _opponent in range(opponent_count):
            opponents.append(draw[cursor : cursor + 2])
            cursor += 2

        final_board = [*community_cards, *draw[cursor:]]
        hero_value = evaluate([*hero_hand, *final_board])
        hand_counts[hero_value.name] = hand_counts.get(hero_value.name, 0) + 1
        opponent_values = [evaluate([*hand, *final_board]) for hand in opponents]
        best_value = max([hero_value, *opponent_values])

        if hero_value < best_value:
            losses += 1
            continue

        tied_winners = 1 + sum(1 for value in opponent_values if value == hero_value)
        if tied_winners == 1:
            wins += 1
            equity_total += 1.0
        else:
            ties += 1
            equity_total += 1 / tied_winners

    return EquityEstimate(
        win=wins / samples,
        tie=ties / samples,
        lose=losses / samples,
        equity=equity_total / samples,
        samples=samples,
        hand_probabilities={
            name: count / samples
            for name, count in sorted(
                hand_counts.items(),
                key=lambda item: item[1],
                reverse=True,
            )
        },
    )


def _stable_seed(hero_hand: list[Card], community_cards: list[Card], opponent_count: int) -> int:
    text = "".join(card.code for card in [*hero_hand, *community_cards]) + str(opponent_count)
    return sum((index + 1) * ord(char) for index, char in enumerate(text))
