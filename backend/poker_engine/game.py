from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Any

from .cards import Card, Deck
from .errors import GameCannotStart, InvalidAction
from .evaluator import HandValue, evaluate
from .models import ActionType, GameEvent, Player, PlayerAction, PlayerStatus, Street
from .odds import estimate_player_equity
from .pots import Pot, build_side_pots


BETTING_STREETS = {Street.PRE_FLOP, Street.FLOP, Street.TURN, Street.RIVER}

HUMAN_NAME_POOL = [
    "Maple",
    "Nova",
    "River",
    "Scout",
    "Juno",
    "Mika",
    "Sage",
    "Echo",
    "Indigo",
    "Rowan",
    "Pixel",
    "Atlas",
]
BOT_NAME_POOL = [
    "Finch",
    "Lou",
    "Vale",
    "Reed",
    "Stack",
    "Quinn",
    "Hart",
    "Spade",
    "Club",
    "Deal",
    "Pot",
    "Tilt",
]
DEFAULT_PLAYER_NAMES = {"", "Player", "Player 1", "You"}


@dataclass
class GameConfig:
    num_bots: int = 3
    starting_stack: int = 1000
    small_blind: int = 5
    big_blind: int = 10
    seed: int | None = None
    bot_skill: str = "standard"
    human_names: list[str] | None = None


