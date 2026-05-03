from app import main


def test_api_create_game_and_apply_action() -> None:
    created = main.create_game(
        main.CreateGameRequest(num_bots=2, starting_stack=1000, small_blind=5, big_blind=10, seed=99)
    )
    game_id = created["game_id"]
    state = created["game_state"]

    assert game_id
    assert state["to_act"] == "p0"
    assert state["available_actions"]
    assert "hand_probabilities" in state["hero_odds"]
    assert "recent_events" in state

    first_action = state["available_actions"][0]
    updated = main.apply_action(
        game_id,
        main.ActionRequest(player_id="p0", action=first_action["action"]),
    )

    assert updated["game_id"] == game_id
    assert "players" in updated["game_state"]
