from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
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
    bot_skill: Literal["casual", "standard", "expert"] = "standard"


class ActionRequest(BaseModel):
    player_id: str = "p0"
    action: ActionType
    amount: int | None = None
    token: str | None = None


class CreateRoomRequest(BaseModel):
    player_name: str = Field(default="", max_length=24)
    starting_stack: int = Field(default=1000, ge=20)
    small_blind: int = Field(default=5, ge=1)
    big_blind: int = Field(default=10, ge=2)
    seed: int | None = None
    bot_skill: Literal["casual", "standard", "expert"] = "standard"


class JoinRoomRequest(BaseModel):
    player_name: str = Field(default="", max_length=24)


class StartRoomRequest(BaseModel):
    player_id: str
    token: str
    bot_count: int = Field(default=0, ge=0, le=8)


class ViewerRequest(BaseModel):
    player_id: str
    token: str


@dataclass
class GameSocket:
    websocket: WebSocket
    player_id: str
    token: str


connections: dict[str, list[GameSocket]] = {}


def error_detail(exc: KeyError) -> str:
    return str(exc.args[0]) if exc.args else str(exc)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/games")
async def create_game(request: CreateGameRequest) -> dict:
    try:
        game_id, game = manager.create_game(
            GameConfig(
                num_bots=request.num_bots,
                starting_stack=request.starting_stack,
                small_blind=request.small_blind,
                big_blind=request.big_blind,
                seed=request.seed,
                bot_skill=request.bot_skill,
            )
        )
    except GameCannotStart as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"game_id": game_id, "game_state": game.to_dict()}


@app.get("/games/{game_id}")
async def get_game(game_id: str, player_id: str | None = None, token: str | None = None) -> dict:
    try:
        game_id = manager.resolve_game_id(game_id)
        game = manager.get_game(game_id)
        if player_id and token:
            manager.validate_player(game_id, player_id, token)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc)) from exc
    except InvalidAction as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"game_id": game_id, "game_state": game.to_dict(viewer_player_id=player_id)}


@app.post("/games/{game_id}/actions")
async def apply_action(game_id: str, request: ActionRequest) -> dict:
    try:
        game_id = manager.resolve_game_id(game_id)
        game = manager.apply_action(
            game_id,
            request.player_id,
            PlayerAction(action=request.action, amount=request.amount),
            token=request.token,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc)) from exc
    except InvalidAction as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast_game(game_id)
    return {"game_id": game_id, "game_state": game.to_dict(viewer_player_id=request.player_id)}


@app.post("/games/{game_id}/next-hand")
async def next_hand(game_id: str, request: ViewerRequest | None = None) -> dict:
    try:
        game_id = manager.resolve_game_id(game_id)
        game = manager.start_next_hand(
            game_id,
            player_id=request.player_id if request else None,
            token=request.token if request else None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc)) from exc
    except (InvalidAction, GameCannotStart) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast_game(game_id)
    return {
        "game_id": game_id,
        "game_state": game.to_dict(viewer_player_id=request.player_id if request else None),
    }


@app.post("/rooms")
async def create_room(request: CreateRoomRequest) -> dict:
    try:
        game_id, player_id, token, game = manager.create_room(
            request.player_name,
            GameConfig(
                num_bots=0,
                starting_stack=request.starting_stack,
                small_blind=request.small_blind,
                big_blind=request.big_blind,
                seed=request.seed,
                bot_skill=request.bot_skill,
            ),
        )
    except GameCannotStart as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "game_id": game_id,
        "player_id": player_id,
        "token": token,
        "game_state": game.to_dict(viewer_player_id=player_id),
    }


@app.post("/rooms/{game_id}/join")
async def join_room(game_id: str, request: JoinRoomRequest) -> dict:
    try:
        game_id = manager.resolve_game_id(game_id)
        player_id, token, game = manager.join_room(game_id, request.player_name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc)) from exc
    except InvalidAction as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast_game(game_id)
    return {
        "game_id": game_id,
        "player_id": player_id,
        "token": token,
        "game_state": game.to_dict(viewer_player_id=player_id),
    }


@app.post("/rooms/{game_id}/start")
async def start_room(game_id: str, request: StartRoomRequest) -> dict:
    try:
        game_id = manager.resolve_game_id(game_id)
        game = manager.start_room(game_id, request.player_id, request.token, request.bot_count)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=error_detail(exc)) from exc
    except (InvalidAction, GameCannotStart) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast_game(game_id)
    return {
        "game_id": game_id,
        "game_state": game.to_dict(viewer_player_id=request.player_id),
    }


@app.websocket("/games/{game_id}/ws")
async def game_ws(websocket: WebSocket, game_id: str, player_id: str, token: str) -> None:
    try:
        game_id = manager.resolve_game_id(game_id)
        manager.validate_player(game_id, player_id, token)
    except (KeyError, InvalidAction):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    socket = GameSocket(websocket=websocket, player_id=player_id, token=token)
    connections.setdefault(game_id, []).append(socket)
    await send_state(game_id, socket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connections[game_id] = [
            item for item in connections.get(game_id, []) if item.websocket is not websocket
        ]


async def send_state(game_id: str, socket: GameSocket) -> None:
    game = manager.get_game(game_id)
    await socket.websocket.send_json(
        {
            "game_id": game_id,
            "game_state": game.to_dict(viewer_player_id=socket.player_id),
        }
    )


async def broadcast_game(game_id: str) -> None:
    live: list[GameSocket] = []
    for socket in connections.get(game_id, []):
        try:
            await send_state(game_id, socket)
            live.append(socket)
        except Exception:
            pass
    connections[game_id] = live
