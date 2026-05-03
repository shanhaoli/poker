from poker_engine.cards import Card
from poker_engine.odds import estimate_player_equity


def cards(codes: str) -> list[Card]:
    return [Card.from_code(code) for code in codes.split()]


def test_equity_estimate_returns_normalized_probabilities() -> None:
    estimate = estimate_player_equity(
        hero_hand=cards("Ah Ad"),
        community_cards=[],
        opponent_count=1,
        samples=100,
        seed=1,
    )

    assert estimate.equity > 0.7
    assert round(estimate.win + estimate.tie + estimate.lose, 6) == 1
    assert round(sum(estimate.hand_probabilities.values()), 6) == 1
    assert estimate.hand_probabilities
    assert estimate.samples == 100


def test_equity_estimate_can_handle_complete_board() -> None:
    estimate = estimate_player_equity(
        hero_hand=cards("Ah Kh"),
        community_cards=cards("Qh Jh Th 2c 3d"),
        opponent_count=2,
        samples=50,
        seed=2,
    )

    assert estimate.win == 1
    assert estimate.equity == 1
    assert estimate.hand_probabilities["straight_flush"] == 1
