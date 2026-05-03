from __future__ import annotations

from dataclasses import dataclass

from .models import Player, PlayerStatus


@dataclass(frozen=True)
class Pot:
    amount: int
    eligible: list[int]
    winners: list[int] | None = None

    def to_dict(self) -> dict:
        return {
            "amount": self.amount,
            "eligible": self.eligible,
            "winners": self.winners or [],
        }


def build_side_pots(players: list[Player]) -> list[Pot]:
    contributions = [player.total_bet for player in players]
    levels = sorted({amount for amount in contributions if amount > 0})
    pots: list[Pot] = []
    previous = 0

    for level in levels:
        participants = [index for index, amount in enumerate(contributions) if amount >= level]
        amount = (level - previous) * len(participants)
        eligible = [
            index
            for index in participants
            if players[index].status not in (PlayerStatus.FOLDED, PlayerStatus.OUT)
        ]
        if amount > 0 and eligible:
            pots.append(Pot(amount=amount, eligible=eligible))
        previous = level

    return pots
