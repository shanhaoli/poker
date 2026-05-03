from app.manager import GameManager
from poker_engine.game import GameConfig
from poker_engine.models import Street


def test_manager_runs_bots_until_human_turn_or_hand_over() -> None:
    manager = GameManager()
    game_id, game = manager.create_game(GameConfig(num_bots=2, starting_stack=1000, seed=10))

    state = game.to_dict()

    assert game_id
    assert state["street"] in {Street.PRE_FLOP.value, Street.HAND_OVER.value}
    assert state["to_act"] in {"p0", None}
