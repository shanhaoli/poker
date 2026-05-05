from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import random

from .evaluator import evaluate
from .game import Game
from .models import ActionType, PlayerAction, Street
from .odds import estimate_player_equity


class BotStrategy(ABC):
    @abstractmethod
    def choose_action(self, game: Game, player_index: int) -> PlayerAction:
        raise NotImplementedError


@dataclass(frozen=True)
class BotProfile:
    name: str
    tightness: float
    aggression: float
    bluff_rate: float
    open_threshold: float
    pressure_threshold: float
    value_raise_threshold: float
    all_in_threshold: float
    raise_scale: float


@dataclass(frozen=True)
class SkillSettings:
    name: str
    equity_samples: int
    decisiveness: float
    noise: float
    bluff_bonus: float


BOT_PROFILES = (
    BotProfile(
        name="shark",
        tightness=0.05,
        aggression=0.78,
        bluff_rate=0.05,
        open_threshold=0.51,
        pressure_threshold=0.58,
        value_raise_threshold=0.67,
        all_in_threshold=0.9,
        raise_scale=0.78,
    ),
    BotProfile(
        name="brute",
        tightness=-0.02,
        aggression=0.9,
        bluff_rate=0.03,
        open_threshold=0.47,
        pressure_threshold=0.54,
        value_raise_threshold=0.61,
        all_in_threshold=0.84,
        raise_scale=0.95,
    ),
    BotProfile(
        name="maniac",
        tightness=-0.09,
        aggression=0.98,
        bluff_rate=0.18,
        open_threshold=0.41,
        pressure_threshold=0.48,
        value_raise_threshold=0.55,
        all_in_threshold=0.8,
        raise_scale=1.1,
    ),
    BotProfile(
        name="rock",
        tightness=0.12,
        aggression=0.36,
        bluff_rate=0.01,
        open_threshold=0.59,
        pressure_threshold=0.66,
        value_raise_threshold=0.74,
        all_in_threshold=0.93,
        raise_scale=0.62,
    ),
    BotProfile(
        name="trickster",
        tightness=0.0,
        aggression=0.64,
        bluff_rate=0.12,
        open_threshold=0.5,
        pressure_threshold=0.57,
        value_raise_threshold=0.64,
        all_in_threshold=0.86,
        raise_scale=0.72,
    ),
)

BOT_SKILL_SETTINGS = {
    "casual": SkillSettings(name="casual", equity_samples=90, decisiveness=0.9, noise=0.08, bluff_bonus=0.04),
    "standard": SkillSettings(name="standard", equity_samples=220, decisiveness=1.0, noise=0.035, bluff_bonus=0.0),
    "expert": SkillSettings(name="expert", equity_samples=420, decisiveness=1.08, noise=0.015, bluff_bonus=-0.02),
}


