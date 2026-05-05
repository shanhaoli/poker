# Project Architecture

## Overview

The app is split into a rules-first Python backend and a state-rendering React frontend.

```text
Browser UI
  React + TypeScript
  renders viewer-specific game_state, stores local UI preferences, submits human actions

FastAPI app
  exposes local JSON/WebSocket endpoints and keeps games in memory

poker_engine
  owns cards, rules, betting, side pots, bots, odds, events, showdown
```

The frontend does not simulate poker. It renders the backend's current state and uses events for animation and action bubbles.

## Backend Layers

### API Layer

`backend/app/main.py` defines the local HTTP API:

- `POST /games`
- `GET /games/{game_id}`
- `POST /games/{game_id}/actions`
- `POST /games/{game_id}/next-hand`
- `POST /rooms`
- `POST /rooms/{game_id}/join`
- `POST /rooms/{game_id}/start`
- `WS /games/{game_id}/ws`
- `GET /health`

Requests are Pydantic models. Single-player responses return `{ game_id, game_state }`; room creation/join also return `player_id` and a seat `token`.

### Game Manager

`backend/app/manager.py` stores games in memory and runs bots after:

- game creation
- room start
- a human action
- starting the next hand

It also stores per-room player tokens. `run_bots()` loops until the next actor is human or the hand ends. This is why one API response may include several bot action events.

### Rules Engine

`backend/poker_engine/game.py` is the central state machine:

- starts hands and posts blinds
- validates legal actions
- applies fold/check/call/raise/all-in
- advances streets
- runs all-in boards to showdown
- builds and awards pots
- emits events
- serializes viewer-specific `game_state`

Important model enums and dataclasses live in `backend/poker_engine/models.py`.

### Supporting Modules

- `cards.py`: card representation and deck.
- `evaluator.py`: best 5-card hand evaluator.
- `pots.py`: side pot construction.
- `bots.py`: deterministic rule-based bot.
- `odds.py`: Monte Carlo equity, final hand probabilities, and related hero odds payload.

## Game State Contract

The frontend primarily consumes `game_state`.

High-value fields:

- `hand_id`, `street`, `to_act`
- `dealer`, `small_blind`, `big_blind`
- `current_bet`, `min_raise`, `pot`, `pots`
- `community_cards`
- `players`, including `players[].is_viewer`
- `available_actions`
- `hero_odds`
- `events`, `recent_events`, `last_event_id`
- `winners`, `game_over`

`players[].hand` hides non-viewer cards as `XX` unless visible by current rules. `available_actions` is non-empty only when it is the viewer player's turn.

## Multiplayer Model

Rooms are intentionally lightweight:

- `POST /rooms` creates a waiting game with one human seat and returns a token for that seat.
- `POST /rooms/{game_id}/join` adds another human while the game is still waiting.
- `POST /rooms/{game_id}/start` validates the caller token, optionally adds bot seats, starts the hand, and broadcasts the first state.
- `GET /games/{game_id}` and the WebSocket endpoint accept `player_id`/`token` so each browser only receives its own hole cards and available actions.

There is no account database yet. Tokens are stored only in the in-memory `GameManager`, so room state disappears when the backend process restarts.

## Events And UI Playback

The backend emits game events such as:

- `hand_started`
- `blind_posted`
- `player_action`
- `street_advanced`
- `showdown`
- `pot_awarded`
- `hand_over`

The frontend compares new event ids against `seenEventIds`, then plays player-scoped events as lightweight seat bubbles. This provides readable bot action sequencing while keeping the backend response model simple.

## Odds And Hand Insight

`hero_odds` is calculated from the viewer player's visible information only:

- win/tie/lose/equity
- sample count
- final hand-category probabilities
- current made hand when enough board cards exist
- simple draw hints such as flush draw and straight draw

These fields are presentation helpers. They must not leak hidden bot cards.

## Frontend Structure

`frontend/src/App.tsx` contains:

- API request helper
- domain TypeScript types matching `game_state`
- top-level app state
- game creation/action/next-hand calls
- room create/join/start calls and WebSocket state refresh
- table rendering
- player seats and event bubbles
- right-side controls and odds
- settings and new-game configuration
- local storage persistence

`frontend/src/styles.css` contains all layout and responsive styling. The current layout is:

- desktop: table on the left, action/odds controls on the right
- tablet: table above, controls below in columns
- mobile: single column with sticky action panel

## Data Flow

1. User creates a game or room.
2. FastAPI calls `GameManager.create_game()`.
3. Game starts a hand, emits setup events, then manager runs bots.
4. API returns full `game_state`.
5. React renders table, seats, actions, and odds.
6. User submits an action.
7. Backend validates and applies action, then runs bots.
8. API returns updated `game_state` with new events.
9. React highlights affected seats and updates visible state.

For rooms, each connected browser receives the same public table state but a different `players[].hand`, `players[].is_viewer`, `hero_odds`, and `available_actions`.

## Testing Strategy

Backend tests are the main correctness safety net:

- evaluator comparisons
- betting flow
- side pots
- odds estimates
- manager bot advancement
- API smoke coverage
- event emission and ordering

Frontend currently relies on TypeScript and Vite build verification. For future work, add Playwright coverage for create-game, action submission, settings modal, and responsive layout.

## Extension Points

Good next additions:

- Playwright UI tests.
- Better draw detection, including open-ended vs gutshot straight draws.
- More nuanced bot personalities.
- Optional event pagination or `since_event_id` API.
- Rebuy/tournament modes.
- Persistent game storage beyond process memory.
- Room list and reconnect flow that does not depend only on localStorage.
