import { useMemo, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8000";

type ActionName = "fold" | "check" | "call" | "raise" | "all_in";

type AvailableAction = {
  action: ActionName;
  amount?: number;
  min_amount?: number;
  max_amount?: number;
};

type Odds = {
  win: number;
  tie: number;
  lose: number;
  equity: number;
  samples: number;
  hand_probabilities?: Record<string, number>;
};

type Player = {
  id: string;
  name: string;
  is_human: boolean;
  stack: number;
  status: string;
  hand: string[];
  current_bet: number;
  total_bet: number;
  acted_this_round: boolean;
  hand_value: null | { name: string };
};

type Pot = {
  amount: number;
  eligible: number[];
  winners: number[];
};

type GameEvent = {
  id: number;
  hand_id: number;
  street: string;
  type: string;
  player_id: string | null;
  action: ActionName | null;
  amount: number | null;
  message: string;
  created_at_order: number;
};

type GameState = {
  hand_id: number;
  street: string;
  dealer: string | null;
  small_blind: string | null;
  big_blind: string | null;
  to_act: string | null;
  current_bet: number;
  min_raise: number;
  community_cards: string[];
  pot: number;
  pots: Pot[];
  winners: string[];
  hero_odds: Odds | null;
  players: Player[];
  available_actions: AvailableAction[];
  events: GameEvent[];
  last_event_id: number | null;
  game_over: boolean;
};

type GameResponse = {
  game_id: string;
  game_state: GameState;
};

type Settings = {
  animations: boolean;
  sound: boolean;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(body.detail ?? response.statusText);
  }
  return response.json();
}

