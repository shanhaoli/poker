from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from poker_engine.errors import GameCannotStart, InvalidAction
from poker_engine.game import GameConfig
from poker_engine.models import ActionType, PlayerAction

from .manager import GameManager


app = FastAPI(title="Local Texas Hold'em")
manager = GameManager()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CreateGameRequest(BaseModel):
    num_bots: int = Field(default=3, ge=1, le=8)
    starting_stack: int = Field(default=1000, ge=20)
    small_blind: int = Field(default=5, ge=1)
    big_blind: int = Field(default=10, ge=2)
    seed: int | None = None


class ActionRequest(BaseModel):
    player_id: str = "p0"
    action: ActionType
    amount: int | None = None


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/games")
def create_game(request: CreateGameRequest) -> dict:
    try:
        game_id, game = manager.create_game(
            GameConfig(
                num_bots=request.num_bots,
                starting_stack=request.starting_stack,
                small_blind=request.small_blind,
                big_blind=request.big_blind,
                seed=request.seed,
            )
        )
    except GameCannotStart as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"game_id": game_id, "game_state": game.to_dict()}


@app.get("/games/{game_id}")
def get_game(game_id: str) -> dict:
    try:
        game = manager.get_game(game_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"game_id": game_id, "game_state": game.to_dict()}


@app.post("/games/{game_id}/actions")
def apply_action(game_id: str, request: ActionRequest) -> dict:
    try:
        game = manager.apply_action(
            game_id,
            request.player_id,
            PlayerAction(action=request.action, amount=request.amount),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidAction as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"game_id": game_id, "game_state": game.to_dict()}


@app.post("/games/{game_id}/next-hand")
def next_hand(game_id: str) -> dict:
    try:
        game = manager.start_next_hand(game_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (InvalidAction, GameCannotStart) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"game_id": game_id, "game_state": game.to_dict()}
