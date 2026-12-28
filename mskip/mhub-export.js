// Prints the finished recordings of mHub, what each program found in them, and what someone corrected, as JSON.
// It runs inside mHub's container, only reads, and leaves out everything else in the database, such as passwords.
// The README has the command.
const { DatabaseSync } = require("node:sqlite");
const { join } = require("node:path");

const db = new DatabaseSync(join(process.env.DATA_DIR || "/data", "msuite.db"), { readOnly: true });
// mSkip measures a recording from where its video begins, and since 0.31.1 mHub keeps everything in the recording's own time,
// which can begin earlier, with the sound. src/lessons.ts in mHub does the same.
const inOurTime = (breaks, picture) => {
  const by = picture ? JSON.parse(picture).stream : 0;
  const round = (seconds) => Math.round(seconds * 100) / 100;
  return by ? breaks.flatMap(([from, to]) => (to > by ? [[round(Math.max(0, from - by)), round(to - by)]] : [])) : breaks;
};
const answers = db.prepare("SELECT program, ads FROM detections WHERE recording_id = ? AND state = 'done' ORDER BY id");
const rows = db.prepare(`
  SELECT r.*, s.station_id FROM recordings r LEFT JOIN shells s ON s.id = r.shell_id
  WHERE r.status IN ('done', 'deleted') AND r.length > 0 ORDER BY r.id`).all();
const recordings = rows.map((r) => {
  const found = {};
  // The first answer counts. A program that learns may look again after the correction, when it already knows the result.
  for (const { program, ads } of answers.all(r.id)) found[program] ??= JSON.parse(ads);
  // Deleting a recording clears its state in mHub, but what was found stays.
  if (r.ads_state === "done" || (r.status === "deleted" && r.ads_from && !r.ads_problem)) found[r.ads_from || "unknown"] ??= JSON.parse(r.ads);
  // The order mHub's comparison uses. Until 0.35.0, corrections on LiveTV Ad Detector's page (ads_checked) always went first.
  const right = (r.checked_first ?? 1 ? r.ads_checked : null) ?? r.ads_own ?? r.ads_checked;
  return {
    id: r.id, title: r.title, code: r.code, channel: r.channel, station: r.station_id ?? "", file: r.file, deleted: r.status === "deleted",
    start: r.start, stop: r.stop, started_at: r.started_at, length: r.length, jumps: JSON.parse(r.jumps ?? "[]"),
    // Breaks the stream itself gives away, by a clock of its own or by cues.
    marks: inOurTime(JSON.parse(r.ads_stream ?? "[]"), r.picture_at),
    right: right === null ? null : inOurTime(JSON.parse(right), r.picture_at), found: Object.fromEntries(Object.entries(found).map(([program, ads]) => [program, inOurTime(ads, r.picture_at)])),
  };
});
process.stdout.write(JSON.stringify({ format: 1, recordings }));
