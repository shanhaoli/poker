import asyncio

from app import main


def test_api_create_game_and_apply_action() -> None:
    created = asyncio.run(
        main.create_game(
            main.CreateGameRequest(
                num_bots=2,
                starting_stack=1000,
                small_blind=5,
                big_blind=10,
                seed=99,
                bot_skill="expert",
            )
        )
    )
    game_id = created["game_id"]
    state = created["game_state"]
    created_game = main.manager.get_game(game_id)

    assert game_id
    assert created_game.config.bot_skill == "expert"
    assert state["to_act"] == "p0"
    assert state["available_actions"]
    assert "hand_probabilities" in state["hero_odds"]
    assert "recent_events" in state
    assert all(player["name"].startswith("Bot ") for player in state["players"] if not player["is_human"])

    first_action = state["available_actions"][0]
    updated = asyncio.run(
        main.apply_action(
            game_id,
            main.ActionRequest(player_id="p0", action=first_action["action"]),
        )
    )

    assert updated["game_id"] == game_id
    assert "players" in updated["game_state"]


def test_multiplayer_room_hides_other_human_cards_and_checks_token() -> None:
    created = asyncio.run(main.create_room(main.CreateRoomRequest(player_name="", seed=101, bot_skill="casual")))
    game_id = created["game_id"]
    alice_id = created["player_id"]
    alice_token = created["token"]
    room_code = game_id[:8]
    alice_name = next(player for player in created["game_state"]["players"] if player["id"] == alice_id)["name"]
    created_room = main.manager.get_game(game_id)

    joined = asyncio.run(main.join_room(room_code, main.JoinRoomRequest(player_name="")))
    bob_id = joined["player_id"]
    bob_token = joined["token"]
    bob_name = next(player for player in joined["game_state"]["players"] if player["id"] == bob_id)["name"]

    assert joined["game_id"] == game_id
    assert created_room.config.bot_skill == "casual"
    assert alice_name != "Player 1"
    assert bob_name != "Player 2"

    started = asyncio.run(
        main.start_room(
            game_id,
            main.StartRoomRequest(player_id=alice_id, token=alice_token, bot_count=0),
        )
    )

    alice_state = started["game_state"]
    bob_state = asyncio.run(main.get_game(game_id, player_id=bob_id, token=bob_token))["game_state"]

    alice_cards = next(player for player in alice_state["players"] if player["id"] == alice_id)["hand"]
    alice_viewer = next(player for player in alice_state["players"] if player["id"] == alice_id)["is_viewer"]
    bob_cards_from_alice = next(player for player in alice_state["players"] if player["id"] == bob_id)["hand"]
    bob_viewer_from_alice = next(player for player in alice_state["players"] if player["id"] == bob_id)["is_viewer"]
    alice_cards_from_bob = next(player for player in bob_state["players"] if player["id"] == alice_id)["hand"]
    bob_cards = next(player for player in bob_state["players"] if player["id"] == bob_id)["hand"]
    bob_viewer = next(player for player in bob_state["players"] if player["id"] == bob_id)["is_viewer"]

    assert alice_cards != ["XX", "XX"]
    assert bob_cards != ["XX", "XX"]
    assert bob_cards_from_alice == ["XX", "XX"]
    assert alice_cards_from_bob == ["XX", "XX"]
    assert alice_viewer is True
    assert bob_viewer is True
    assert bob_viewer_from_alice is False

    if alice_state["to_act"] == alice_id:
        action = alice_state["available_actions"][0]
        updated = asyncio.run(
            main.apply_action(
                game_id,
                main.ActionRequest(player_id=alice_id, token=alice_token, action=action["action"]),
            )
        )
        assert updated["game_state"]["players"]
