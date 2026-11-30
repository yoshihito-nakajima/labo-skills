#!/usr/bin/env python3
"""Summarize local Codex usage for one coordinator and its descendants."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
import re
from statistics import median
from uuid import UUID

from wait_codex_worker import connect


def timestamp(value: str) -> datetime:
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError("Use an ISO timestamp with an explicit UTC offset")
    return date


def threads(thread_id: str, workspace: Path) -> list[tuple[str, str, str | None]]:
    with closing(connect("state_5.sqlite")) as db:
        parent = db.execute("SELECT cwd, rollout_path FROM threads WHERE id = ?", (thread_id,)).fetchone()
        if not parent or Path(parent[0]).resolve() != workspace:
            raise ValueError("Thread not found in this workspace")
        children = db.execute("""
            WITH RECURSIVE descendants(id) AS (
                SELECT child_thread_id FROM thread_spawn_edges WHERE parent_thread_id = ?
                UNION
                SELECT e.child_thread_id FROM thread_spawn_edges e JOIN descendants d ON e.parent_thread_id = d.id
            )
            SELECT t.id, t.rollout_path, t.agent_path FROM descendants d JOIN threads t ON t.id = d.id
        """, (thread_id,)).fetchall()
    return [(thread_id, parent[1], None), *children]


def role(path: str | None) -> str:
    if not path or "/launcher_probe" in path:
        return "other"
    if re.search(r"(?:^|_)(review|recheck)(?:_|$)", path.rsplit("/", 1)[-1]):
        return "review"
    return "worker"


def records(path: Path, since: datetime, until: datetime):
    with path.open("rb") as history:
        for line in history:
            if not line.endswith(b"\n"):
                continue
            if not any(kind in line for kind in (b'"token_usage_record"', b'"custom_tool_call"',
                                                  b'"function_call"', b'"compacted"')):
                continue
            record = json.loads(line)
            if since <= timestamp(record["timestamp"]) < until:
                yield record["type"], record.get("payload", {})


def collect(thread_id: str, since: datetime, until: datetime, workspace: Path) -> dict:
    usage = {label: Counter(calls=0, fresh_input=0, cached_input=0, output=0)
             for label in ("parent", "worker", "review", "other")}
    actions = Counter(in_cell_worker_wait=0, standalone_shell_poll=0, cell_wait=0, receipt_apply=0,
                      compactions=0)
    parent_input = []
    parent_fresh = []
    seen = set()
    missing = []
    for agent_id, rollout, agent_path in threads(thread_id, workspace.resolve()):
        if not rollout or not Path(rollout).is_file():
            missing.append(agent_id)
            continue
        label = "parent" if agent_id == thread_id else role(agent_path)
        for kind, payload in records(Path(rollout), since, until):
            if kind == "token_usage_record" and (value := payload.get("usage")):
                response_id = payload.get("response_id")
                key = (agent_id, response_id)
                if response_id and key in seen:
                    continue
                if response_id:
                    seen.add(key)
                cached = value.get("cached_input_tokens", 0)
                total_input = value.get("input_tokens", 0)
                fresh = max(0, total_input - cached)
                usage[label].update(calls=1, fresh_input=fresh,
                                    cached_input=cached, output=value.get("output_tokens", 0))
                if label == "parent":
                    parent_input.append(total_input)
                    parent_fresh.append(fresh)
            if label == "parent" and kind == "compacted":
                actions["compactions"] += 1
            if label != "parent" or kind != "response_item":
                continue
            source = payload.get("input") or ""
            if payload.get("type") == "function_call" and payload.get("name") == "wait":
                actions["cell_wait"] += 1
            elif payload.get("type") == "custom_tool_call":
                if "wait_codex_worker.py" in source and "tools.exec_command" in source and "tools.write_stdin" in source:
                    actions["in_cell_worker_wait"] += 1
                elif "tools.write_stdin" in source and "tools.exec_command" not in source:
                    actions["standalone_shell_poll"] += 1
                if "book review-receipt apply " in source:
                    actions["receipt_apply"] += 1
    return {
        "since": since.isoformat(),
        "until": until.isoformat(),
        "usage": usage,
        "parent_tools": actions,
        "parent_context": {
            "median_input": int(median(parent_input)) if parent_input else None,
            "peak_input": max(parent_input, default=None),
            "top_four_fresh_input": sum(sorted(parent_fresh, reverse=True)[:4]),
        },
        "missing_rollouts": len(missing),
    }


def compact(report: dict) -> str:
    rows = report["usage"]
    roles = " | ".join(
        f"{label} {row['calls']}回 / 新規 {row['fresh_input']:,} / "
        f"cache {row['cached_input']:,} / 出力 {row['output']:,}"
        for label, row in rows.items() if label != "other" or row["calls"]
    )
    context = report["parent_context"]
    actions = report["parent_tools"]
    fresh = rows["parent"]["fresh_input"]
    fresh_share = f"{context['top_four_fresh_input'] / fresh:.0%}" if fresh else "—"
    typical = context["median_input"]
    peak = context["peak_input"]
    size = f"中央値 {typical:,} / 最大 {peak:,}" if typical is not None else "記録なし"
    return "\n".join((
        f"{report['since']} → {report['until']} | 未取得履歴 {report['missing_rollouts']}件",
        roles,
        f"親入力 {size} / 新規入力の上位4回 {fresh_share} / 文脈圧縮 {actions['compactions']}件",
        f"親の待機 一体 {actions['in_cell_worker_wait']} / 単独シェル {actions['standalone_shell_poll']} / "
        f"cell {actions['cell_wait']} | 機械受領コマンド {actions['receipt_apply']}回",
    ))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--thread", default=os.environ.get("CODEX_THREAD_ID"), type=UUID)
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="owning workspace of the thread")
    parser.add_argument("--since", required=True, type=timestamp)
    parser.add_argument("--until", default=datetime.now().astimezone(), type=timestamp)
    parser.add_argument("--compact", action="store_true", help="print a four-line checkpoint")
    args = parser.parse_args()
    if args.thread is None or args.until <= args.since:
        parser.error("Supply a thread and a positive time range")
    report = collect(str(args.thread), args.since, args.until, args.workspace)
    print(compact(report) if args.compact else json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
