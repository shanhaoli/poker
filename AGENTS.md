# Agent Guide

This repository is a local no-limit Texas Hold'em game. Python owns all rules and state transitions; React only renders `game_state` and submits human actions.

## Working Rules

- Keep backend poker rules UI-independent. Do not move game logic into React.
- Preserve the current API shape unless a change is intentional and covered by tests. Adding fields to `game_state` is preferred over removing or renaming existing fields.
- Use existing patterns before adding abstractions. The codebase is intentionally small.
- Do not commit build artifacts, virtualenvs, caches, or `node_modules`.
- The user wants dev servers reused, not port-churn. Restart on the same ports:
  - Backend: `http://127.0.0.1:8000`
  - Frontend: `http://127.0.0.1:5173`
- If a server is already running on those ports, stop/restart it rather than choosing a new port.

## Commands

Backend tests:

```bash
cd backend
UV_CACHE_DIR=/home/suith/poker/.uv-cache uv run --offline --with pytest --with fastapi --with httpx pytest
```

Frontend build:

```bash
cd frontend
npm run build
```

Run backend:

```bash
cd backend
UV_CACHE_DIR=/home/suith/poker/.uv-cache uv run --offline --with uvicorn --with fastapi uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run frontend:

```bash
cd frontend
VITE_API_BASE=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173
```

## Verification Expectations

- For backend/rules changes, run the backend pytest command.
- For frontend/type/layout changes, run `npm run build`.
- For API/UI integration changes, also smoke-test:
  - `curl -s http://127.0.0.1:8000/health`
  - Open `http://127.0.0.1:5173`
  - Create a game and submit at least one action.

## Important Invariants

- Single-player human id is `p0`; multiplayer rooms may have several human players (`p0`, `p1`, ...).
- Viewer-specific responses should use `player_id` + `token`; only the viewer should get `players[].is_viewer`, hole cards, `available_actions`, and `hero_odds` for their seat.
- `raise.amount` means the target total bet for the current street, not the incremental raise size.
- `GameManager.run_bots()` advances bots until the next actor is human or the hand is over.
- Opponent hole cards stay hidden until showdown/hand over, except folded/out players may show as currently implemented.
- `hero_odds` must not use hidden opponent cards.
- `events` are the source for action bubbles and playback; keep event ids monotonic within a game.
- `recent_events` is available for future UI/API slimming, but current UI may still read full `events`.

## File Map

- `backend/poker_engine/game.py`: game state machine, betting, dealing, events, showdown, hero odds payload.
- `backend/poker_engine/models.py`: shared domain dataclasses/enums.
- `backend/poker_engine/odds.py`: Monte Carlo equity and final hand-category probabilities.
- `backend/poker_engine/bots.py`: rule-based bot strategy.
- `backend/app/main.py`: FastAPI endpoints and CORS.
- `backend/app/manager.py`: in-memory game registry and automatic bot advancement.
- `frontend/src/App.tsx`: React app, API calls, table rendering, controls, settings, local UI state.
- `frontend/src/styles.css`: responsive table/control styling.
- `backend/tests/`: regression coverage for rules, pots, odds, manager, events, and API.
