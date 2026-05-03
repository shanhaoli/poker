from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

from poker_engine.bots import BotStrategy, RuleBasedBot
from poker_engine.errors import InvalidAction
from poker_engine.game import Game, GameConfig
from poker_engine.models import PlayerAction, Street


@dataclass
class ManagedGame:
    game: Game
    bot_strategy: BotStrategy = field(default_factory=RuleBasedBot)


class GameManager:
    def __init__(self) -> None:
        self._games: dict[str, ManagedGame] = {}

    def create_game(self, config: GameConfig) -> tuple[str, Game]:
        game_id = uuid4().hex
        game = Game(config)
        game.start_new_hand()
        managed = ManagedGame(game=game)
        self._games[game_id] = managed
        self.run_bots(game_id)
        return game_id, game

    def get_game(self, game_id: str) -> Game:
        return self._managed(game_id).game

    def apply_action(self, game_id: str, player_id: str, action: PlayerAction) -> Game:
        managed = self._managed(game_id)
        managed.game.apply_action(player_id, action)
        self.run_bots(game_id)
        return managed.game

    def start_next_hand(self, game_id: str) -> Game:
        managed = self._managed(game_id)
        if managed.game.street != Street.HAND_OVER:
            raise InvalidAction("Current hand is not over")
        managed.game.start_new_hand()
        self.run_bots(game_id)
        return managed.game

    def run_bots(self, game_id: str) -> None:
        managed = self._managed(game_id)
        game = managed.game
        safety = 0
        while game.to_act is not None and not game.players[game.to_act].is_human:
            safety += 1
            if safety > 200:
                raise RuntimeError("Bot action loop exceeded safety limit")
            player_index = game.to_act
            action = managed.bot_strategy.choose_action(game, player_index)
            game.apply_action(game.players[player_index].id, action)

    def _managed(self, game_id: str) -> ManagedGame:
        try:
            return self._games[game_id]
        except KeyError as exc:
            raise KeyError(f"Unknown game id: {game_id}") from exc
