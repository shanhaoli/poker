from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .cards import Card


class ActionType(str, Enum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    RAISE = "raise"
    ALL_IN = "all_in"


class Street(str, Enum):
    WAITING = "waiting"
    PRE_FLOP = "pre_flop"
    FLOP = "flop"
    TURN = "turn"
    RIVER = "river"
    SHOWDOWN = "showdown"
    HAND_OVER = "hand_over"


class PlayerStatus(str, Enum):
    ACTIVE = "active"
    FOLDED = "folded"
    ALL_IN = "all_in"
    OUT = "out"


@dataclass
class PlayerAction:
    action: ActionType
    amount: int | None = None


@dataclass(frozen=True)
class GameEvent:
    id: int
    hand_id: int
    street: Street
    type: str
    message: str
    created_at_order: int
    player_id: str | None = None
    action: ActionType | None = None
    amount: int | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "hand_id": self.hand_id,
            "street": self.street.value,
            "type": self.type,
            "player_id": self.player_id,
            "action": self.action.value if self.action else None,
            "amount": self.amount,
            "message": self.message,
            "created_at_order": self.created_at_order,
        }


@dataclass
class Player:
    id: str
    name: str
    stack: int
    is_human: bool = False
    hand: list[Card] = field(default_factory=list)
    status: PlayerStatus = PlayerStatus.ACTIVE
    current_bet: int = 0
    total_bet: int = 0
    acted_this_round: bool = False

    def reset_for_hand(self) -> None:
        self.hand = []
        self.current_bet = 0
        self.total_bet = 0
        self.acted_this_round = False
        self.status = PlayerStatus.ACTIVE if self.stack > 0 else PlayerStatus.OUT

    def commit(self, amount: int) -> int:
        committed = min(max(amount, 0), self.stack)
        self.stack -= committed
        self.current_bet += committed
        self.total_bet += committed
        if self.stack == 0 and self.status == PlayerStatus.ACTIVE:
            self.status = PlayerStatus.ALL_IN
        return committed
