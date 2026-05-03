from poker_engine.cards import Card
from poker_engine.evaluator import evaluate


def cards(codes: str) -> list[Card]:
    return [Card.from_code(code) for code in codes.split()]


def test_straight_flush_beats_four_of_a_kind() -> None:
    straight_flush = evaluate(cards("As Ks Qs Js Ts 2d 3c"))
    quads = evaluate(cards("Ah Ac Ad As Kd 2c 3h"))

    assert straight_flush > quads
    assert straight_flush.name == "straight_flush"


def test_wheel_straight_is_ranked_as_five_high() -> None:
    value = evaluate(cards("Ah 2c 3d 4s 5h Kc Qd"))

    assert value.name == "straight"
    assert value.kickers == (5,)


def test_two_pair_uses_kicker_to_break_tie() -> None:
    stronger = evaluate(cards("Ah Ac Kd Ks Qh 2c 3d"))
    weaker = evaluate(cards("Ah Ac Kd Ks Jh 2c 3d"))

    assert stronger > weaker