class Game:
    def __init__(self, config: GameConfig | None = None) -> None:
        self.config = config or GameConfig()
        if self.config.num_bots < 0:
            raise GameCannotStart("Bot count cannot be negative")
        if self.config.small_blind <= 0 or self.config.big_blind <= self.config.small_blind:
            raise GameCannotStart("Blinds must be positive and big blind must exceed small blind")

        self._name_rng = random.Random(self.config.seed)
        self._allocated_names: set[str] = set()
        human_names = self._human_names(self.config.human_names)
        self.players = [
            *[
                Player(id=f"p{index}", name=name, stack=self.config.starting_stack, is_human=True)
                for index, name in enumerate(human_names)
            ],
            *[
                Player(
                    id=f"p{index}",
                    name=self._default_bot_name(index - len(human_names) + 1),
                    stack=self.config.starting_stack,
                )
                for index in range(len(human_names), len(human_names) + self.config.num_bots)
            ],
        ]
        self.hand_id = 0
        self.dealer_index = -1
        self.small_blind_index: int | None = None
        self.big_blind_index: int | None = None
        self.to_act: int | None = None
        self.street = Street.WAITING
        self.deck: Deck | None = None
        self.community_cards: list[Card] = []
        self.current_bet = 0
        self.min_raise = self.config.big_blind
        self.last_pots: list[Pot] = []
        self.last_hand_values: dict[int, HandValue] = {}
        self.last_winners: list[int] = []
        self.events: list[GameEvent] = []
        self._next_event_id = 1

    def add_human_player(self, name: str) -> Player:
        if self.street != Street.WAITING:
            raise InvalidAction("Cannot join after the game has started")
        player = Player(
            id=f"p{len(self.players)}",
            name=self._human_name(name, len(self.players) + 1),
            stack=self.config.starting_stack,
            is_human=True,
        )
        self.players.append(player)
        return player

    def add_bot_players(self, count: int) -> None:
        if self.street != Street.WAITING:
            raise InvalidAction("Cannot add bots after the game has started")
        if count < 0:
            raise InvalidAction("Bot count cannot be negative")
        existing_bots = len([player for player in self.players if not player.is_human])
        for offset in range(count):
            bot_number = existing_bots + offset + 1
            self.players.append(
                Player(
                    id=f"p{len(self.players)}",
                    name=self._default_bot_name(bot_number),
                    stack=self.config.starting_stack,
                )
            )

    def start_new_hand(self) -> None:
        if len(self._players_with_chips()) < 2:
            raise GameCannotStart("At least two players need chips to start a hand")

        self.hand_id += 1
        self.deck = Deck(None if self.config.seed is None else self.config.seed + self.hand_id)
        self.community_cards = []
        self.current_bet = 0
        self.min_raise = self.config.big_blind
        self.last_pots = []
        self.last_hand_values = {}
        self.last_winners = []

        for player in self.players:
            player.reset_for_hand()

        self.dealer_index = self._next_index(self.dealer_index, self._has_chips)
        active_count = len(self._players_with_chips())
        if active_count == 2:
            self.small_blind_index = self.dealer_index
            self.big_blind_index = self._next_index(self.small_blind_index, self._has_chips)
        else:
            self.small_blind_index = self._next_index(self.dealer_index, self._has_chips)
            self.big_blind_index = self._next_index(self.small_blind_index, self._has_chips)

        self.street = Street.PRE_FLOP
        self._emit_event(
            "hand_started",
            f"第 {self.hand_id} 手牌开始，按钮位是{self._subject(self.dealer_index)}。",
        )
        self._post_blind(self.small_blind_index, self.config.small_blind)
        self._post_blind(self.big_blind_index, self.config.big_blind)
        for player in self.players:
            player.acted_this_round = False

        self._deal_hole_cards()
        self.to_act = (
            self.dealer_index
            if active_count == 2
            else self._next_index(self.big_blind_index, self._can_act)
        )
        if not self._can_act(self.to_act):
            self._check_round_progress()

    def legal_actions(self, player_index: int) -> list[dict[str, Any]]:
        if self.street not in BETTING_STREETS or self.to_act != player_index:
            return []
        player = self.players[player_index]
        if player.status != PlayerStatus.ACTIVE:
            return []

        to_call = max(0, self.current_bet - player.current_bet)
        max_raise_to = player.current_bet + player.stack
        actions: list[dict[str, Any]] = []

        if to_call == 0:
            actions.append({"action": ActionType.CHECK.value})
        else:
            actions.append({"action": ActionType.FOLD.value})
            actions.append({"action": ActionType.CALL.value, "amount": min(to_call, player.stack)})

        min_raise_to = self.current_bet + self.min_raise
        if max_raise_to >= min_raise_to:
            actions.append(
                {
                    "action": ActionType.RAISE.value,
                    "min_amount": min_raise_to,
                    "max_amount": max_raise_to,
                }
            )
        if player.stack > 0:
            actions.append({"action": ActionType.ALL_IN.value, "amount": player.stack})
        return actions

    def apply_action(self, player_id: str, action: PlayerAction) -> None:
        player_index = self._player_index(player_id)
        if player_index != self.to_act:
            raise InvalidAction("It is not this player's turn")
        if self.street not in BETTING_STREETS:
            raise InvalidAction("No betting action is available now")

        player = self.players[player_index]
        if player.status != PlayerStatus.ACTIVE:
            raise InvalidAction("Player cannot act")

        action_type = ActionType(action.action)
        amount = self._action_event_amount(player, action_type, action.amount)
        if action_type == ActionType.FOLD:
            self._fold(player)
        elif action_type == ActionType.CHECK:
            self._check(player)
        elif action_type == ActionType.CALL:
            self._call(player)
        elif action_type == ActionType.RAISE:
            self._raise_to(player, action.amount)
        elif action_type == ActionType.ALL_IN:
            self._all_in(player)
        else:
            raise InvalidAction(f"Unsupported action: {action.action}")

        self._emit_event(
            "player_action",
            self._action_message(player, action_type, amount),
            player_index=player_index,
            action=action_type,
            amount=amount,
        )
        self._check_round_progress()

    def to_dict(
        self,
        hide_opponent_cards: bool = True,
        viewer_player_id: str | None = None,
    ) -> dict[str, Any]:
        return {
            "hand_id": self.hand_id,
            "street": self.street.value,
            "dealer": self._player_id_or_none(self.dealer_index),
            "small_blind": self._player_id_or_none(self.small_blind_index),
            "big_blind": self._player_id_or_none(self.big_blind_index),
            "to_act": self._player_id_or_none(self.to_act),
            "current_bet": self.current_bet,
            "min_raise": self.min_raise,
            "community_cards": [card.code for card in self.community_cards],
            "pot": sum(player.total_bet for player in self.players),
            "pots": [pot.to_dict() for pot in self.last_pots],
            "winners": [self.players[index].id for index in self.last_winners],
            "hero_odds": self._hero_odds(viewer_player_id),
            "players": [
                self._player_to_dict(index, player, hide_opponent_cards, viewer_player_id)
                for index, player in enumerate(self.players)
            ],
            "available_actions": self._available_actions_for_human(viewer_player_id),
            "events": [event.to_dict() for event in self.events],
            "recent_events": [event.to_dict() for event in self.events[-12:]],
            "last_event_id": self.events[-1].id if self.events else None,
            "game_over": len(self._players_with_chips()) < 2 and self.street == Street.HAND_OVER,
        }

    def _player_to_dict(
        self,
        index: int,
        player: Player,
        hide_opponent_cards: bool,
        viewer_player_id: str | None,
    ) -> dict[str, Any]:
        should_show = (
            (viewer_player_id is None and player.is_human)
            or player.id == viewer_player_id
            or not hide_opponent_cards
            or self.street in (Street.SHOWDOWN, Street.HAND_OVER)
            or player.status in (PlayerStatus.FOLDED, PlayerStatus.OUT)
        )
        hand = [card.code for card in player.hand] if should_show else ["XX" for _ in player.hand]
        hand_value = self.last_hand_values.get(index)
        return {
            "id": player.id,
            "name": player.name,
            "is_human": player.is_human,
            "is_viewer": player.id == viewer_player_id or (viewer_player_id is None and player.id == "p0"),
            "stack": player.stack,
            "status": player.status.value,
            "hand": hand,
            "current_bet": player.current_bet,
            "total_bet": player.total_bet,
            "acted_this_round": player.acted_this_round,
            "hand_value": hand_value.to_dict() if hand_value else None,
        }

    def _hero_odds(self, viewer_player_id: str | None = None) -> dict[str, Any] | None:
        hero_index = next(
            (
                index
                for index, player in enumerate(self.players)
                if player.is_human and (viewer_player_id is None or player.id == viewer_player_id)
            ),
            None,
        )
        if hero_index is None:
            return None
        hero = self.players[hero_index]
        if hero.status in (PlayerStatus.FOLDED, PlayerStatus.OUT) or len(hero.hand) != 2:
            return None
        opponents = [
            index
            for index, player in enumerate(self.players)
            if index != hero_index and player.status not in (PlayerStatus.FOLDED, PlayerStatus.OUT)
        ]
        if self.street == Street.HAND_OVER and self.last_hand_values:
            won = hero_index in self.last_winners
            return {
                "win": 1.0 if won else 0.0,
                "tie": 0.0,
                "lose": 0.0 if won else 1.0,
                "equity": 1.0 if won else 0.0,
                "samples": 0,
                "hand_probabilities": {
                    self.last_hand_values[hero_index].name: 1.0,
                },
            }
        estimate = estimate_player_equity(
            hero.hand,
            self.community_cards,
            opponent_count=len(opponents),
            samples=700,
            seed=(self.config.seed or 0) + self.hand_id * 101 + len(self.community_cards) * 17,
        )
        result = estimate.to_dict()
        result["made_hand"] = self._hero_made_hand(hero)
        result["draws"] = self._hero_draws(hero)
        return result

    def _hero_made_hand(self, hero: Player) -> str | None:
        if len(self.community_cards) < 3:
            return None
        return evaluate([*hero.hand, *self.community_cards]).name

    def _hero_draws(self, hero: Player) -> list[str]:
        if len(self.community_cards) < 3 or len(self.community_cards) >= 5:
            return []
        cards = [*hero.hand, *self.community_cards]
        draws: list[str] = []

        suit_counts: dict[str, int] = {}
        for card in cards:
            suit_counts[card.suit] = suit_counts.get(card.suit, 0) + 1
        if max(suit_counts.values(), default=0) >= 4:
            draws.append("flush_draw")

        values = {card.value for card in cards}
        if 14 in values:
            values.add(1)
        for low in range(1, 11):
            window = {low, low + 1, low + 2, low + 3, low + 4}
            present = len(values & window)
            if present >= 4:
                draws.append("straight_draw")
                break

        return draws

    def _available_actions_for_human(self, viewer_player_id: str | None = None) -> list[dict[str, Any]]:
        if self.to_act is None:
            return []
        player = self.players[self.to_act]
        if viewer_player_id is not None and player.id != viewer_player_id:
            return []
        return self.legal_actions(self.to_act) if player.is_human else []

    def _fold(self, player: Player) -> None:
        if self.current_bet <= player.current_bet:
            raise InvalidAction("Cannot fold when checking is available")
        player.status = PlayerStatus.FOLDED
        player.acted_this_round = True

    def _check(self, player: Player) -> None:
        if self.current_bet != player.current_bet:
            raise InvalidAction("Cannot check while facing a bet")
        player.acted_this_round = True

    def _call(self, player: Player) -> None:
        to_call = self.current_bet - player.current_bet
        if to_call <= 0:
            raise InvalidAction("Cannot call when no bet is outstanding")
        player.commit(to_call)
        player.acted_this_round = True

    def _raise_to(self, player: Player, amount: int | None) -> None:
        if amount is None:
            raise InvalidAction("Raise amount is required")
        if amount <= self.current_bet:
            raise InvalidAction("Raise must exceed the current bet")
        if amount < self.current_bet + self.min_raise:
            raise InvalidAction("Raise is below the minimum raise")
        if amount > player.current_bet + player.stack:
            raise InvalidAction("Raise exceeds the player's stack")

        old_current_bet = self.current_bet
        player.commit(amount - player.current_bet)
        self.current_bet = amount
        self.min_raise = amount - old_current_bet
        self._reset_other_players_after_bet(player)
        player.acted_this_round = True

    def _all_in(self, player: Player) -> None:
        if player.stack <= 0:
            raise InvalidAction("Player is already all-in")
        old_current_bet = self.current_bet
        player.commit(player.stack)
        if player.current_bet > self.current_bet:
            self.current_bet = player.current_bet
            raise_size = self.current_bet - old_current_bet
            if raise_size >= self.min_raise:
                self.min_raise = raise_size
            self._reset_other_players_after_bet(player)
        player.acted_this_round = True

    def _reset_other_players_after_bet(self, bettor: Player) -> None:
        for other in self.players:
            if other is not bettor and other.status == PlayerStatus.ACTIVE:
                other.acted_this_round = False

    def _check_round_progress(self) -> None:
        if len(self._not_folded_indices()) == 1:
            self._award_uncontested()
            return

        active = [self.players[index] for index in self._active_indices()]
        if len(active) <= 1 and all(player.current_bet == self.current_bet for player in active):
            self._runout_to_showdown()
            return

        if self._betting_round_complete():
            self._advance_street()
            return

        self.to_act = self._next_index(self.to_act, self._can_act)

    def _betting_round_complete(self) -> bool:
        active = [self.players[index] for index in self._active_indices()]
        return all(
            player.acted_this_round and player.current_bet == self.current_bet
            for player in active
        )

    def _advance_street(self) -> None:
        for player in self.players:
            player.current_bet = 0
            player.acted_this_round = False
        self.current_bet = 0
        self.min_raise = self.config.big_blind

        if self.street == Street.PRE_FLOP:
            self._burn()
            self.community_cards.extend(self._draw(3))
            self.street = Street.FLOP
            self._emit_event("street_advanced", "翻牌发出。")
        elif self.street == Street.FLOP:
            self._burn()
            self.community_cards.extend(self._draw(1))
            self.street = Street.TURN
            self._emit_event("street_advanced", "转牌发出。")
        elif self.street == Street.TURN:
            self._burn()
            self.community_cards.extend(self._draw(1))
            self.street = Street.RIVER
            self._emit_event("street_advanced", "河牌发出。")
        elif self.street == Street.RIVER:
            self._showdown()
            return

        if len(self._active_indices()) <= 1:
            self._runout_to_showdown()
        else:
            self.to_act = self._next_index(self.dealer_index, self._can_act)

    def _runout_to_showdown(self) -> None:
        while self.street in (Street.PRE_FLOP, Street.FLOP, Street.TURN):
            self._advance_street()
            if self.street == Street.HAND_OVER:
                return
        if self.street == Street.RIVER:
            self._showdown()

    def _showdown(self) -> None:
        self.street = Street.SHOWDOWN
        self.to_act = None
        self._emit_event("showdown", "进入摊牌，亮出仍在牌局中的手牌。")
        contenders = self._not_folded_indices()
        self.last_hand_values = {
            index: evaluate([*self.players[index].hand, *self.community_cards])
            for index in contenders
        }

        awarded_pots: list[Pot] = []
        winners_seen: list[int] = []
        for pot in build_side_pots(self.players):
            best = max(self.last_hand_values[index] for index in pot.eligible)
            winners = [index for index in pot.eligible if self.last_hand_values[index] == best]
            share = pot.amount // len(winners)
            remainder = pot.amount % len(winners)
            for offset, winner in enumerate(sorted(winners)):
                self.players[winner].stack += share + (1 if offset < remainder else 0)
                if winner not in winners_seen:
                    winners_seen.append(winner)
            awarded_pots.append(Pot(amount=pot.amount, eligible=pot.eligible, winners=sorted(winners)))

        self.last_pots = awarded_pots
        self.last_winners = winners_seen
        for pot in awarded_pots:
            winner_names = ", ".join(self._display_name(index) for index in pot.winners or [])
            first_winner = pot.winners[0] if pot.winners else None
            self._emit_event(
                "pot_awarded",
                f"{winner_names} 赢得底池 {pot.amount}。",
                player_index=first_winner,
                amount=pot.amount,
            )
        self.street = Street.HAND_OVER
        self._emit_event("hand_over", self._hand_over_message())

    def _award_uncontested(self) -> None:
        winner = self._not_folded_indices()[0]
        amount = sum(player.total_bet for player in self.players)
        self.players[winner].stack += amount
        self.last_pots = [Pot(amount=amount, eligible=[winner], winners=[winner])] if amount else []
        self.last_winners = [winner]
        self.to_act = None
        self.street = Street.HAND_OVER
        self._emit_event(
            "pot_awarded",
            f"{self._display_name(winner)} 赢得无人争夺的底池 {amount}。",
            player_index=winner,
            amount=amount,
        )
        self._emit_event("hand_over", self._hand_over_message())

    def _post_blind(self, player_index: int | None, amount: int) -> None:
        if player_index is None:
            raise GameCannotStart("Blind player is missing")
        player = self.players[player_index]
        player.commit(amount)
        self.current_bet = max(self.current_bet, player.current_bet)
        self._emit_event(
            "blind_posted",
            f"{self._subject(player_index)}下盲注 {amount}。",
            player_index=player_index,
            amount=amount,
        )

    def _deal_hole_cards(self) -> None:
        for _ in range(2):
            for index in self._players_with_chips():
                self.players[index].hand.extend(self._draw(1))

    def _burn(self) -> None:
        self._draw(1)

    def _draw(self, count: int) -> list[Card]:
        if self.deck is None:
            raise GameCannotStart("Deck has not been initialized")
        return self.deck.draw(count)

    def _player_index(self, player_id: str) -> int:
        for index, player in enumerate(self.players):
            if player.id == player_id:
                return index
        raise InvalidAction(f"Unknown player id: {player_id}")

    def _player_id_or_none(self, index: int | None) -> str | None:
        return None if index is None else self.players[index].id

    def _emit_event(
        self,
        event_type: str,
        message: str,
        *,
        player_index: int | None = None,
        action: ActionType | None = None,
        amount: int | None = None,
    ) -> None:
        event_id = self._next_event_id
        self._next_event_id += 1
        self.events.append(
            GameEvent(
                id=event_id,
                hand_id=self.hand_id,
                street=self.street,
                type=event_type,
                player_id=self._player_id_or_none(player_index),
                action=action,
                amount=amount,
                message=message,
                created_at_order=event_id,
            )
        )

    def _action_event_amount(
        self,
        player: Player,
        action_type: ActionType,
        requested_amount: int | None,
    ) -> int | None:
        if action_type == ActionType.CALL:
            return min(max(0, self.current_bet - player.current_bet), player.stack)
        if action_type == ActionType.RAISE:
            return requested_amount
        if action_type == ActionType.ALL_IN:
            return player.stack
        return None

    def _action_message(self, player: Player, action_type: ActionType, amount: int | None) -> str:
        name = f"{player.name} "
        if action_type == ActionType.FOLD:
            return f"{name}弃牌。"
        if action_type == ActionType.CHECK:
            return f"{name}过牌。"
        if action_type == ActionType.CALL:
            return f"{name}跟注 {amount or 0}。"
        if action_type == ActionType.RAISE:
            return f"{name}加注到 {amount or player.current_bet}。"
        if action_type == ActionType.ALL_IN:
            return f"{name}全下 {amount or player.total_bet}。"
        return f"{name}行动。"

    def _hand_over_message(self) -> str:
        winner_names = ", ".join(self._display_name(index) for index in self.last_winners)
        return f"本手牌结束，赢家：{winner_names}。" if winner_names else "本手牌结束。"

    def _display_name(self, index: int) -> str:
        player = self.players[index]
        return player.name

    def _subject(self, index: int) -> str:
        player = self.players[index]
        return f"{player.name} "

    def _human_names(self, configured_names: list[str] | None) -> list[str]:
        names = configured_names if configured_names is not None else [""]
        return [self._human_name(name, index + 1) for index, name in enumerate(names)]

    def _human_name(self, name: str, seat_number: int) -> str:
        cleaned = name.strip()
        if cleaned not in DEFAULT_PLAYER_NAMES:
            self._allocated_names.add(cleaned)
            return cleaned
        return self._default_name(HUMAN_NAME_POOL, f"Player {seat_number}")

    def _default_bot_name(self, bot_number: int) -> str:
        suffix = self._default_name(BOT_NAME_POOL, str(bot_number))
        return f"Bot {suffix}"

    def _default_name(self, pool: list[str], fallback: str) -> str:
        choices = [name for name in pool if name not in self._allocated_names]
        name = self._name_rng.choice(choices) if choices else fallback
        self._allocated_names.add(name)
        return name

    def _players_with_chips(self) -> list[int]:
        return [index for index, player in enumerate(self.players) if player.stack > 0]

    def _active_indices(self) -> list[int]:
        return [index for index, player in enumerate(self.players) if player.status == PlayerStatus.ACTIVE]

    def _not_folded_indices(self) -> list[int]:
        return [
            index
            for index, player in enumerate(self.players)
            if player.status not in (PlayerStatus.FOLDED, PlayerStatus.OUT)
        ]

    def _has_chips(self, index: int | None) -> bool:
        return index is not None and self.players[index].stack > 0

    def _can_act(self, index: int | None) -> bool:
        return index is not None and self.players[index].status == PlayerStatus.ACTIVE

    def _next_index(self, start: int | None, predicate) -> int:
        if start is None:
            start = -1
        for offset in range(1, len(self.players) + 1):
            index = (start + offset) % len(self.players)
            if predicate(index):
                return index
        raise GameCannotStart("No eligible player found")
