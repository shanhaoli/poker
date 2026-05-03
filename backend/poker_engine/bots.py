from __future__ import annotations

from abc import ABC, abstractmethod

from .evaluator import evaluate
from .game import Game
from .models import ActionType, PlayerAction, Street
from .odds import estimate_player_equity


class BotStrategy(ABC):
    @abstractmethod
    def choose_action(self, game: Game, player_index: int) -> PlayerAction:
        raise NotImplementedError


class RuleBasedBot(BotStrategy):
    def choose_action(self, game: Game, player_index: int) -> PlayerAction:
        player = game.players[player_index]
        legal = game.legal_actions(player_index)
        legal_names = {item["action"] for item in legal}
        to_call = max(0, game.current_bet - player.current_bet)
        pot = sum(seat.total_bet for seat in game.players)
        pot_odds = to_call / (pot + to_call) if to_call > 0 else 0.0
        strength = self._estimate_strength(game, player_index)

        raise_option = next((item for item in legal if item["action"] == ActionType.RAISE.value), None)
        if raise_option and self._should_raise(game, player_index, strength, to_call, pot):
            return PlayerAction(ActionType.RAISE, self._raise_target(game, raise_option, strength, pot))

        if to_call == 0 and ActionType.CHECK.value in legal_names:
            if raise_option and self._should_open_bet(game, player_index, strength):
                return PlayerAction(ActionType.RAISE, self._raise_target(game, raise_option, strength, pot))
            return PlayerAction(ActionType.CHECK)

        if to_call > 0:
            if strength >= max(0.28, pot_odds + 0.08):
                return PlayerAction(ActionType.CALL)
            if to_call <= game.config.big_blind and strength >= 0.32:
                return PlayerAction(ActionType.CALL)
            if strength >= 0.88 and ActionType.ALL_IN.value in legal_names:
                return PlayerAction(ActionType.ALL_IN)
            return PlayerAction(ActionType.FOLD)

        return PlayerAction(ActionType.CHECK)

    def _estimate_strength(self, game: Game, player_index: int) -> float:
        player = game.players[player_index]
        cards = player.hand
        if game.street == Street.PRE_FLOP:
            first, second = cards
            suited = first.suit == second.suit
            pair = first.value == second.value
            high = max(first.value, second.value)
            if pair:
                return 0.65 + high / 100
            if high >= 13 and min(first.value, second.value) >= 10:
                return 0.62 + (0.05 if suited else 0)
            if high >= 12 and suited:
                return 0.5
            return 0.35 + high / 100

        opponent_count = len(
            [
                opponent
                for index, opponent in enumerate(game.players)
                if index != player_index and opponent.status.value not in {"folded", "out"}
            ]
        )
        if opponent_count > 0:
            estimate = estimate_player_equity(
                player.hand,
                game.community_cards,
                opponent_count=opponent_count,
                samples=220,
                seed=(game.config.seed or 0) + game.hand_id * 313 + player_index * 37 + len(game.community_cards),
            )
            return estimate.equity

        value = evaluate([*cards, *game.community_cards])
        return {
            8: 0.98,
            7: 0.95,
            6: 0.9,
            5: 0.85,
            4: 0.8,
            3: 0.7,
            2: 0.62,
            1: 0.52,
            0: 0.35,
        }[value.category]

    def _should_raise(
        self,
        game: Game,
        player_index: int,
        strength: float,
        to_call: int,
        pot: int,
    ) -> bool:
        if strength >= 0.78:
            return True
        if to_call > game.config.big_blind * 3:
            return False
        return strength >= 0.64 and self._is_late_position(game, player_index) and pot <= game.config.big_blind * 8

    def _should_open_bet(self, game: Game, player_index: int, strength: float) -> bool:
        if strength >= 0.62:
            return True
        return strength >= 0.48 and self._is_late_position(game, player_index)

    def _raise_target(self, game: Game, raise_option: dict, strength: float, pot: int) -> int:
        min_amount = raise_option["min_amount"]
        max_amount = raise_option["max_amount"]
        if strength >= 0.88:
            bet_size = max(game.config.big_blind * 3, int(pot * 0.75))
        elif strength >= 0.72:
            bet_size = max(game.config.big_blind * 2, int(pot * 0.55))
        else:
            bet_size = max(game.config.big_blind * 2, int(pot * 0.35))
        target = game.current_bet + bet_size
        return min(max_amount, max(min_amount, target))

    def _is_late_position(self, game: Game, player_index: int) -> bool:
        if game.dealer_index == player_index:
            return True
        if game.to_act is None:
            return False
        active_after = 0
        index = player_index
        while True:
            index = (index + 1) % len(game.players)
            if index == game.dealer_index:
                break
            if game.players[index].status.value == "active":
                active_after += 1
        return active_after <= 1


class LlmBotStrategy(BotStrategy):
    def choose_action(self, game: Game, player_index: int) -> PlayerAction:
        raise NotImplementedError("LlmBotStrategy is reserved for a future model integration")
