from poker_engine.models import Player, PlayerStatus
from poker_engine.pots import build_side_pots


def test_builds_main_pot_and_side_pots() -> None:
    players = [
        Player(id="p0", name="A", stack=0, total_bet=100),
        Player(id="p1", name="B", stack=0, total_bet=50, status=PlayerStatus.ALL_IN),
        Player(id="p2", name="C", stack=0, total_bet=20, status=PlayerStatus.ALL_IN),
    ]

    pots = build_side_pots(players)

    assert [pot.amount for pot in pots] == [60, 60, 50]
    assert [pot.eligible for pot in pots] == [[0, 1, 2], [0, 1], [0]]


def test_folded_player_contributes_but_is_not_eligible() -> None:
    players = [
        Player(id="p0", name="A", stack=0, total_bet=100),
        Player(id="p1", name="B", stack=0, total_bet=100, status=PlayerStatus.FOLDED),
        Player(id="p2", name="C", stack=0, total_bet=50, status=PlayerStatus.ALL_IN),
    ]

    pots = build_side_pots(players)

    assert [pot.amount for pot in pots] == [150, 100]
    assert [pot.eligible for pot in pots] == [[0, 2], [0]]
