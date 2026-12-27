// Prints the finished recordings of mHub, what each program found in them, and what someone corrected, as JSON.
// It runs inside mHub's container, only reads, and leaves out everything else in the database, such as passwords.
// The README has the command.
const { DatabaseSync } = require("node:sqlite");
const { join } = require("node:path");

const db = new DatabaseSync(join(process.env.DATA_DIR || "/data", "msuite.db"), { readOnly: true });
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
  // The order mHub's comparison uses: corrections on LiveTV Ad Detector's page are to the frame.
  const right = r.ads_checked ?? r.ads_own;
  return {
    id: r.id, title: r.title, code: r.code, channel: r.channel, station: r.station_id ?? "", file: r.file, deleted: r.status === "deleted",
    start: r.start, stop: r.stop, started_at: r.started_at, length: r.length, jumps: JSON.parse(r.jumps ?? "[]"),
    right: right === null ? null : JSON.parse(right), found,
  };
});
process.stdout.write(JSON.stringify({ format: 1, recordings }));
