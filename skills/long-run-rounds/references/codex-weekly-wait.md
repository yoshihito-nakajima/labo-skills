# Codex で担当の返却と週枠を待つ

プロジェクトのルートで、配付時に記録した担当パスと今回の残り週枠の停止点を設定し、下のコードを一つの
`functions.exec` に貼る。親スレッドはホストの `CODEX_THREAD_ID` を使う。承認通知を処理した後は、その要求IDを
`seenRequests` に入れて同じ担当を待つ。担当も配付可能な依頼もなく週枠だけを待つ場合は `worker = null`、
`seenRequests = []` にする。

```javascript
// @exec: {"yield_time_ms": 55000, "max_output_tokens": 600}
const worker = "/root/REPLACE_WITH_DISPATCHED_WORKER";
const stopAtRemaining = null; // Set the threshold from the current run instructions.
const seenRequests = [];
if (!Number.isFinite(stopAtRemaining) || stopAtRemaining < 0 || stopAtRemaining > 100) {
  throw new Error("Set stopAtRemaining to the weekly limit for this run.");
}
const shellArg = value => "'" + String(value).replaceAll("'", "'\\''") + "'";
const args = [
  "python3", ".agents/skills/long-run-rounds/scripts/wait_codex_worker.py",
  ...(worker === null ? ["--wait-for-weekly"] : ["--wait-for-worker", worker]),
  "--stop-at-remaining", stopAtRemaining,
  "--max-wait-seconds", 900,
  ...seenRequests.flatMap(request => ["--seen-request", request]),
];
let result = await tools.exec_command({
  cmd: args.map(shellArg).join(" "),
  yield_time_ms: 30000,
  max_output_tokens: 600,
});
while (result.session_id != null) {
  if (result.output) text(result.output);
  result = await tools.write_stdin({
    session_id: result.session_id,
    yield_time_ms: 55000,
    max_output_tokens: 600,
  });
}
if (result.output) text(result.output);
```

`Script running with cell ID …` が返ったら、同じ cell ID を `functions.wait` に渡し `yield_time_ms=55000` で待つ。
cell が生きている間の継続はこの操作で行う。シェルセッションの待ちは、上のコードの中で処理する。
`WAITING` は待機時間の満了を示す。待つ条件が続いていれば同じ設定で再開する。担当なしの待機はローカルで
30秒ごとに実測記録を読み、停止点・週枠切替・goal停止か待機満了で返る。担当がいる場合は返却や承認の候補も通知する。
`--weekly-remaining` は配付前の単発照会に使う。各返り値への対応は運転指示書に従う。
