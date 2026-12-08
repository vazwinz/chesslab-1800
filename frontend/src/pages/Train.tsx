import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import AnalysisBoard from "../components/AnalysisBoard";
import Board, { Badge, Hesitation } from "../components/Board";
import Explain from "../components/Explain";
import Help from "../components/Help";
import { AlertToday } from "../components/AlertCard";
import { Empty, ErrorNote, PageHeader, SanText, Spinner } from "../components/ui";
import { nextStep, stepFor, useRoutine } from "../lib/routine";
import { api } from "../lib/api";
import { tryMove, walk } from "../lib/chess";
import { clock, num } from "../lib/format";
import { LOOP_PHASE, MODE_LABEL, SESSION_KINDS, TRAIN_MODES as MODES, useMeta } from "../lib/meta";
import { usePrefs } from "../lib/prefs";
import { moveSound, play } from "../lib/sound";
import { Exercise, useTrain } from "../lib/trainStore";


export default function Train() {
  const st = useTrain();
  const [params, setParams] = useSearchParams();
  const [err, setErr] = useState<string | null>(null);
  const [puzzleCount, setPuzzleCount] = useState<number | null>(null);
  const [loop, setLoop] = useState<any>(null);
  const [theme, setTheme] = useState("forks");
  const meta = useMeta();
  const nav = useNavigate();

  useEffect(() => {
    api.get("/api/puzzles/stats").then((s) => setPuzzleCount(s.count)).catch(() => {});
    api.get("/api/cognitive/loop").then(setLoop).catch(() => {});
  }, []);

  const start = useCallback(async (kind: string, themeKey?: string) => {
    setErr(null);
    try {
      const s = await api.post("/api/sessions", { kind, theme: kind === "theme" || kind === "own_openings" ? themeKey : undefined });
      useTrain.getState().set({ session: { id: s.id, kind, theme: s.theme }, ex: null, result: null, ribbon: [], fen: "" });
    } catch (e: any) {
      setErr(e.message);
    }
  }, []);

  // "?modo=loop" from another screen: start that mode, or switch to it if another session is open
  // ("?modo=own_openings&abertura=<id>": the positions of one of your openings)
  useEffect(() => {
    const m = params.get("modo");
    if (!m || puzzleCount == null) return;
    const opening = m === "own_openings" ? params.get("abertura") ?? undefined : undefined;
    setParams({}, { replace: true });
    if (st.session?.kind === m && (m !== "own_openings" || (st.session.theme ?? undefined) === opening)) return;
    if (!puzzleCount && !NO_PUZZLES_NEEDED.includes(m)) return;
    void (async () => {
      if (st.session) {
        await api.post(`/api/sessions/${st.session.id}/end`).catch(() => {});
        useTrain.getState().reset();
      }
      await start(m, opening);
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params, puzzleCount]);

  if (st.session) return <Session />;

  const phase = loop?.phase;
  return (
    <div>
      <PageHeader title="Treinar" help="loop"
        purpose="Escolha um modo. Se não souber qual, use o treino em ciclo: ele mede você, acha o seu erro mais recorrente e treina exatamente isso." />
      {err && <div className="mb-4"><ErrorNote>{err}</ErrorNote></div>}
      {puzzleCount === 0 && (
        <div className="mb-6">
          <Empty title="Ainda não há puzzles no banco"
            action={<button className="btn-primary" onClick={() => nav("/configuracoes")}>Baixar puzzles do Lichess</button>}>
            O download leva alguns minutos. Dá para treinar com os seus erros de partida enquanto isso.
          </Empty>
        </div>
      )}
      <section className="panel mb-8 flex flex-wrap items-center gap-x-8 gap-y-4 p-5 sm:p-6">
        <div className="min-w-[16rem] flex-1">
          <h2 className="text-xl">Treino em ciclo</h2>
          <p className="mt-1 max-w-prose text-muted">Medir, diagnosticar, praticar o seu erro mais comum e medir de novo. O ciclo guarda o progresso entre os dias.</p>
          {loop && (
            <p className="mt-2 text-sm">
              Fase atual: <b>{LOOP_PHASE[phase] ?? phase}</b>
              {phase === "measure" && ` (${loop.baseline.attempts ?? 0} de ${loop.baseline.needed} puzzles de medição)`}
              {phase === "practice" && loop.assignment && ` — ${meta.intervention(loop.assignment.intervention)} para ${meta.dna(loop.assignment.category)}: ${loop.assignment.done} de ${loop.assignment.target}`}
              {phase === "reassess" && ` (${loop.reassessment.done ?? 0} de ${loop.reassessment.needed})`}
            </p>
          )}
        </div>
        <button className="btn-primary px-6" onClick={() => start("loop")} disabled={!puzzleCount}>
          {phase && phase !== "measure" ? "Continuar o ciclo" : "Começar o ciclo"}
        </button>
      </section>

      <h2 className="mb-3">Outros modos</h2>
      <ul className="divide-y divide-rule border-y border-rule">
        {MODES.map((m) => (
          <li key={m.kind} className="flex flex-wrap items-center gap-3 py-4">
            <div className="min-w-[14rem] flex-1">
              <div className="flex items-center gap-2 font-bold">{SESSION_KINDS[m.kind]}{m.help && <Help id={m.help} />}</div>
              <p className="max-w-prose text-sm text-muted">{m.when}</p>
            </div>
            {m.kind === "theme" && (
              <select className="input w-auto" value={theme} onChange={(e) => setTheme(e.target.value)} aria-label="Tema">
                {Object.entries(meta.categories).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            )}
            <button className="btn" onClick={() => start(m.kind, m.kind === "theme" ? theme : undefined)}
              disabled={!puzzleCount && !NO_PUZZLES_NEEDED.includes(m.kind)}>Começar</button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Modes made of positions from your own games: they work before any puzzle is downloaded. */
const NO_PUZZLES_NEEDED = ["own_mistakes", "own_openings"];

/* ------------------------------------------------------------------ the session */
/** Milliseconds since the exercise was shown. The clock starts after the opponent's move has been
 *  played on the board, so an answer given before that counts as 0, never as a negative time
 *  (which the server refuses). */
const sinceServed = (servedAt: number) => Math.max(0, Math.round(Date.now() - servedAt));

function Session() {
  const st = useTrain();
  const { session, ex, fen, lastMove, result, servedAt, ribbon } = st;
  const { prefs } = usePrefs();
  const meta = useMeta();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());
  const [badges, setBadges] = useState<Badge[]>([]);
  const [line, setLine] = useState("");
  const [cands, setCands] = useState("");
  const [view, setView] = useState<"play" | "analysis">("play");
  const [step, setStep] = useState<number | null>(null); // solution viewer
  const [explain, setExplain] = useState(false);
  const [preview, setPreview] = useState<{ fen: string; lastMove: [string, string] | null } | null>(null);
  // game positions: which card's line the board replays (the game move, the move tried now, the best)
  const [lineKind, setLineKind] = useState<Role>("best");
  // "Seus erros de partida": the day's session is over and the old pool comes next
  const [dayDone, setDayDone] = useState<{ newGames: number; ok: number; total: number; noMore?: boolean } | null>(null);
  // "Minhas aberturas": every position was served once (the server's closing words)
  const [openingsDone, setOpeningsDone] = useState<string | null>(null);
  const hadMoments = useRef(false);
  const hes = useRef<Hesitation>({ selection_changes: 0, cancelled_drags: 0, piece_selections: 0 });
  const seq = useRef(0);
  const set = st.set;
  const { routine, reload: reloadRoutine } = useRoutine();

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(t);
  }, []);

  const next = useCallback(async () => {
    if (!session || busy) return;
    const my = ++seq.current;
    setBusy(true);
    setErr(null);
    setBadges([]);
    setLine("");
    setCands("");
    setStep(null);
    setExplain(false);
    setPreview(null);
    setView("play");
    setLineKind("best");
    try {
      const e: Exercise = await api.post(`/api/sessions/${session.id}/next`);
      if (my !== seq.current) return;
      if (session.kind === "own_mistakes") {
        if (e.moment) hadMoments.current = true;
        else if (hadMoments.current) {
          hadMoments.current = false;
          const r = await api.get<any>("/api/review/today").catch(() => null);
          const total = r?.total ?? 0;
          const ok = useTrain.getState().ribbon.slice(-total).filter((x) => x === "ok").length;
          setDayDone({ newGames: r?.new_games ?? 0, ok, total });
        }
      }
      hes.current = { selection_changes: 0, cancelled_drags: 0, piece_selections: 0 };
      if (e.opponent_move) {
        set({ ex: e, result: null, fen: e.initial_fen, lastMove: null, servedAt: Date.now() + 10_000, candsDone: false });
        window.setTimeout(() => {
          if (my !== seq.current) return;
          const r = tryMove(e.initial_fen, e.opponent_move!);
          moveSound(r?.move);
          set({ fen: e.fen, lastMove: [e.opponent_move!.slice(0, 2), e.opponent_move!.slice(2, 4)],
            servedAt: Date.now() + prefs.animation_ms });
        }, 280);
      } else {
        play("start");
        set({ ex: e, result: null, fen: e.fen, lastMove: null, servedAt: Date.now(), candsDone: false });
      }
    } catch (e: any) {
      if (my === seq.current) {
        set({ ex: null });
        if (session.kind === "own_mistakes" && hadMoments.current) {
          // the day's session is over and no old mistake is left: its end card, not an error
          hadMoments.current = false;
          const r = await api.get<any>("/api/review/today").catch(() => null);
          const total = r?.total ?? 0;
          const ok = useTrain.getState().ribbon.slice(-total).filter((x) => x === "ok").length;
          setDayDone({ newGames: r?.new_games ?? 0, ok, total, noMore: true });
        } else if (session.kind === "own_openings" && e.status === 409) setOpeningsDone(e.message);
        else setErr(e.message);
      }
    } finally {
      if (my === seq.current) setBusy(false);
    }
  }, [session, busy, set, prefs.animation_ms]);

  useEffect(() => {
    if (session && !ex && !err) void next();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.id]);

  const elapsed = ex && !result ? Math.max(0, now - servedAt) : 0;
  const locked = !!ex?.min_think_ms && !result && elapsed < ex.min_think_ms;
  const remaining = ex?.time_limit_ms && !result ? ex.time_limit_ms - elapsed : null;

  const finish = useCallback((r: any, square?: string) => {
    set({ result: r, ribbon: [...useTrain.getState().ribbon, r.correct ? "ok" : r.timed_out ? "time" : "bad"] });
    if (square) setBadges([{ square, kind: r.correct ? "good" : "bad" }]);
    play(r.correct ? "correct" : "wrong");
    void reloadRoutine();
    if (r.correct && prefs.auto_next) window.setTimeout(() => void nextRef.current(), 1100);
  }, [set, prefs.auto_next, reloadRoutine]);
  const nextRef = useRef(next);
  nextRef.current = next;

  const giveUp = useCallback(async (timedOut = false) => {
    if (!ex || result || busy) return;
    setBusy(true);
    try {
      const r = await api.post(`/api/attempts/${ex.attempt_id}/give-up`, { timed_out: timedOut,
        elapsed_ms: sinceServed(servedAt), hesitation: hes.current });
      finish(r);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }, [ex, result, busy, servedAt, finish]);

  useEffect(() => {
    if (remaining != null && remaining <= 0 && !busy) void giveUp(true);
  }, [remaining, busy, giveUp]);

  function onMove(uci: string) {
    if (!ex || result || busy || locked || (ex.candidates && !st.candsDone) || ex.blind) return false;
    const r = tryMove(fen, uci);
    if (!r) return false;
    moveSound(r.move);
    const before = fen;
    set({ fen: r.fen, lastMove: [uci.slice(0, 2), uci.slice(2, 4)] });
    void send(uci, before);
    return true;
  }

  async function send(uci: string, before: string) {
    if (!ex) return;
    setBusy(true);
    try {
      const r = await api.post(`/api/attempts/${ex.attempt_id}/move`, {
        uci, elapsed_ms: sinceServed(servedAt), hesitation: hes.current });
      if (r.locked) {
        set({ fen: before });
        setErr(`Pense primeiro: o tabuleiro libera em ${Math.ceil(r.remaining_ms / 1000)} s.`);
        return;
      }
      if (r.legal === false) {
        set({ fen: before });
        return;
      }
      if (!r.finished) {
        setBadges([{ square: uci.slice(2, 4), kind: "good" }]);
        window.setTimeout(() => {
          const rr = tryMove(useTrain.getState().fen, r.reply);
          moveSound(rr?.move);
          set({ fen: r.fen, lastMove: [r.reply.slice(0, 2), r.reply.slice(2, 4)] });
          setBadges([]);
        }, 320);
      } else finish(r, uci.slice(2, 4));
    } catch (e: any) {
      set({ fen: before });
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitLine() {
    if (!ex) return;
    setBusy(true);
    try {
      const moves = line.replace(/\d+\.(\.\.)?/g, " ").split(/[\s,]+/).filter(Boolean);
      const t = sinceServed(servedAt);
      finish(await api.post(`/api/attempts/${ex.attempt_id}/line`, { moves, elapsed_ms: t, first_move_ms: t, hesitation: hes.current }));
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitCands() {
    if (!ex) return;
    try {
      await api.post(`/api/attempts/${ex.attempt_id}/candidates`, { moves: cands.split(/[\s,]+/).filter(Boolean) });
      set({ candsDone: true });
      setErr(null);
    } catch (e: any) {
      setErr(e.message);
    }
  }

  async function end() {
    if (session) await api.post(`/api/sessions/${session.id}/end`).catch(() => {});
    st.reset();
  }

  // solution viewer: a puzzle's solution, or on a game position the line of the card picked
  const cards: MoveCard[] = result?.fen_before ? (result.moves ?? []) : [];
  const lineStart: string | undefined = result?.fen_before ?? result?.start_fen;
  const walks = useMemo(() => {
    const out: Partial<Record<Role, ReturnType<typeof walk>>> = {};
    if (result?.fen_before) for (const c of (result.moves ?? []) as MoveCard[]) out[c.role] = walk(result.fen_before, c.line_uci ?? []);
    return out;
  }, [result]);
  const puzzleLine = useMemo(() => (!result?.fen_before && result?.start_fen && result?.solution_uci?.length
    ? walk(result.start_fen, result.solution_uci) : []), [result]);
  const solution = result?.fen_before ? (walks[lineKind] ?? []) : puzzleLine;
  const showStep = (i: number | null) => {
    setPreview(null);
    if (i == null || !solution.length) return setStep(null);
    const k = Math.max(-1, Math.min(solution.length - 1, i));
    if (k >= 0 && (step == null || k > step)) moveSound({ san: solution[k].san, flags: solution[k].flags });
    setStep(k);
  };
  const shown = preview ?? (step != null && result
    ? step < 0 ? { fen: lineStart!, lastMove: null } : { fen: solution[step].fen, lastMove: solution[step].lastMove }
    : null);
  const showStepRef = useRef(showStep);
  showStepRef.current = showStep;
  // a move in another card's line: that card becomes the one the board and ← → follow
  const pick = (role: Role, i: number) => {
    if (role === lineKind) return showStep(i);
    const w = walks[role] ?? [];
    setPreview(null);
    setLineKind(role);
    if (w[i]) moveSound({ san: w[i].san, flags: w[i].flags });
    setStep(w[i] ? i : null);
  };
  // a wrong answer on a game position: the board plays the move you just tried (or, when you gave
  // up or repeated it, the game move) and the reply that punishes it
  useEffect(() => {
    if (!result?.fen_before) return;
    const moves = (result.moves ?? []) as MoveCard[];
    const lead = moves.find((c) => c.role === "attempt") ?? moves.find((c) => c.role === "game");
    if (!result.correct && lead && (lead.line_uci?.length ?? 0) >= 2) {
      setLineKind(lead.role);
      const t1 = window.setTimeout(() => showStepRef.current(0), 450);
      const t2 = window.setTimeout(() => showStepRef.current(1), 1400);
      return () => { window.clearTimeout(t1); window.clearTimeout(t2); };
    }
    setLineKind("best");
  }, [result]);

  // keyboard: Enter/Espaço próximo · E explicar · A analisar · ← → solução · Esc voltar
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest("input, textarea, select, [role=dialog]")) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return; // Ctrl+A selects text, it doesn't open the analysis
      if (view === "analysis") {
        if (e.key === "Escape") setView("play");
        return;
      }
      if (!result) return;
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); void next(); }
      if (e.key === "e" || e.key === "E") setExplain(true);
      if (e.key === "a" || e.key === "A") setView("analysis");
      if (e.key === "ArrowRight") { e.preventDefault(); showStep(step == null ? 0 : step + 1); }
      if (e.key === "ArrowLeft") { e.preventDefault(); showStep(step == null ? -1 : step - 1); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!session) return null;
  const sessionTitle = SESSION_KINDS[session.kind] ?? session.kind;
  const rStep = stepFor(routine, session.kind);
  const rNext = nextStep(routine);

  if (view === "analysis" && result) {
    const played: string[] = [];
    return (
      <div>
        <AnalysisBoard startFen={result.start_fen ?? ex?.fen ?? fen} initialMoves={played} orientation={ex?.solver_color}
          header={<>
            <button className="btn" onClick={() => setView("play")}>Voltar ao puzzle</button>
            <button className="btn-primary" onClick={() => void next()}>Próximo puzzle</button>
            <span className="text-sm text-muted">Analisando a posição do puzzle. Mexa as peças à vontade: nada aqui conta no seu rating.</span>
          </>} />
      </div>
    );
  }

  const ratingDelta = result?.rating ? result.rating.after - result.rating.before : 0;
  // the exercises that hold the pieces on purpose say so on the board, instead of just not moving
  const lockNote = !ex || result || shown ? null
    : locked ? `Pense primeiro: xeques, capturas e ameaças. Libera em ${Math.ceil(((ex.min_think_ms ?? 0) - elapsed) / 1000)} s`
    : ex.candidates && !st.candsDone ? "Antes de mexer: escreva até 3 lances candidatos e confirme."
    : ex.blind ? "Cálculo às cegas: as peças não mexem. Escreva a linha inteira e envie."
    : null;
  const severityTone = result ? (result.correct ? "text-good" : "text-bad") : "";
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(300px,400px)]">
      {/* the board stays in view while the result and the explanation scroll past it */}
      <div className="min-w-0 lg:sticky lg:top-6 lg:self-start">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h1 className="text-xl">{sessionTitle}</h1>
          {ex?.loop_phase && <span className="chip border-pen/40 text-pen">ciclo: {LOOP_PHASE[ex.loop_phase] ?? ex.loop_phase}</span>}
          {ex && ex.mode !== "standard" && ex.mode !== "daily_review" && <span className="chip">{MODE_LABEL[ex.mode] ?? ex.mode}</span>}
          {ex?.moment && (
            <span className="chip border-pen/40 text-pen">momento {ex.moment.index} de {ex.moment.total}{ex.moment.source === "return" ? " · revisão" : ""}</span>
          )}
          {ex?.pressure_level && <span className="chip">nível {ex.pressure_level}</span>}
          {ex?.concept && <span className="chip">{meta.theme(ex.concept)}</span>}
          {rStep && (
            <span className={`chip ${rStep.completed ? "border-good/50 text-good" : "border-pen/40 text-pen"}`}>
              rotina: {Math.min(rStep.done, rStep.target)}/{rStep.target}{rStep.completed ? " ✓" : ""}
            </span>
          )}
          <button className="btn-quiet btn-sm ml-auto" onClick={end}>Encerrar sessão</button>
        </div>
        <div className="relative">
          {fen ? (
            <Board fen={shown?.fen ?? fen} orientation={ex?.solver_color ?? "white"} onMove={onMove}
              interactive={!!ex && !result && !busy && !locked && !(ex.candidates && !st.candsDone) && !ex.blind && !shown && !dayDone}
              lastMove={shown ? shown.lastMove : lastMove} badges={shown ? [] : badges}
              onHesitation={(h) => (hes.current = h)} reserve={170} id="train" />
          ) : (
            <div className="flex aspect-square max-h-[70vh] w-full items-center justify-center rounded-md border border-rule">
              {err ? <span className="max-w-xs text-center text-muted">{err}</span> : <Spinner label="Carregando o puzzle…" />}
            </div>
          )}
        </div>
        {/* under the board, not over it: these exercises are about looking at the whole position */}
        {lockNote && <p className="mt-2 rounded-lg bg-ink/85 px-4 py-2 text-center text-sm font-bold text-paper">{lockNote}</p>}
        {ribbon.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-1" aria-label={`Resultados da sessão: ${ribbon.filter((r) => r === "ok").length} de ${ribbon.length}`}>
            {ribbon.slice(-40).map((r, i) => (
              <span key={i} title={r === "ok" ? "acerto" : r === "time" ? "tempo esgotado" : "erro"}
                className={`ribbon-in h-3.5 w-3.5 rounded-[3px] ${r === "ok" ? "bg-good" : r === "time" ? "border-2 border-warn" : "border-2 border-bad"}`} />
            ))}
            <span className="tnum ml-2 text-sm text-muted">{ribbon.filter((r) => r === "ok").length}/{ribbon.length}</span>
          </div>
        )}
      </div>

      <aside className="min-w-0 space-y-5">
        {err && <ErrorNote>{err}{!ex && <button className="link ml-2" onClick={() => void next()}>Tentar de novo</button>}</ErrorNote>}
        {openingsDone && (
          <div className="space-y-3 rounded-lg border border-good/40 bg-good/10 p-4">
            <p className="text-lg font-bold text-good">Posições feitas ✓</p>
            {ribbon.length > 0 && <p className="text-sm">{ribbon.filter((r) => r === "ok").length} de {ribbon.length} certos.</p>}
            <p className="text-sm">{openingsDone}</p>
            <div className="flex flex-wrap gap-2">
              <Link className="btn-primary" to="/aberturas" onClick={() => void end()}>Voltar às aberturas</Link>
              <button className="btn-quiet" onClick={end}>Encerrar</button>
            </div>
          </div>
        )}
        {dayDone && (
          <div className="space-y-3 rounded-lg border border-good/40 bg-good/10 p-4">
            <p className="text-lg font-bold text-good">Sessão do dia feita ✓</p>
            <p className="text-sm">{dayDone.ok} de {dayDone.total} certos. O que você errou volta amanhã; o que acertou, em alguns dias.</p>
            <AlertToday />
            <div className="flex flex-wrap gap-2">
              {dayDone.newGames > 0 && (
                <button className="btn-primary" onClick={async () => {
                  await api.post("/api/review/today/more").catch(() => {});
                  setDayDone(null);
                  void next();
                }}>Revisar {dayDone.newGames === 1 ? "a partida nova" : `as ${dayDone.newGames} partidas novas`}</button>
              )}
              {!dayDone.noMore && (
                <button className={dayDone.newGames > 0 ? "btn" : "btn-primary"} onClick={() => setDayDone(null)}>Continuar com erros antigos</button>
              )}
              <button className={dayDone.noMore && !dayDone.newGames ? "btn-primary" : "btn-quiet"} onClick={end}>Encerrar</button>
            </div>
          </div>
        )}
        {ex && !result && !dayDone && (
          <div className="space-y-4">
            <div>
              <p className="text-lg font-bold">{ex.solver_color === "white" ? "Brancas jogam" : "Pretas jogam"}</p>
              {ex.context && (
                <p className="text-sm text-muted">{ex.context.opening && <>{ex.context.opening} · </>}vs. {ex.context.opponent ?? "?"} · lance {ex.context.move_number}
                  {ex.context.clock_s != null && <> · você tinha {clock(ex.context.clock_s * 1000)}</>}
                  {(ex.context.times ?? 0) > 1 && <> · você errou aqui em {ex.context.times} partidas</>}</p>
              )}
              {ex.prompt ? <p className="text-muted">{ex.prompt}</p> : (
                <p className="text-muted">
                  {ex.opponent_san && <>O adversário jogou <b className="text-ink"><SanText san={ex.opponent_san} /></b>. </>}
                  Ache a melhor continuação ({ex.solution_len === 1 ? "1 lance" : `${ex.solution_len} lances seus`}).
                </p>
              )}
            </div>
            <div className="flex items-end gap-8">
              <div><div className="text-sm text-muted">Tempo</div><div className="stat">{clock(elapsed)}</div></div>
              {remaining != null && (
                <div><div className="text-sm text-muted">Relógio</div><div className={`stat ${remaining < 10000 ? "text-bad" : ""}`}>{clock(remaining)}</div></div>
              )}
              {ex.rating && ex.mode !== "assessment" && <div><div className="text-sm text-muted">Puzzle</div><div className="stat text-muted">{ex.rating}</div></div>}
            </div>
            {ex.candidates && !st.candsDone && (
              <div className="space-y-2">
                <label className="label flex items-center gap-2">Seus lances candidatos (até 3) <Help id="candidates" /></label>
                <input className="input" placeholder="ex.: Cxf7 Dh5 Td1  (ou Nxf7 Qh5 Rd1)" value={cands} onChange={(e) => setCands(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && submitCands()} />
                <button className="btn-primary" onClick={submitCands} disabled={!cands.trim()}>Confirmar candidatos</button>
              </div>
            )}
            {ex.blind && (
              <div className="space-y-2">
                <label className="label flex items-center gap-2">Escreva só os seus lances, em ordem <Help id="blind" /></label>
                <textarea className="input h-24" placeholder="ex.: Dxh7+ Th3+ …  (letras em inglês também valem: Qxh7+ Rh3+)" value={line}
                  onChange={(e) => setLine(e.target.value)} />
                <button className="btn-primary" onClick={submitLine} disabled={!line.trim() || busy}>Enviar a linha</button>
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              <button className="btn" onClick={() => giveUp(false)} disabled={busy}>Ver solução</button>
            </div>
          </div>
        )}

        {result && !dayDone && !openingsDone && (
          <div className="space-y-5">
            <div>
              <p className={`text-xl font-bold ${severityTone}`}>
                {result.correct ? "Correto" : result.timed_out ? "O tempo acabou" : "Não foi o melhor lance"}
              </p>
              {result.rating && (
                <p className="tnum text-muted">
                  Rating de puzzle {num(result.rating.before)} → <b className={ratingDelta >= 0 ? "text-good" : "text-bad"}>{num(result.rating.after)}</b>
                  {" "}({ratingDelta >= 0 ? "+" : ""}{ratingDelta})
                </p>
              )}
              {result.fen_before && (
                <div className="mt-2 space-y-2">
                  {result.moment_label && (
                    <span className={`chip ${result.moment_kind === "decisive" ? "border-bad/50 text-bad" : result.moment_kind === "missed" ? "border-warn/50 text-warn" : ""}`}>{result.moment_label}</span>
                  )}
                  {/* one card per move: the game's, the one you tried now (when it was another wrong one), the best */}
                  {cards.map((c) => (
                    <MoveCardView key={c.role} c={c} line={walks[c.role] ?? []} active={lineKind === c.role} step={step}
                      onPick={(i) => pick(c.role, i)} />
                  ))}
                  <p className="text-sm text-muted">
                    <button className="link" onClick={() => showStep(-1)}>posição inicial</button>
                    {step != null && <> · <button className="link" onClick={() => showStep(null)}>voltar ao tabuleiro</button></>}
                    <span className="text-faint"> · clique nos lances ou use ← →</span>
                  </p>
                  <p className="text-sm text-muted">{result.next_in_days == null ? "Dominado: esta posição não volta mais."
                    : result.next_in_days <= 1 ? "Volta amanhã." : `Volta em ${result.next_in_days} dias.`}</p>
                </div>
              )}
            </div>
            {rStep?.completed && (
              <div className="rounded-lg border border-good/40 bg-good/10 px-4 py-3">
                <p className="font-bold text-good">Passo da rotina feito: {rStep.title}.</p>
                {rNext ? (
                  <Link className="btn-primary mt-2" to={rNext.to}>Próximo passo: {rNext.title}</Link>
                ) : <p className="text-sm text-muted">A rotina de hoje está feita. Pode continuar treinando: tudo conta.</p>}
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              <button className="btn-primary" onClick={() => void next()} disabled={busy}>{ex?.kind === "game_position" ? "Próximo" : "Próximo puzzle"} <span className="kbd ml-1 border-pen-ink/30 bg-transparent text-pen-ink/80">Enter</span></button>
              <button className="btn" onClick={() => setExplain(true)} disabled={explain}>Explicar <span className="kbd">E</span></button>
              <button className="btn" onClick={() => setView("analysis")}>Analisar posição <span className="kbd">A</span></button>
            </div>

            {!result.fen_before && solution.length > 0 && (
              <div>
                <div className="mb-1 flex items-center gap-2 text-sm text-muted">
                  Solução <span className="text-faint">(clique ou use ← →)</span></div>
                <div className="flex flex-wrap gap-1">
                  <button className={`move border border-rule ${step === -1 ? "bg-pen/15" : ""}`} onClick={() => showStep(-1)}>início</button>
                  {solution.map((m, i) => (
                    <button key={i} className={`move border ${step === i ? "border-pen bg-pen/15" : "border-rule"} ${i % 2 ? "text-muted" : ""}`} onClick={() => showStep(i)}>
                      <SanText san={m.san} />
                    </button>
                  ))}
                  {step != null && <button className="link ml-2 text-sm" onClick={() => showStep(null)}>voltar ao tabuleiro</button>}
                </div>
              </div>
            )}

            {result.error_dna && (
              <div className="border-l-4 border-bad/60 pl-3">
                <div className="flex items-center gap-2 font-bold">Error DNA: {meta.dna(result.error_dna.category)} <Help id="error_dna" /></div>
                <p className="text-sm text-muted">{meta.error_dna[result.error_dna.category]?.short}</p>
              </div>
            )}
            {result.explanation?.length > 0 && !explain && (
              <ul className="max-w-prose list-disc space-y-1 pl-5 text-sm text-muted">{result.explanation.map((e: string) => <li key={e}>{e}</li>)}</ul>
            )}
            {result.break && (
              <div className="rounded-lg border border-warn/40 bg-warn/10 p-3 text-sm">
                <p className="font-bold">Hora de uma pausa <Help id="fatigue" /></p>
                <p>{result.break.recommendation}</p>
                <p className="mt-1 text-muted">{result.break.reasons.join("; ")}.</p>
              </div>
            )}
            <dl className="grid grid-cols-2 gap-3 text-sm">
              {result.retention && <div><dt className="text-muted">Próxima revisão do tema</dt><dd>{meta.theme(result.retention.concept)}: {reviewIn(result.retention.next_review_in_days)}</dd></div>}
              {result.intervention && <div><dt className="text-muted">Intervenção</dt><dd className="tnum">{result.intervention.done} de {result.intervention.target}</dd></div>}
              {result.band_change && <div><dt className="text-muted">Dificuldade</dt><dd>{result.band_change.to > result.band_change.from ? "subiu de faixa" : "desceu de faixa"} <Help id="bands" /></dd></div>}
              {result.candidates && <div><dt className="text-muted">Candidatos</dt><dd>nota {String(result.candidates.score).replace(".", ",")}</dd></div>}
              {result.game_url && <div className="col-span-2"><a className="link" href={result.game_url} target="_blank" rel="noreferrer">Ver a partida de origem no Lichess</a></div>}
            </dl>

            {explain && (
              <div className="hair pt-4">
                <Explain autoLoad request={{ attempt_id: result.attempt_id }}
                  onPreview={(f, lm) => { setStep(null); setPreview({ fen: f, lastMove: lm }); }} />
                {preview && <button className="link mt-2 text-sm" onClick={() => setPreview(null)}>voltar ao tabuleiro</button>}
              </div>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}

/* ------------------------------------------------------------------ the three moves of a game position */
type Role = "game" | "attempt" | "best";
type MoveCard = {
  role: Role; uci: string; san: string; why: string | null; line_uci: string[]; line_san: string[];
  repeated?: boolean; time_note?: string | null; found?: boolean; also_good?: string | null;
};
const CARD_TITLE: Record<Role, string> = { game: "Na partida", attempt: "Agora", best: "Melhor" };
const CARD_TONE: Record<Role, string> = { game: "border-bad/60", attempt: "border-warn/70", best: "border-good/60" };

/** One move of the feedback: what it is, one sentence on why, and its line to replay on the board. */
function MoveCardView({ c, line, active, step, onPick }: {
  c: MoveCard; line: { san: string }[]; active: boolean; step: number | null; onPick: (i: number) => void;
}) {
  return (
    <div className={`rounded-r-md border-l-4 py-2 pl-3 pr-2 ${CARD_TONE[c.role]} ${active ? "bg-pen/10" : ""}`}>
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span className="text-sm text-muted">{CARD_TITLE[c.role]}</span>
        <b className={c.role === "best" ? "text-good" : "text-bad"}><SanText san={c.san} /></b>
        {c.found && <span className="text-sm text-good">você achou ✓</span>}
      </p>
      {c.why && <p className="text-sm"><WhyText text={c.why} /></p>}
      {c.repeated && <p className="text-sm text-muted">Agora você jogou o mesmo lance de novo.</p>}
      {c.also_good && <p className="text-sm text-muted">Seu lance, <SanText san={c.also_good} />, também serve.</p>}
      {c.time_note && <p className="text-sm font-bold text-warn">⏱ {c.time_note}</p>}
      {line.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-1">
          {line.map((m, i) => (
            <button key={i} className={`move border ${active && step === i ? "border-pen bg-pen/15" : "border-rule"} ${i % 2 ? "text-muted" : ""}`}
              onClick={() => onPick(i)}>
              <SanText san={m.san} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** A sentence from the server with its moves in [[ ]], shown in the owner's notation. */
function WhyText({ text }: { text: string }) {
  const parts = text.split(/\[\[(.+?)\]\]/g);
  return <>{parts.map((p, i) => (i % 2 ? <b key={i}><SanText san={p} /></b> : <span key={i}>{p}</span>))}</>;
}

/** Days until the next spaced review, in words. */
function reviewIn(days: number) {
  if (days < 0.75) return "ainda hoje";
  if (days < 1.5) return "amanhã";
  const d = Math.round(days);
  return d < 30 ? `em ${d} dias` : `em ${Math.round(d / 7)} semanas`;
}
