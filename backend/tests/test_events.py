from app.manager import GameManager
from poker_engine.game import Game, GameConfig
from poker_engine.models import ActionType, PlayerAction, Street


def event_types(game: Game) -> list[str]:
    return [event.type for event in game.events]


def test_new_hand_records_start_and_blinds() -> None:
    game = Game(GameConfig(num_bots=2, starting_stack=1000, seed=20))
    game.start_new_hand()

    state = game.to_dict()

    assert state["last_event_id"] == 3
    assert [event["type"] for event in state["events"]] == [
        "hand_started",
        "blind_posted",
        "blind_posted",
    ]
    assert [event["hand_id"] for event in state["events"]] == [1, 1, 1]
    assert [event["id"] for event in state["events"]] == [1, 2, 3]
    assert state["recent_events"] == state["events"]


def test_manager_records_human_action_and_automatic_bot_actions() -> None:
    manager = GameManager()
    game_id, game = manager.create_game(GameConfig(num_bots=2, starting_stack=1000, seed=21))

    manager.apply_action(game_id, "p0", PlayerAction(ActionType.CALL))
    action_events = [
        event
        for event in game.to_dict()["events"]
        if event["type"] == "player_action"
    ]

    assert action_events[0]["player_id"] == "p0"
    assert action_events[0]["action"] == "call"
    assert any(event["player_id"] != "p0" for event in action_events)
    assert [event.id for event in game.events] == sorted(event.id for event in game.events)


def test_raise_fold_all_in_and_street_events_are_recorded() -> None:
    game = Game(GameConfig(num_bots=2, starting_stack=1000, seed=22))
    game.start_new_hand()

    game.apply_action("p0", PlayerAction(ActionType.RAISE, amount=30))
    game.apply_action("p1", PlayerAction(ActionType.FOLD))
    game.apply_action("p2", PlayerAction(ActionType.CALL))

    assert "street_advanced" in event_types(game)
    player_events = [event for event in game.events if event.type == "player_action"]
    assert [event.action for event in player_events] == [
        ActionType.RAISE,
        ActionType.FOLD,
        ActionType.CALL,
    ]
    assert player_events[0].amount == 30

    all_in_game = Game(GameConfig(num_bots=1, starting_stack=30, seed=23))
    all_in_game.start_new_hand()
    all_in_game.apply_action("p0", PlayerAction(ActionType.ALL_IN))
    all_in_game.apply_action("p1", PlayerAction(ActionType.CALL))

    assert ActionType.ALL_IN in [event.action for event in all_in_game.events if event.action]
    assert "showdown" in event_types(all_in_game)
    assert "pot_awarded" in event_types(all_in_game)
    assert all_in_game.street == Street.HAND_OVER


def test_uncontested_fold_records_pot_award_and_hand_over() -> None:
    game = Game(GameConfig(num_bots=1, starting_stack=1000, seed=24))
    game.start_new_hand()
    game.apply_action("p0", PlayerAction(ActionType.FOLD))

    assert event_types(game)[-2:] == ["pot_awarded", "hand_over"]
    assert game.events[-2].player_id == "p1"
    assert game.events[-2].amount == 15