class RuleBasedBot(BotStrategy):
    def choose_action(self, game: Game, player_index: int) -> PlayerAction:
        player = game.players[player_index]
        legal = game.legal_actions(player_index)
        legal_names = {item["action"] for item in legal}
        profile = self._profile_for_player(game, player_index)
        skill = self._skill_for_game(game)
        rng = self._decision_rng(game, player_index)
        to_call = max(0, game.current_bet - player.current_bet)
        pot = sum(seat.total_bet for seat in game.players)
        pot_odds = to_call / (pot + to_call) if to_call > 0 else 0.0
        strength = self._estimate_strength(game, player_index, skill)
        pressure_strength = self._apply_noise(
            strength - profile.tightness * 0.35 + profile.aggression * 0.08,
            skill,
            rng,
        )

        raise_option = next((item for item in legal if item["action"] == ActionType.RAISE.value), None)
        if raise_option and self._should_raise(game, player_index, profile, skill, strength, pressure_strength, to_call, pot, rng):
            return PlayerAction(
                ActionType.RAISE,
                self._raise_target(game, raise_option, profile, skill, strength, pot, rng),
            )

        if to_call == 0 and ActionType.CHECK.value in legal_names:
            if raise_option and self._should_open_bet(game, player_index, profile, skill, strength, rng):
                return PlayerAction(
                    ActionType.RAISE,
                    self._raise_target(game, raise_option, profile, skill, strength, pot, rng),
                )
            return PlayerAction(ActionType.CHECK)

        if to_call > 0:
            if strength >= profile.all_in_threshold and ActionType.ALL_IN.value in legal_names:
                return PlayerAction(ActionType.ALL_IN)
            call_floor = max(
                0.22,
                pot_odds + 0.06 + profile.tightness * 0.22 - profile.aggression * 0.06 - (skill.decisiveness - 1.0) * 0.08,
            )
            cheap_peel = game.config.big_blind * (2 if profile.tightness > 0 else 3)
            if pressure_strength >= call_floor:
                return PlayerAction(ActionType.CALL)
            if (
                to_call <= cheap_peel
                and strength >= call_floor - 0.07
                and rng.random() < 0.45 + profile.bluff_rate + skill.bluff_bonus
            ):
                return PlayerAction(ActionType.CALL)
            return PlayerAction(ActionType.FOLD)

        return PlayerAction(ActionType.CHECK)

    def _estimate_strength(self, game: Game, player_index: int, skill: SkillSettings) -> float:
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
                samples=skill.equity_samples,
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

    def _should_raise(self, game: Game, player_index: int, profile: BotProfile, skill: SkillSettings, strength: float, pressure_strength: float, to_call: int, pot: int, rng: random.Random) -> bool:
        if strength >= profile.value_raise_threshold - (skill.decisiveness - 1.0) * 0.05:
            return True
        if to_call > game.config.big_blind * (2.5 + profile.aggression):
            return False
        if pressure_strength >= profile.pressure_threshold - (skill.decisiveness - 1.0) * 0.04 and self._is_late_position(game, player_index):
            return True
        if (
            game.street != Street.PRE_FLOP
            and to_call == 0
            and pot >= game.config.big_blind * 6
            and strength >= profile.open_threshold - 0.05
            and rng.random() < profile.bluff_rate + skill.bluff_bonus
        ):
            return True
        return False

    def _should_open_bet(self, game: Game, player_index: int, profile: BotProfile, skill: SkillSettings, strength: float, rng: random.Random) -> bool:
        threshold = profile.open_threshold - (skill.decisiveness - 1.0) * 0.04
        if strength >= threshold:
            return True
        if self._is_late_position(game, player_index) and strength >= threshold - 0.07:
            return True
        return game.street != Street.PRE_FLOP and strength >= 0.36 and rng.random() < profile.bluff_rate + skill.bluff_bonus

    def _raise_target(self, game: Game, raise_option: dict, profile: BotProfile, skill: SkillSettings, strength: float, pot: int, rng: random.Random) -> int:
        min_amount = raise_option["min_amount"]
        max_amount = raise_option["max_amount"]
        aggression_boost = 0.9 + (profile.raise_scale * skill.decisiveness) * (0.9 + rng.random() * 0.35)
        if strength >= profile.all_in_threshold:
            bet_size = max(game.config.big_blind * 4, int(pot * aggression_boost))
        elif strength >= profile.value_raise_threshold:
            bet_size = max(game.config.big_blind * 3, int(pot * (0.45 + profile.raise_scale * 0.32 * skill.decisiveness)))
        else:
            bet_size = max(game.config.big_blind * 2, int(pot * (0.24 + profile.raise_scale * 0.2 * skill.decisiveness)))
        target = game.current_bet + bet_size
        return min(max_amount, max(min_amount, target))

    def _profile_for_player(self, game: Game, player_index: int) -> BotProfile:
        bot_position = len([player for player in game.players[:player_index] if not player.is_human])
        profiles = list(BOT_PROFILES)
        random.Random((game.config.seed or 0) + 911).shuffle(profiles)
        return profiles[bot_position % len(profiles)]

    def _decision_rng(self, game: Game, player_index: int) -> random.Random:
        seed = (
            (game.config.seed or 0) * 1009
            + game.hand_id * 313
            + player_index * 37
            + len(game.community_cards) * 19
            + game.current_bet * 7
            + len(game.events)
        )
        return random.Random(seed)

    def _skill_for_game(self, game: Game) -> SkillSettings:
        return BOT_SKILL_SETTINGS.get(game.config.bot_skill, BOT_SKILL_SETTINGS["standard"])

    def _apply_noise(self, value: float, skill: SkillSettings, rng: random.Random) -> float:
        if skill.noise <= 0:
            return value
        return max(0.0, min(1.0, value + rng.uniform(-skill.noise, skill.noise)))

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
