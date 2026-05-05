from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock
from uuid import uuid4

from poker_engine.bots import BotStrategy, RuleBasedBot
from poker_engine.errors import InvalidAction
from poker_engine.game import Game, GameConfig
from poker_engine.models import PlayerAction, Street


@dataclass
class ManagedGame:
    game: Game
    bot_strategy: BotStrategy = field(default_factory=RuleBasedBot)
    player_tokens: dict[str, str] = field(default_factory=dict)
    lock: RLock = field(default_factory=RLock)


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

    def create_room(self, name: str, config: GameConfig) -> tuple[str, str, str, Game]:
        game_id = uuid4().hex
        game = Game(
            GameConfig(
                num_bots=0,
                starting_stack=config.starting_stack,
                small_blind=config.small_blind,
                big_blind=config.big_blind,
                seed=config.seed,
                bot_skill=config.bot_skill,
                human_names=[name],
            )
        )
        player = game.players[0]
        token = uuid4().hex
        self._games[game_id] = ManagedGame(game=game, player_tokens={player.id: token})
        return game_id, player.id, token, game

    def join_room(self, game_id: str, name: str) -> tuple[str, str, Game]:
        managed = self._managed(game_id)
        with managed.lock:
            if len(managed.game.players) >= 9:
                raise InvalidAction("Room is full")
            player = managed.game.add_human_player(name)
            token = uuid4().hex
            managed.player_tokens[player.id] = token
            return player.id, token, managed.game

    def start_room(self, game_id: str, player_id: str, token: str, bot_count: int = 0) -> Game:
        managed = self._managed(game_id)
        with managed.lock:
            self._validate_token(managed, player_id, token)
            if managed.game.street != Street.WAITING:
                raise InvalidAction("Game has already started")
            if len(managed.game.players) + bot_count > 9:
                raise InvalidAction("Too many seats")
            managed.game.add_bot_players(bot_count)
            managed.game.start_new_hand()
            self.run_bots(game_id)
            return managed.game

    def get_game(self, game_id: str) -> Game:
        return self._managed(game_id).game

    def validate_player(self, game_id: str, player_id: str, token: str) -> None:
        managed = self._managed(game_id)
        self._validate_token(managed, player_id, token)

    def apply_action(
        self,
        game_id: str,
        player_id: str,
        action: PlayerAction,
        token: str | None = None,
    ) -> Game:
        managed = self._managed(game_id)
        with managed.lock:
            if token is not None:
                self._validate_token(managed, player_id, token)
            managed.game.apply_action(player_id, action)
            self.run_bots(game_id)
            return managed.game

    def start_next_hand(self, game_id: str, player_id: str | None = None, token: str | None = None) -> Game:
        managed = self._managed(game_id)
        with managed.lock:
            if player_id is not None and token is not None:
                self._validate_token(managed, player_id, token)
            if managed.game.street != Street.HAND_OVER:
                raise InvalidAction("Current hand is not over")
            managed.game.start_new_hand()
            self.run_bots(game_id)
            return managed.game

    def resolve_game_id(self, game_id: str) -> str:
        room_code = game_id.strip().lower()
        if not room_code:
            raise KeyError("Unknown game id: ")
        if room_code in self._games:
            return room_code

        matches = [known_id for known_id in self._games if known_id.startswith(room_code)]
        if len(matches) == 1:
            return matches[0]
        if matches:
            raise InvalidAction("Room code is ambiguous; enter more characters")
        raise KeyError(f"Unknown game id: {game_id}")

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
        return self._games[self.resolve_game_id(game_id)]

    def _validate_token(self, managed: ManagedGame, player_id: str, token: str) -> None:
        if managed.player_tokens.get(player_id) != token:
            raise InvalidAction("Player token is invalid")
