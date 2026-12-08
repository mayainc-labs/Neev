// Hindi narration with Indic Parler-TTS (ai4bharat/indic-parler-tts, Apache 2.0), through the
// Parler worker of the Drumroll project (its own Python environment). Each sentence is made apart
// (long text makes Parler drop or repeat words), then trimmed, set to one loudness, and joined.
// Output: work/voice-hi/<id>.wav (48 kHz stereo) and work/voice-hi/durations.txt.
// Run: node voice-hi.mjs [scene-id ...]    Env: DRUMROLL=/path/to/drumroll, SPEAKER=Aman, SEED=7
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";

const dir = new URL(".", import.meta.url).pathname;
const DRUMROLL = process.env.DRUMROLL ?? `${homedir()}/Developer/drumroll`;
const PY = `${DRUMROLL}/.venv-parler/bin/python`;
const WORKER = `${DRUMROLL}/pipeline/tts_parler.py`;
const SPEAKER = process.env.SPEAKER ?? "Aman";
const DESCRIPTION =
  process.env.DESCRIPTION ??
  `${SPEAKER} speaks with a moderate pitch and a moderate speed, in a calm, clear and confident tone.`;
const GAP = 0.32; // seconds of silence between sentences
const OUT = `${dir}work/voice-hi/`;
const TMP = `${dir}work/voice-hi/parts/`;

if (!existsSync(PY) || !existsSync(WORKER)) {
  console.error(`Drumroll's Parler worker is not at ${DRUMROLL}. Set DRUMROLL=/path/to/drumroll.`);
  process.exit(1);
}

const only = process.argv.slice(2);
const lines = JSON.parse(readFileSync(`${dir}narration-hi.json`, "utf8")).filter(
  (l) => !only.length || only.includes(l.id),
);
// Sentences end at the danda (।). The danda stays, so the voice makes a sentence-end fall.
const jobs = [];
for (const l of lines) {
  const parts = l.text.split(/(?<=।)\s*/).map((s) => s.trim()).filter(Boolean);
  parts.forEach((text, i) => jobs.push({ id: l.id, i, text, speaker: SPEAKER, description: DESCRIPTION, seed: Number(process.env.SEED ?? 7) }));
}

rmSync(TMP, { recursive: true, force: true });
mkdirSync(TMP, { recursive: true });
writeFileSync(`${TMP}jobs.json`, JSON.stringify(jobs.map(({ id, i, text, speaker, description, seed }) => ({ key: `${id}-${i}`, text, speaker, description, seed }))));
console.log(`${jobs.length} sentences with ${SPEAKER}`);
execFileSync(PY, [WORKER, `${TMP}jobs.json`, `${TMP}raw`], { stdio: "inherit" });

const ff = (args) => execFileSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", ...args]);
const probe = (f) =>
  Number(execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]).toString());

// Each sentence: cut the silence at both ends, one loudness, 48 kHz stereo.
jobs.forEach((j, n) => {
  const raw = `${TMP}raw/${String(n).padStart(4, "0")}.wav`;
  j.file = `${TMP}${j.id}-${j.i}.wav`;
  ff([
    "-i", raw, "-af",
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05," +
      "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,areverse," +
      "loudnorm=I=-19:TP=-2:LRA=7,aresample=48000",
    "-ac", "2", j.file,
  ]);
});

ff(["-f", "lavfi", "-i", `anullsrc=r=48000:cl=stereo`, "-t", String(GAP), `${TMP}gap.wav`]);
const durations = existsSync(`${OUT}durations.txt`)
  ? Object.fromEntries(readFileSync(`${OUT}durations.txt`, "utf8").trim().split("\n").map((r) => r.split("\t")))
  : {};
for (const l of lines) {
  const parts = jobs.filter((j) => j.id === l.id);
  const list = parts.flatMap((p, k) => [`file '${p.file}'`, ...(k < parts.length - 1 ? [`file '${TMP}gap.wav'`] : [])]);
  writeFileSync(`${TMP}${l.id}.txt`, list.join("\n"));
  ff(["-f", "concat", "-safe", "0", "-i", `${TMP}${l.id}.txt`, "-c:a", "pcm_s16le", `${OUT}${l.id}.wav`]);
  durations[l.id] = probe(`${OUT}${l.id}.wav`).toFixed(2);
  console.log(l.id, durations[l.id], "s");
}
writeFileSync(`${OUT}durations.txt`, Object.entries(durations).sort().map((e) => e.join("\t")).join("\n") + "\n");
