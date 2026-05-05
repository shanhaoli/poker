from poker_engine.bots import RuleBasedBot
from poker_engine.game import Game, GameConfig


def test_bot_profiles_are_deterministic_for_same_seed() -> None:
    strategy = RuleBasedBot()
    first = Game(GameConfig(num_bots=3, seed=12))
    second = Game(GameConfig(num_bots=3, seed=12))

    first_profiles = [strategy._profile_for_player(first, index).name for index in range(1, 4)]
    second_profiles = [strategy._profile_for_player(second, index).name for index in range(1, 4)]

    assert first_profiles == second_profiles


def test_bot_profiles_vary_across_seats() -> None:
    strategy = RuleBasedBot()
    game = Game(GameConfig(num_bots=4, seed=21))

    profiles = [strategy._profile_for_player(game, index).name for index in range(1, 5)]

    assert len(set(profiles)) >= 3
