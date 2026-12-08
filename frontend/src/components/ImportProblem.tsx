import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";

/** What GET /api/games/chesscom/status answers ("ok": null = this username was not tried yet). */
type ChessComStatus = { username: string | null; ok: boolean | null; error: string | null; failing_since: string | null };

const localDay = (iso: string) => new Date(iso).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });

/** On Home, while the Chess.com import keeps failing (a renamed account, say): your new games
 *  stopped coming in, and with them the review's new moments. Nothing while it works. */
export default function ImportProblem() {
  const [s, setS] = useState<ChessComStatus | null>(null);
  useEffect(() => { api.get<ChessComStatus>("/api/games/chesscom/status").then(setS).catch(() => {}); }, []);
  if (!s || s.ok !== false) return null;
  return (
    <div className="rounded-lg border border-bad/50 bg-bad/5 px-4 py-3">
      <p className="font-bold">
        Suas partidas do Chess.com não estão chegando{s.failing_since ? ` desde ${localDay(s.failing_since)}` : ""}.
      </p>
      <p className="mt-1 text-sm text-muted">
        {s.error ? `${s.error.charAt(0).toUpperCase()}${s.error.slice(1)}. ` : ""}Trocou de nome lá? Ponha o nome novo em{" "}
        <Link to="/partidas" className="underline">Partidas</Link>, no import do Chess.com.
      </p>
    </div>
  );
}
