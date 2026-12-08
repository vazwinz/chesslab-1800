import { Fragment, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Empty, SanText, Spinner, Tabs } from "./ui";
import { api } from "../lib/api";

/** What GET /api/openings/from-games answers: your openings, built from your analysed games. */
type Position = {
  mistake_id: number; game_id: number; date: string | null; move_number: number; fen: string;
  before_san: string[] | null; played_san: string; best_san: string; severity: string; times: number;
};
type Family = {
  id: string; color: "white" | "black"; name: string | null; moves_san: string[];
  games: number; wins: number; draws: number; losses: number; line_san: string[]; line_games: number;
  first_error: { games: number; earliest_move: number | null; median_move: number | null };
  positions: Position[];
};

const SHOWN = 5;          // openings listed before "ver todas"
const POSITIONS_SHOWN = 4;

/** Moves from the initial position, numbered: 1.e4 d5 2.exd5 ♕xd5 */
function Moves({ sans, from = 0 }: { sans: string[]; from?: number }) {
  return (
    <span>
      {sans.map((s, i) => {
        const ply = from + i;
        const num = ply % 2 === 0 ? `${ply / 2 + 1}.` : i === 0 ? `${Math.floor(ply / 2) + 1}...` : "";
        return <Fragment key={i}>{i > 0 && " "}{num}<SanText san={s} /></Fragment>;
      })}
    </span>
  );
}

const pct = (f: Family) => Math.round((100 * (f.wins + f.draws / 2)) / f.games);
const trainHref = (id?: string) => `/treinar?modo=own_openings${id ? `&abertura=${encodeURIComponent(id)}` : ""}`;

/** On Aberturas: the openings you actually play, where your first mistake falls in each, and a
 *  session of only those positions. Nothing to type: it comes from your games. */
export default function MyOpenings() {
  const [fams, setFams] = useState<Family[] | null>(null);
  const [color, setColor] = useState<"white" | "black">("white");
  const [open, setOpen] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  useEffect(() => { api.get<Family[]>("/api/openings/from-games").then(setFams).catch(() => setFams([])); }, []);

  if (fams == null) return <Spinner label="Montando as suas aberturas…" />;
  if (!fams.length) {
    return (
      <Empty title="Ainda não dá para montar as suas aberturas">
        Elas saem das suas partidas analisadas: importe em <Link className="link" to="/partidas">Partidas</Link> e as aberturas que você jogou 3 vezes ou mais aparecem aqui.
      </Empty>
    );
  }
  const mine = fams.filter((f) => f.color === color);
  const shown = all ? mine : mine.slice(0, SHOWN);
  const total = fams.reduce((n, f) => n + f.positions.length, 0);
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <Tabs value={color} onChange={(c) => { setColor(c); setOpen(null); setAll(false); }}
          items={[{ value: "white", label: "De brancas" }, { value: "black", label: "De pretas" }]} />
        {total > 0 && <Link className="btn btn-sm ml-auto" to={trainHref()}>Treinar todas ({total} posições)</Link>}
      </div>
      {mine.length === 0 && <p className="text-sm text-muted">Nenhuma abertura com 3 partidas ou mais com essa cor.</p>}
      <ul className="divide-y divide-rule border-y border-rule">
        {shown.map((f) => {
          const fe = f.first_error;
          const isOpen = open === f.id;
          return (
            <li key={f.id} className="py-3">
              <button className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 text-left" onClick={() => setOpen(isOpen ? null : f.id)}
                aria-expanded={isOpen}>
                <span className="font-bold">{f.name ?? <Moves sans={f.moves_san} />}</span>
                {f.name && <span className="text-sm text-muted"><Moves sans={f.moves_san} /></span>}
                <span className="tnum ml-auto text-sm text-muted">{f.games} partidas · {pct(f)}% dos pontos</span>
              </button>
              <p className="mt-1 text-sm">
                {fe.games === 0 ? "Nenhum erro seu na abertura nessas partidas."
                  : <>Em <b className="tnum">{fe.games} de {f.games}</b> partidas o seu primeiro erro veio ainda na abertura{fe.median_move != null && <>, metade delas até o <b>lance {fe.median_move}</b></>}.</>}
              </p>
              {isOpen && (
                <div className="mt-3 space-y-3">
                  {f.line_san.length > f.moves_san.length && (
                    <p className="text-sm">Sua linha mais jogada: <Moves sans={f.line_san} /> <span className="text-muted">({f.line_games} partidas)</span></p>
                  )}
                  {f.positions.length > 0 && (
                    <div>
                      <p className="label">Onde veio o primeiro erro</p>
                      <ul className="space-y-1 text-sm">
                        {f.positions.slice(0, POSITIONS_SHOWN).map((p) => (
                          <li key={p.mistake_id}>
                            Lance {p.move_number}{p.before_san?.length ? <span className="text-muted"> (depois de <Moves sans={p.before_san.slice(-2)} from={p.before_san.length - 2} />)</span> : null}:
                            {" "}você jogou <b><SanText san={p.played_san} /></b>{p.times > 1 && <> em {p.times} partidas</>}; melhor <b><SanText san={p.best_san} /></b>.
                            {" "}<Link className="link text-xs" to={`/partidas/${p.game_id}`}>ver a partida</Link>
                          </li>
                        ))}
                        {f.positions.length > POSITIONS_SHOWN && <li className="text-muted">e mais {f.positions.length - POSITIONS_SHOWN}.</li>}
                      </ul>
                    </div>
                  )}
                </div>
              )}
              <div className="mt-2 flex flex-wrap gap-2">
                {f.positions.length > 0 && (
                  <Link className="btn btn-sm" to={trainHref(f.id)}>
                    Treinar {f.positions.length === 1 ? "essa posição" : `essas ${f.positions.length} posições`}
                  </Link>
                )}
                <button className="btn-quiet btn-sm" onClick={() => setOpen(isOpen ? null : f.id)}>{isOpen ? "Fechar" : "Ver a linha e os erros"}</button>
              </div>
            </li>
          );
        })}
      </ul>
      {mine.length > SHOWN && (
        <button className="btn-quiet btn-sm" onClick={() => setAll(!all)}>
          {all ? "Mostrar só as mais jogadas" : `Ver todas (${mine.length})`}
        </button>
      )}
    </section>
  );
}
