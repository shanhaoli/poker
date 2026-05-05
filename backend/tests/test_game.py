import pytest

from poker_engine.errors import GameCannotStart, InvalidAction
from poker_engine.game import Game, GameConfig
from poker_engine.models import ActionType, PlayerAction, PlayerStatus, Street


def test_heads_up_fold_awards_pot_to_remaining_player() -> None:
    game = Game(GameConfig(num_bots=1, starting_stack=1000, seed=1))
    game.start_new_hand()

    assert game.to_act == 0
    game.apply_action("p0", PlayerAction(ActionType.FOLD))

    assert game.street == Street.HAND_OVER
    assert game.players[0].stack == 995
    assert game.players[1].stack == 1005
    assert game.last_winners == [1]


def test_call_and_check_advance_from_preflop_to_flop() -> None:
    game = Game(GameConfig(num_bots=2, starting_stack=1000, seed=2))
    game.start_new_hand()

    game.apply_action("p0", PlayerAction(ActionType.CALL))
    game.apply_action("p1", PlayerAction(ActionType.CALL))
    game.apply_action("p2", PlayerAction(ActionType.CHECK))

    assert game.street == Street.FLOP
    assert len(game.community_cards) == 3
    assert game.current_bet == 0
    assert sum(player.total_bet for player in game.players) == 30


def test_raise_must_be_called_before_next_street() -> None:
    game = Game(GameConfig(num_bots=2, starting_stack=1000, seed=3))
    game.start_new_hand()

    game.apply_action("p0", PlayerAction(ActionType.RAISE, amount=30))
    with pytest.raises(InvalidAction):
        game.apply_action("p1", PlayerAction(ActionType.CHECK))
    game.apply_action("p1", PlayerAction(ActionType.CALL))
    game.apply_action("p2", PlayerAction(ActionType.CALL))

    assert game.street == Street.FLOP
    assert [player.total_bet for player in game.players] == [30, 30, 30]


def test_all_in_can_be_called_and_reaches_showdown() -> None:
    game = Game(GameConfig(num_bots=1, starting_stack=30, seed=4))
    game.start_new_hand()

    game.apply_action("p0", PlayerAction(ActionType.ALL_IN))
    assert game.to_act == 1
    game.apply_action("p1", PlayerAction(ActionType.CALL))

    assert game.street == Street.HAND_OVER
    assert len(game.community_cards) == 5
    assert sum(player.stack for player in game.players) == 60
    assert game.last_pots[0].amount == 60


def test_player_with_zero_stack_is_out_on_next_hand() -> None:
    game = Game(GameConfig(num_bots=2, starting_stack=1000, seed=5))
    game.start_new_hand()
    game.street = Street.HAND_OVER
    game.players[1].stack = 0

    game.start_new_hand()

    assert game.players[1].status == PlayerStatus.OUT
    assert game.players[1].hand == []
    assert len([player for player in game.players if player.status != PlayerStatus.OUT]) == 2


def test_cannot_start_new_hand_with_fewer_than_two_stacks() -> None:
    game = Game(GameConfig(num_bots=1, starting_stack=1000, seed=6))
    game.players[1].stack = 0

    with pytest.raises(GameCannotStart):
        game.start_new_hand()


def test_default_player_and_bot_names_are_seeded_random_names() -> None:
    first = Game(GameConfig(num_bots=2, starting_stack=1000, seed=7))
    second = Game(GameConfig(num_bots=2, starting_stack=1000, seed=7))

    names = [player.name for player in first.players]

    assert names == [player.name for player in second.players]
    assert names[0] != "You"
    assert names[1:] != ["Bot 1", "Bot 2"]
    assert all(name.startswith("Bot ") for name in names[1:])
    assert len(set(names)) == len(names)
