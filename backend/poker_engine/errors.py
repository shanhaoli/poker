class PokerError(Exception):
    pass


class InvalidAction(PokerError):
    pass


class GameCannotStart(PokerError):
    pass
