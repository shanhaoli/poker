# Local No-Limit Texas Hold'em

A local poker game: Python owns the rules, FastAPI exposes HTTP/WebSocket APIs, and a Vite + React + TypeScript UI displays state and sends human actions.

## Assumptions

- Single-browser games still create human player `p0` against local bots.
- Multiplayer rooms support several human players with lightweight per-player tokens. There is no account system; tokens only protect seats inside the in-memory room.
- No-Limit raise `amount` means the target total bet for the current betting street.
- Blinds are fixed for the session.
- Players with zero chips are out; there is no automatic rebuy.
- Folded players' chips remain in pots, but folded players are not eligible to win.
- The backend validates all actions and advances bots automatically until the next human player's turn or the hand ends.
- `LlmBotStrategy` is reserved as an interface for a future model-backed bot and is intentionally not implemented yet.
- `hero_odds` is a Monte Carlo estimate from the viewer player's visible information. It includes win/tie/lose, likely final hand categories, current made hand, and simple draw hints without revealing hidden hole cards.

## Structure

```text
backend/
  app/                 FastAPI app and in-memory game manager
  poker_engine/        UI-independent poker rules engine
  tests/               pytest coverage for core rules
frontend/
  src/                 Vite React browser UI
```

## Backend Setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If network access needs the proxy you mentioned:

```bash
export RPOXY=172.21.160.1:8546
export http_proxy=http://$RPOXY
export https_proxy=http://$RPOXY
python -m pip install -r requirements.txt
```

## Run Backend

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload
```

The API runs at `http://127.0.0.1:8000`.

If your local Python does not have `venv`/`pip`, `uv` also works:

```bash
cd backend
UV_CACHE_DIR=/home/suith/poker/.uv-cache uv run --with uvicorn --with fastapi uvicorn app.main:app --reload
```

If `8000` is occupied during development, stop the old server and restart on the same port:

```bash
lsof -tiTCP:8000 -sTCP:LISTEN | xargs -r kill
UV_CACHE_DIR=/home/suith/poker/.uv-cache uv run --offline --with uvicorn --with fastapi uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Useful endpoints:

- `POST /games` creates a game and starts the first hand.
- `GET /games/{game_id}` returns current `game_state`. Multiplayer clients pass `player_id` and `token` query params for viewer-specific cards/actions.
- `POST /games/{game_id}/actions` submits a human action.
- `POST /games/{game_id}/next-hand` starts the next hand after `hand_over`.
- `POST /rooms` creates a waiting multiplayer room and returns `{ game_id, player_id, token, game_state }`.
- `POST /rooms/{game_id}/join` joins a waiting room.
- `POST /rooms/{game_id}/start` starts the room and optionally fills empty seats with bots.
- `WS /games/{game_id}/ws?player_id=...&token=...` streams viewer-specific state updates.

`game_state` includes `events`, `recent_events`, `last_event_id`, and `players[].is_viewer`; the frontend uses player-scoped events for sequential action bubbles around the table.

Example action:

```json
{
  "player_id": "p0",
  "action": "call"
}
```

For raises:

```json
{
  "player_id": "p0",
  "action": "raise",
  "amount": 30
}
```

## Run Tests

```bash
cd backend
source .venv/bin/activate
pytest
```

With `uv`:

```bash
cd backend
UV_CACHE_DIR=/home/suith/poker/.uv-cache uv run --with pytest --with fastapi --with httpx pytest
```

The tests currently cover hand comparison, betting round advancement, fold/check/call/raise/all-in, side pot construction, and starting a new hand with eliminated players.

## Frontend Setup

```bash
cd frontend
npm install --registry http://mirrors.cloud.tencent.com/npm/
npm run dev
```

Open `http://127.0.0.1:5173`. Keep the FastAPI backend running at `http://127.0.0.1:8000`.

During normal development, keep the backend on `8000` and restart the old process instead of moving ports. If you intentionally run a different backend port:

```bash
VITE_API_BASE=http://127.0.0.1:8001 npm run dev
```

## Current Scope

This version favors correctness and separation while presenting a more game-like table: seats wrap around the board, human/bot actions appear as lightweight bubbles, the right panel contains betting controls with quick raise sizes, and settings/new-game options persist locally. Multiplayer is intentionally simple: create a room, share the game id, join with a nickname, then start with optional bot fill. The UI only renders `game_state` and sends actions; all state transitions, bot moves, dealing, betting validation, pots, side pots, showdown evaluation, card visibility, and odds estimation happen in Python.

## Bot Strategy

`RuleBasedBot` estimates hand strength, compares it with pot odds, considers position, and sizes value bets by pot size. It is still intentionally simple and deterministic enough for tests, but it now makes fewer automatic calls with weak hands and raises stronger hands more naturally.
