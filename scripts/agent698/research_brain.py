"""Read-only research planning, experiments and evidence on a single isolated worker."""

import argparse
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from . import coset_experiment, opportunities, research_model
from .sources import SourceError, get_json

OFFICIAL = {
    "ethpq": ("https://pnp.fun/ethereum-pq/bounties.json", ("ratchets", "challenges")),
    "taskmarket": ("https://api.taskmarket.dev/api/tasks?chainId=8453&status=open&limit=10", ("tasks",)),
    "wizard": ("https://portal-admin.genlayer.foundation/api/v1/wizard/", ("is_active", "bounty")),
    "odyssey": ("https://portal-admin.genlayer.foundation/api/v1/trials/", ("is_active",)),
}
DAILY_CLOUD_LIMIT = 6
LEAD_SUCCESS_COOLDOWN = 6 * 3600
LEAD_RETRY_COOLDOWN = 3600
MODEL_CODES = {research_model.LOCAL: "local", **{model: f"or{index}" for index, model in enumerate(research_model.ROUTES)}}


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS experiments (
          design TEXT PRIMARY KEY, selected_by TEXT, reason TEXT, state TEXT NOT NULL DEFAULT 'queued',
          attempts INTEGER NOT NULL DEFAULT 0, results TEXT
        );
        CREATE TABLE IF NOT EXISTS executions (
          slot TEXT PRIMARY KEY, design TEXT, state TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS quota (
          day TEXT PRIMARY KEY, attempts INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS research_leads (
          id INTEGER PRIMARY KEY CHECK(id=1), next_poll INTEGER NOT NULL,
          checked_at INTEGER, failures INTEGER NOT NULL, payload TEXT
        );
    """)
    with db:
        db.executemany("INSERT OR IGNORE INTO experiments(design) VALUES (?)",
                       [(design,) for design in coset_experiment.DESIGNS])


def remaining(db):
    return [row[0] for row in db.execute("SELECT design FROM experiments WHERE state='queued' AND attempts<3 ORDER BY design")
            if row[0] in coset_experiment.DESIGNS]


def pending_benchmark(db):
    return db.execute("""
        SELECT design,selected_by,reason FROM experiments
        WHERE state='benchmark_pending' AND attempts<3 ORDER BY design LIMIT 1
    """).fetchone()


def reserve(db, day):
    with db:
        row = db.execute("""
            INSERT INTO quota VALUES (?,1)
            ON CONFLICT(day) DO UPDATE SET attempts=attempts+1 WHERE attempts<?
            RETURNING attempts
        """, (day, DAILY_CLOUD_LIMIT)).fetchone()
    return bool(row)


def refresh_leads(db, now, fetch=opportunities.research_leads):
    """A bounded discovery checkpoint independent of the certified experiment queue."""
    saved = db.execute("SELECT next_poll,checked_at,failures,payload FROM research_leads WHERE id=1").fetchone()
    next_poll, checked_at, failures, payload = saved or (0, None, 0, None)
    changed = False
    if now >= next_poll:
        try:
            observed = json.dumps(fetch(), sort_keys=True)
        except (SourceError, ValueError, TypeError, AttributeError, KeyError):
            failures += 1
            next_poll = now + min(LEAD_SUCCESS_COOLDOWN, LEAD_RETRY_COOLDOWN * 2**min(failures-1, 3))
        else:
            changed = observed != payload
            checked_at, failures, payload = now, 0, observed
            next_poll = now + LEAD_SUCCESS_COOLDOWN
        with db:
            db.execute("""
                INSERT INTO research_leads VALUES (1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                next_poll=excluded.next_poll,checked_at=excluded.checked_at,failures=excluded.failures,payload=excluded.payload
            """, (next_poll, checked_at, failures, payload))
    return {"state": "unavailable" if payload is None else "stale" if failures else "observed",
            "checked_at": datetime.fromtimestamp(checked_at, UTC).isoformat() if checked_at is not None else None,
            "changed": changed, "catalog": json.loads(payload) if payload is not None else None}


def recover_history(db, previous):
    if not previous.is_file():
        return 0
    with closing(sqlite3.connect(previous.resolve().as_uri() + "?mode=ro", uri=True)) as older, db:
        recovered = 0
        for design, engine, reason, state, attempts, result in older.execute(
            "SELECT design,selected_by,reason,state,attempts,results FROM experiments"
        ):
            if design not in coset_experiment.DESIGNS or state not in {"verified", "benchmark_pending"} or not result:
                continue
            recovered += db.execute("""
                UPDATE experiments SET selected_by=?,reason=?,state=?,attempts=?,results=?
                WHERE design=? AND state='queued'
            """, (engine, reason, state, attempts, result, design)).rowcount
        rowid = db.execute("SELECT coalesce(min(rowid),0) FROM executions").fetchone()[0]
        for offset, (slot, design, state) in enumerate(
            older.execute("SELECT slot,design,state FROM executions ORDER BY rowid DESC"), start=1
        ):
            db.execute("INSERT OR IGNORE INTO executions(rowid,slot,design,state) VALUES (?,?,?,?)",
                       (rowid - offset, slot, design, state))
        for day, attempts in older.execute("SELECT day,attempts FROM quota"):
            maximum = DAILY_CLOUD_LIMIT if recovered and attempts else attempts
            db.execute("INSERT INTO quota VALUES (?,?) ON CONFLICT(day) DO UPDATE SET attempts=max(attempts,excluded.attempts)",
                       (day, maximum))
    return recovered


def route(db, day, candidates, directory, token, events, send=research_model.request, *, frontier=None):
    measured = []
    for design, details in db.execute("SELECT design,results FROM experiments WHERE state='verified' ORDER BY design"):
        corpus = json.loads(details).get("corpus", {})
        if design in coset_experiment.DESIGNS and type(corpus.get("candidate_gas")) is int:
            measured.append(f"{design} {corpus['candidate_gas']} corpus gas")
    router = "disabled"
    if token:
        try:
            routes = research_model.free_routes(send(research_model.OPENROUTER + "models"))
            router = "available" if routes else "no_route"
        except research_model.Unavailable:
            routes, router = [], "unavailable"
        for model in routes:
            if not reserve(db, day):
                break
            try:
                plan = research_model.choose(model, candidates, lambda payload: send(
                    research_model.OPENROUTER + "chat/completions", payload, token), cloud=True, frontier=frontier, measured=measured)
                events.append({"provider": "openrouter", "model": model, "state": "selected"})
                return plan, MODEL_CODES[model], router
            except research_model.Unavailable as error:
                events.append({"provider": "openrouter", "model": model, "state": str(error)})
                if str(error) in {"pricing_unconfirmed", "rate_limited"}:
                    break
    try:
        with research_model.local_server(directory) as local:
            plan = research_model.choose(research_model.LOCAL, candidates, local, frontier=frontier, measured=measured)
        events.append({"provider": "local_cpu", "model": research_model.LOCAL, "state": "selected"})
        return plan, "local", router
    except (OSError, research_model.Unavailable) as error:
        state = "local_start_failed" if isinstance(error, OSError) else str(error)
        events.append({"provider": "local_cpu", "model": research_model.LOCAL, "state": state})
        return {"design": candidates[0], "reason": "baseline_comparison"}, "det", router


def discovery(get=get_json):
    observations = {}
    for key, (url, fields) in OFFICIAL.items():
        try:
            data = get(url)
            if not isinstance(data, dict) or not all(field in data for field in fields):
                raise SourceError("Official shape changed")
            row = {"state": "observed"}
            if key in {"wizard", "odyssey"} and type(data["is_active"]) is bool:
                row["active"] = data["is_active"]
            if key == "taskmarket" and isinstance(data["tasks"], list):
                row["open_public_page"] = len(data["tasks"])
            if key == "ethpq" and isinstance(data["ratchets"], dict):
                targets = data["ratchets"].get("targets")
                if isinstance(targets, list):
                    row["listed_targets"] = len(targets)
            observations[key] = row
        except SourceError:
            observations[key] = {"state": "unavailable"}
    # The separately authorized mission monitor checks the existing personal proof.
    observations["argue"] = {"state": "mission_monitor_scope"}
    return observations


def execute(db, args, day, token):
    events = []
    observations = discovery()
    output = {"schema": 1, "agent": 698, "slot": args.slot, "trigger": args.trigger,
              "observed_at": datetime.now(UTC).isoformat(), "observations": observations,
              "model_events": events, "router": "disabled" if not token else "unprobed"}
    frontier_path = args.output / "frontier.json"
    if frontier_path.exists():
        output["frontier"] = json.loads(frontier_path.read_text())
    with db:
        new = db.execute("INSERT OR IGNORE INTO executions VALUES (?,NULL,'started')", (args.slot,)).rowcount
    previous = db.execute("SELECT design,state FROM executions WHERE slot=?", (args.slot,)).fetchone()
    if not new and previous[1] in {"verified", "exhausted", "failed"}:
        output.update(state="duplicate", engine="none")
    else:
        pending = pending_benchmark(db)
        # Resume an assigned experiment after interruption without making another model call.
        if previous[0]:
            selected = db.execute("SELECT selected_by,reason,attempts FROM experiments WHERE design=?", (previous[0],)).fetchone()
            proposed, engine = {"design": previous[0], "reason": selected[1]}, selected[0]
        elif pending:
            proposed, engine = ({"design": pending[0], "reason": pending[2]}, pending[1]) if output.get("frontier") else (None, "none")
        elif candidates := remaining(db):
            proposed, engine, router = route(db, day, candidates, args.assets, token, events, frontier=output.get("frontier"))
            output["router"] = router
            with db:
                db.execute("UPDATE executions SET design=? WHERE slot=?", (proposed["design"], args.slot))
                db.execute("UPDATE experiments SET selected_by=?,reason=? WHERE design=?",
                           (engine, proposed["reason"], proposed["design"]))
        else:
            proposed, engine = None, "none"

        if proposed:
            design = proposed["design"]
            with db:
                db.execute("UPDATE executions SET design=? WHERE slot=?", (design, args.slot))
                db.execute("UPDATE experiments SET attempts=attempts+1 WHERE design=?", (design,))
            try:
                result, source = coset_experiment.experiment(design)
                (args.output / "candidate.yul").write_text(source + "\n")
                output.update(state="verified", engine=engine, plan=proposed, experiment=result)
            except ValueError:
                output.update(state="failed", engine=engine, plan=proposed)
            with db:
                if output["state"] == "verified":
                    saved = db.execute("SELECT results FROM experiments WHERE design=?", (design,)).fetchone()[0]
                    previous_result = json.loads(saved or "null") or {}
                    checkpoint = {**previous_result, **output["experiment"]}
                    db.execute("UPDATE experiments SET state='benchmark_pending',results=? WHERE design=?",
                               (json.dumps(checkpoint), design))
                else:
                    db.execute("UPDATE experiments SET state='queued' WHERE design=?", (design,))
        else:
            output.update(state="deferred" if pending else "exhausted", engine="none")
        with db:
            db.execute("UPDATE executions SET state=? WHERE slot=?", (output["state"], args.slot))
    with db:
        db.execute("DELETE FROM quota WHERE day < date(?, '-7 days')", (day,))
        db.execute("""
            DELETE FROM executions
            WHERE slot NOT IN (SELECT slot FROM executions ORDER BY rowid DESC LIMIT 168)
              AND slot NOT IN (SELECT slot FROM executions WHERE state='verified' ORDER BY rowid DESC LIMIT 1)
        """)
    output["verified_designs"] = db.execute("SELECT count(*) FROM experiments WHERE state IN ('verified','benchmark_pending')").fetchone()[0]
    output["remaining_designs"] = len(remaining(db))
    row = db.execute("SELECT attempts FROM quota WHERE day=?", (day,)).fetchone()
    output["cloud_attempts_today"] = row[0] if row else 0
    output["cloud_daily_cap"] = DAILY_CLOUD_LIMIT
    return output


def marker(result):
    experiment = result.get("experiment", {})
    corpus = result.get("corpus", {})
    engine = result["engine"]
    reason = (result.get("plan") or {}).get("reason", "none")
    if retained := result.get("retained_certificate"):
        experiment = retained["result"]
        corpus = experiment.get("corpus", {})
        engine = retained["engine"]
        reason = retained.get("reason") or "none"
    design = experiment.get("design", "none")
    observed = sum(row["state"] == "observed" for row in result["observations"].values())
    frontier = result.get("frontier", {})
    return ".".join(str(part) for part in (
        "intelligence-v2", engine, result["state"], design, experiment.get("monomials", 0),
        result["verified_designs"], observed, result["cloud_attempts_today"], result["router"],
        corpus.get("candidate_gas", 0), corpus.get("runtime_bytes", 0), corpus.get("full_proof", "unmeasured"),
        frontier.get("best_gas", 0), frontier.get("min_step_delta", 0), frontier.get("upstream_pr", 0),
        result["remaining_designs"], reason,
    ))


def finalize(db, directory):
    path = directory / "evidence.json"
    result = json.loads(path.read_text())
    corpus_path = directory / "corpus.json"
    if corpus_path.exists() and result.get("state") == "verified":
        corpus = json.loads(corpus_path.read_text())
        if (corpus.get("scope") != "pinned_official_corpus"
                or not all(type(corpus.get(key)) is int and 0 < corpus[key] < 1_000_000
                           for key in ("candidate_gas", "runtime_bytes"))
                or corpus.get("full_proof") not in {"passed", "timed_out", "failed", "screened_out", "frontier_unavailable"}):
            raise ValueError("Official corpus summary has an unexpected shape")
        result["corpus"] = corpus
        with db:
            db.execute("UPDATE experiments SET state=?,results=? WHERE design=?",
                       ("benchmark_pending" if corpus["full_proof"] == "frontier_unavailable" else "verified",
                        json.dumps({**result["experiment"], "corpus": corpus}), result["plan"]["design"]))
    if result.get("state") == "verified" and result.get("frontier") and not corpus_path.exists():
        # A persistent compiler or runner failure cannot starve the remaining designs.
        attempts = db.execute("SELECT attempts FROM experiments WHERE design=?", (result["plan"]["design"],)).fetchone()[0]
        result["benchmark_retry_exhausted"] = attempts >= 3
    if result["state"] in {"exhausted", "duplicate", "deferred"}:
        latest = db.execute("""
            SELECT experiments.results,experiments.selected_by,experiments.reason FROM executions JOIN experiments USING(design)
            WHERE executions.state='verified' AND experiments.state IN ('verified','benchmark_pending')
            ORDER BY executions.rowid DESC LIMIT 1
        """).fetchone()
        if latest:
            result["retained_certificate"] = {"result": json.loads(latest[0]), "engine": latest[1], "reason": latest[2]}
    path.write_text(json.dumps(result, indent=2) + "\n")
    return marker(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("needs-model", "discover", "run", "finalize", "recover"))
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--slot")
    parser.add_argument("--trigger", choices=("schedule", "push", "workflow_dispatch"))
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db)) as db:
        initialize(db)
        if args.mode == "recover" and args.previous:
            print(f"Restored {recover_history(db, args.previous)} missing verified designs from a trusted predecessor")
            return
        if args.mode == "needs-model":
            print("yes" if not pending_benchmark(db) and remaining(db) else "no")
            return
        if args.mode == "discover":
            print(json.dumps(refresh_leads(db, int(datetime.now(UTC).timestamp())), sort_keys=True))
            return
        if args.mode == "finalize" and args.output:
            print(finalize(db, args.output))
            return
        if not args.assets or not args.output or not args.trigger or not re.fullmatch(r"[a-z0-9:-]{1,64}", args.slot or ""):
            parser.error("Execution origin, slot and paths are required")
        args.output.mkdir(parents=True, exist_ok=True)
        result = execute(db, args, datetime.now(UTC).date().isoformat(), os.environ.get("OPENROUTER_FREE_KEY", "").strip())
        (args.output / "evidence.json").write_text(json.dumps(result, indent=2) + "\n")
        print(marker(result))


if __name__ == "__main__":
    main()