export function App() {
  const [gameId, setGameId] = useState<string | null>(null);
  const [state, setState] = useState<GameState | null>(null);
  const [raiseAmount, setRaiseAmount] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [seenEventIds, setSeenEventIds] = useState<Set<number>>(new Set<number>());
  const [highlightedPlayerId, setHighlightedPlayerId] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settings, setSettings] = useState<Settings>({
    animations: true,
    sound: false
  });

  const raiseAction = useMemo(
    () => state?.available_actions.find((item) => item.action === "raise"),
    [state]
  );
  const hero = state?.players.find((player) => player.is_human) ?? null;
  const winnerNames = state?.winners.map((id) => nameFor(state, id)).join("、");

  function commitState(next: GameState, options: { announce?: boolean } = {}) {
    const nextRaise = next.available_actions.find((item) => item.action === "raise");
    const freshEvents = next.events.filter((event) => !seenEventIds.has(event.id));

    setState(next);
    setRaiseAmount(nextRaise?.min_amount?.toString() ?? "");
    setSeenEventIds(new Set(next.events.map((event) => event.id)));

    if (options.announce && freshEvents.length > 0) {
      const playerEvent = [...freshEvents].reverse().find((event) => event.player_id);
      if (settings.animations && playerEvent?.player_id) {
        setHighlightedPlayerId(playerEvent.player_id);
        window.setTimeout(() => setHighlightedPlayerId(null), 1200);
      }

      if (settings.sound) {
        playEventSound(freshEvents);
      }
    }
  }

  function updateSound(checked: boolean) {
    setSettings({ ...settings, sound: checked });
    if (checked) {
      playToneSequence([
        { frequency: 520, delay: 0 },
        { frequency: 700, delay: 0.08 }
      ]);
    }
  }

  async function createGame() {
    setError(null);
    setBusy(true);
    try {
      const data = await request<GameResponse>("/games", {
        method: "POST",
        body: JSON.stringify({ num_bots: 3, starting_stack: 1000, small_blind: 5, big_blind: 10 })
      });
      setGameId(data.game_id);
      commitState(data.game_state);
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建牌局失败");
    } finally {
      setBusy(false);
    }
  }

  async function sendAction(action: ActionName, amount?: number) {
    if (!gameId || busy) return;
    setError(null);
    setBusy(true);
    try {
      const data = await request<GameResponse>(`/games/${gameId}/actions`, {
        method: "POST",
        body: JSON.stringify({ player_id: "p0", action, amount })
      });
      commitState(data.game_state, { announce: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "操作失败");
    } finally {
      setBusy(false);
    }
  }

  async function nextHand() {
    if (!gameId || busy) return;
    setError(null);
    setBusy(true);
    try {
      const data = await request<GameResponse>(`/games/${gameId}/next-hand`, {
        method: "POST"
      });
      commitState(data.game_state, { announce: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "开始下一手失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">本地无限注德州扑克</p>
          <h1>牌桌控制台</h1>
        </div>
        <div className="header-actions">
          {gameId && <span className="game-id">牌局 {gameId.slice(0, 8)}</span>}
          <button className="icon-button" aria-label="打开设置" onClick={() => setSettingsOpen(true)}>
            ⚙
          </button>
          <button onClick={createGame} disabled={busy}>
            {state ? "新牌局" : "创建牌局"}
          </button>
        </div>
      </header>

      {error && <div className="error">{error}</div>}

      {!state && (
        <section className="empty-state">
          <div>
            <h2>准备开局</h2>
            <p>规则、机器人、边池、摊牌和胜率都由本地后端处理。</p>
          </div>
          <button onClick={createGame} disabled={busy}>
            {busy ? "创建中" : "创建牌局"}
          </button>
        </section>
      )}

      {state && (
        <div className="layout">
          <section className="table-section">
            <div className="table-felt">
              <div className="table-hud">
                <div className="table-status">
                  <span>当前状态</span>
                  <strong>{turnPrompt(state, busy)}</strong>
                </div>
                <div className="table-metrics">
                  <Metric label="底池" value={chips(state.pot)} />
                  <Metric label="当前下注" value={chips(state.current_bet)} />
                  <Metric label="最小加注" value={chips(state.min_raise)} />
                  <Metric label="第几手" value={String(state.hand_id)} />
                </div>
                <div className="table-roles">
                  <TableRole label="BTN" playerId={state.dealer} state={state} />
                  <TableRole label="SB" playerId={state.small_blind} state={state} />
                  <TableRole label="BB" playerId={state.big_blind} state={state} />
                </div>
              </div>

              <div className="board-panel">
                <div className="street-pill">{formatStreet(state.street)}</div>
                <div className="cards board-cards">
                  {Array.from({ length: 5 }).map((_, index) => (
                    <Card key={index} code={state.community_cards[index] ?? ""} />
                  ))}
                </div>
                <div className="pot-chip">
                  <span>主池</span>
                  <strong>{chips(state.pot)}</strong>
                </div>
              </div>

              <div className="players">
                {state.players.map((player) => (
                  <PlayerSeat
                    key={player.id}
                    player={player}
                    state={state}
                    highlighted={highlightedPlayerId === player.id}
                    isWinner={state.winners.includes(player.id)}
                    lastEvent={lastEventFor(state, player.id)}
                  />
                ))}
              </div>
            </div>
          </section>

          <aside className="control-panel">
            <section className="panel actions-panel">
              <div className="panel-heading">
                <h2>你的操作</h2>
                <span>{state.available_actions.length ? "轮到你" : "等待"}</span>
              </div>
              <ActionControls
                actions={state.available_actions}
                busy={busy}
                raiseAction={raiseAction}
                raiseAmount={raiseAmount}
                onRaiseAmountChange={setRaiseAmount}
                onAction={sendAction}
              />
              {state.street === "hand_over" && !state.game_over && (
                <button className="next-hand-button" onClick={nextHand} disabled={busy}>
                  下一手
                </button>
              )}
              {winnerNames && <div className="result">赢家：{winnerNames}</div>}
            </section>

            <section className="panel odds-panel">
              <div className="panel-heading">
                <h2>你的胜率</h2>
                <span>{state.hero_odds ? `${state.hero_odds.samples} 次采样` : "暂无"}</span>
              </div>
              <OddsPanel odds={state.hero_odds} />
              {hero?.hand_value && <div className="made-hand">成牌：{formatHand(hero.hand_value.name)}</div>}
            </section>
          </aside>
        </div>
      )}

      {settingsOpen && (
        <div className="settings-overlay" role="dialog" aria-modal="true" aria-label="设置">
          <section className="settings-modal">
            <div className="settings-header">
              <div>
                <p className="eyebrow">本地设置</p>
                <h2>设置</h2>
              </div>
              <button className="icon-button" aria-label="关闭设置" onClick={() => setSettingsOpen(false)}>
                ×
              </button>
            </div>
            <Toggle
              label="动画提示"
              checked={settings.animations}
              onChange={(checked) => setSettings({ ...settings, animations: checked })}
            />
            <Toggle label="音效" checked={settings.sound} onChange={updateSound} />
          </section>
        </div>
      )}
    </main>
  );
}

function ActionControls({
  actions,
  busy,
  raiseAction,
  raiseAmount,
  onRaiseAmountChange,
  onAction
}: {
  actions: AvailableAction[];
  busy: boolean;
  raiseAction: AvailableAction | undefined;
  raiseAmount: string;
  onRaiseAmountChange: (value: string) => void;
  onAction: (action: ActionName, amount?: number) => void;
}) {
  if (actions.length === 0) {
    return <div className="waiting-box">当前没有可用操作。</div>;
  }

  return (
    <div className="actions">
      {actions.map((item) => {
        if (item.action === "raise") return null;
        return (
          <button
            className={item.action === "fold" ? "danger" : item.action === "all_in" ? "warning" : ""}
            key={item.action}
            onClick={() => onAction(item.action)}
            disabled={busy}
          >
            {labelForAction(item)}
          </button>
        );
      })}
      {raiseAction && (
        <div className="raise-control">
          <label>
            <span>加注到</span>
            <input
              value={raiseAmount}
              min={raiseAction.min_amount}
              max={raiseAction.max_amount}
              type="number"
              onChange={(event: { target: { value: string } }) => onRaiseAmountChange(event.target.value)}
              disabled={busy}
            />
          </label>
          <button onClick={() => onAction("raise", Number(raiseAmount))} disabled={busy}>
            加注
          </button>
        </div>
      )}
    </div>
  );
}

function PlayerSeat({
  player,
  state,
  highlighted,
  isWinner,
  lastEvent
}: {
  key?: unknown;
  player: Player;
  state: GameState;
  highlighted: boolean;
  isWinner: boolean;
  lastEvent: GameEvent | undefined;
}) {
  const badges = [
    state.dealer === player.id ? "BTN" : "",
    state.small_blind === player.id ? "SB" : "",
    state.big_blind === player.id ? "BB" : ""
  ].filter(Boolean);
  const className = [
    "player",
    player.id === state.to_act ? "active" : "",
    player.acted_this_round ? "acted" : "",
    highlighted ? "highlighted" : "",
    isWinner ? "winner" : "",
    player.status
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <article className={className}>
      <div className="player-title">
        <div>
          <strong>{displayName(player)}</strong>
          <span>{player.is_human ? "Hero" : "Bot"}</span>
        </div>
        <div className={`status ${player.status}`}>{formatStatus(player.status)}</div>
      </div>
      <div className="seat-badges">
        {badges.map((badge) => (
          <span key={badge}>{badge}</span>
        ))}
      </div>
      {lastEvent && <p className="seat-event">{compactEvent(lastEvent, state)}</p>}
      <div className="cards small">
        {player.hand.map((card, index) => (
          <Card key={`${player.id}-${index}`} code={card} />
        ))}
      </div>
      <dl>
        <Metric label="筹码" value={chips(player.stack)} />
        <Metric label="本轮下注" value={chips(player.current_bet)} />
        <Metric label="总投入" value={chips(player.total_bet)} />
        <Metric label="行动" value={player.acted_this_round ? "已行动" : "待行动"} />
      </dl>
      {player.hand_value && <p className="made-hand">{formatHand(player.hand_value.name)}</p>}
    </article>
  );
}

function OddsPanel({ odds }: { odds: Odds | null }) {
  if (!odds) {
    return <div className="odds-empty">你的手牌发出后显示。</div>;
  }
  return (
    <div className="odds">
      <div className="equity-number">
        <span>胜率权益</span>
        <strong>{percent(odds.equity)}</strong>
      </div>
      <div className="odds-bar" aria-label="胜率分布">
        <span className="win" style={{ width: percent(odds.win) }} />
        <span className="tie" style={{ width: percent(odds.tie) }} />
        <span className="lose" style={{ width: percent(odds.lose) }} />
      </div>
      <div className="odds-legend">
        <span>胜 {percent(odds.win)}</span>
        <span>平 {percent(odds.tie)}</span>
        <span>负 {percent(odds.lose)}</span>
      </div>
      <HandProbabilityList probabilities={odds.hand_probabilities ?? {}} />
    </div>
  );
}

function HandProbabilityList({ probabilities }: { probabilities: Record<string, number> }) {
  const likelyHands = Object.entries(probabilities)
    .filter(([, value]) => value >= 0.08)
    .sort((first, second) => second[1] - first[1])
    .slice(0, 4);

  if (likelyHands.length === 0) {
    return null;
  }

  return (
    <div className="hand-probabilities">
      <div className="subheading">较可能的最终牌型</div>
      {likelyHands.map(([name, value]) => (
        <div className="hand-probability" key={name}>
          <span>{formatHandName(name)}</span>
          <strong>{percent(value)}</strong>
        </div>
      ))}
    </div>
  );
}

function Toggle({
  label,
  checked,
  onChange
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="toggle">
      <span>{label}</span>
      <input
        type="checkbox"
        checked={checked}
        onChange={(event: { target: { checked: boolean } }) => onChange(event.target.checked)}
      />
    </label>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function TableRole({ label, playerId, state }: { label: string; playerId: string | null; state: GameState }) {
  return (
    <div className="table-role">
      <span>{label}</span>
      <strong>{playerId ? nameFor(state, playerId) : "-"}</strong>
    </div>
  );
}

function nameFor(state: GameState, playerId: string) {
  const player = state.players.find((item) => item.id === playerId);
  return player ? displayName(player) : playerId;
}

function displayName(player: Player) {
  return player.is_human ? "你" : player.name;
}

function labelForAction(action: AvailableAction) {
  if (action.action === "all_in") return `全下 ${chips(action.amount ?? 0)}`;
  if (action.action === "call") return `跟注 ${chips(action.amount ?? 0)}`;
  if (action.action === "check") return "过牌";
  if (action.action === "fold") return "弃牌";
  return action.action;
}

function Card({ code }: { code: string; key?: unknown }) {
  if (!code) return <span className="card empty" />;
  if (code === "XX") return <span className="card hidden">?</span>;
  const rank = code[0];
  const suit = code[1];
  const red = suit === "h" || suit === "d";
  return (
    <span className={`card ${red ? "red" : ""}`}>
      <b>{rank}</b>
      <small>{suitSymbol(suit)}</small>
    </span>
  );
}

function suitSymbol(suit: string) {
  return { c: "♣", d: "♦", h: "♥", s: "♠" }[suit] ?? suit;
}

function turnPrompt(state: GameState, busy: boolean) {
  if (busy) return "正在处理行动";
  if (state.street === "hand_over") return state.winners.length ? "本手牌结束" : "等待下一手";
  if (state.available_actions.length > 0) return "轮到你行动";
  if (state.to_act) return `${nameFor(state, state.to_act)} 行动中`;
  return "等待牌局推进";
}

function lastEventFor(state: GameState, playerId: string) {
  return [...state.events].reverse().find((event) => event.player_id === playerId);
}

function compactEvent(event: GameEvent, state: GameState) {
  if (event.action) return `${actionText(event.action)}${event.amount ? ` ${chips(event.amount)}` : ""}`;
  if (event.type === "blind_posted") return `盲注 ${chips(event.amount ?? 0)}`;
  if (event.type === "pot_awarded") return "赢得底池";
  return eventTitle(event, state);
}

function eventTitle(event: GameEvent, state: GameState) {
  if (event.player_id) return nameFor(state, event.player_id);
  if (event.type === "street_advanced") return formatStreet(event.street);
  if (event.type === "hand_started") return "新手牌";
  if (event.type === "showdown") return "摊牌";
  if (event.type === "hand_over") return "结束";
  return "牌局";
}

function actionText(action: ActionName) {
  return {
    fold: "弃牌",
    check: "过牌",
    call: "跟注",
    raise: "加注到",
    all_in: "全下"
  }[action];
}

function playEventSound(events: GameEvent[]) {
  const last = events[events.length - 1];
  if (!last) return;
  if (last.type === "pot_awarded" || last.type === "hand_over") {
    playToneSequence([
      { frequency: 440, delay: 0 },
      { frequency: 660, delay: 0.09 },
      { frequency: 880, delay: 0.18 }
    ]);
    return;
  }
  if (last.action === "raise" || last.action === "all_in") {
    playToneSequence([
      { frequency: 360, delay: 0 },
      { frequency: 560, delay: 0.08 }
    ]);
    return;
  }
  playToneSequence([{ frequency: 520, delay: 0 }]);
}

function playToneSequence(notes: { frequency: number; delay: number }[]) {
  const AudioContextClass = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextClass) return;

  const context = new AudioContextClass();
  const startedAt = context.currentTime;

  notes.forEach((note) => {
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    const start = startedAt + note.delay;
    const stop = start + 0.08;

    oscillator.type = "sine";
    oscillator.frequency.setValueAtTime(note.frequency, start);
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(0.07, start + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, stop);
    oscillator.connect(gain);
    gain.connect(context.destination);
    oscillator.start(start);
    oscillator.stop(stop);
  });

  window.setTimeout(() => {
    context.close().catch(() => undefined);
  }, 500);
}

function chips(value: number) {
  return value.toLocaleString();
}

function percent(value: number) {
  return `${Math.round(value * 100)}%`;
}

function formatStreet(street: string) {
  return (
    {
      waiting: "等待",
      pre_flop: "翻牌前",
      flop: "翻牌",
      turn: "转牌",
      river: "河牌",
      showdown: "摊牌",
      hand_over: "本手结束"
    }[street] ?? street
  );
}

function formatStatus(status: string) {
  return (
    {
      active: "在局",
      folded: "弃牌",
      all_in: "全下",
      out: "出局"
    }[status] ?? status
  );
}

function formatHand(name: string) {
  return formatHandName(name);
}

function formatHandName(name: string) {
  const translated = {
    straight_flush: "同花顺",
    four_of_a_kind: "四条",
    full_house: "葫芦",
    flush: "同花",
    straight: "顺子",
    three_of_a_kind: "三条",
    two_pair: "两对",
    pair: "一对",
    high_card: "高牌"
  }[name];
  if (translated) return translated;
  return name
    .split("_")
    .map((part) => part[0].toUpperCase() + part.slice(1))
    .join(" ");
}
