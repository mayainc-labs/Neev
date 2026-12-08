// Assemble the Neev intro: cards, recorded scenes, narration and music -> out/neev-intro-draft.mp4.
// Each scene lasts at least its narration plus a short pause. A short video gets its last frame held.
// Run after voice.sh, music.sh, cards.mjs and record.mjs.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const dir = new URL(".", import.meta.url).pathname;
const W = `${dir}work/`;
const HI = process.env.LANG_CODE === "hi";
const SEG = `${W}${HI ? "segments-hi" : "segments"}/`;
const CARDS = `${W}${HI ? "cards-hi" : "cards"}/`;
mkdirSync(SEG, { recursive: true });
mkdirSync(`${dir}out`, { recursive: true });

const FPS = 30;
const LEAD = 0.6; // seconds of picture before the voice starts
const TAIL = 1.0; // seconds of picture after the voice ends

const ff = (args) => execFileSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", ...args], { stdio: "inherit" });
const probe = (file) =>
  Number(
    execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file]).toString().trim(),
  );

const voice = (id) => `${W}${HI ? "voice-hi" : "voice"}/${id}.wav`;
const vlen = (id) => probe(voice(id));

// Video filters that every segment ends with: same size, rate and pixel format; a short fade at both ends.
const finish = (len) =>
  `scale=1920:1080:flags=lanczos,fps=${FPS},format=yuv420p,fade=t=in:st=0:d=0.35:color=0xfaf9f6,fade=t=out:st=${(len - 0.35).toFixed(3)}:d=0.35:color=0xfaf9f6`;

/** Write one segment: picture from `input` (args) for `len` seconds, the narration `id` on top. */
function segment(name, inputArgs, vf, len, id) {
  const out = `${SEG}${name}.mp4`;
  const audio = id
    ? ["-i", voice(id), "-filter_complex", `[1:a]adelay=${LEAD * 1000}|${LEAD * 1000},apad,atrim=0:${len},aresample=48000[a]`]
    : ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-filter_complex", `[1:a]atrim=0:${len}[a]`];
  ff([
    ...inputArgs,
    ...audio,
    "-map", "0:v", "-map", "[a]",
    "-vf", vf,
    "-t", len.toFixed(3),
    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", String(FPS),
    "-c:a", "aac", "-b:a", "192k", "-ac", "2",
    out,
  ]);
  console.log("segment", name, len.toFixed(2), "s");
  return out;
}

function card(name, png, id, min = 0) {
  const len = Math.max(min, id ? vlen(id) + LEAD + TAIL : min);
  return segment(name, ["-loop", "1", "-framerate", String(FPS), "-i", png], finish(len), len, id);
}

function scene(id, { video = `${W}scenes/${id}.mp4`, extra = "", min = 0, voiceId = id } = {}) {
  const { start } = JSON.parse(readFileSync(video.replace(/\.mp4$/, ".json"), "utf8"));
  const have = probe(video) - start;
  const len = Math.max(min, vlen(voiceId) + LEAD + TAIL, have);
  const hold = Math.max(0, len - have + 0.5);
  const vf = `${extra ? `${extra},` : ""}tpad=stop_mode=clone:stop_duration=${hold.toFixed(3)},${finish(len)}`;
  return segment(id, ["-ss", start.toFixed(3), "-i", video], vf, len, voiceId);
}

/** The phone scene: the 390x844 recording on the phone body of the 07-phone-bg card. */
function phoneScene(id) {
  const video = `${W}scenes/${id}.mp4`;
  const { start } = JSON.parse(readFileSync(video.replace(/\.mp4$/, ".json"), "utf8"));
  const have = probe(video) - start;
  const len = Math.max(vlen(id) + LEAD + TAIL, have);
  const hold = Math.max(0, len - have + 0.5);
  const out = `${SEG}${id}.mp4`;
  ff([
    "-loop", "1", "-framerate", String(FPS), "-i", `${CARDS}07-phone-bg.png`,
    "-ss", start.toFixed(3), "-i", video,
    "-i", voice(id),
    "-filter_complex",
    `[1:v]tpad=stop_mode=clone:stop_duration=${hold.toFixed(3)},scale=450:974:flags=lanczos,fps=${FPS}[ph];` +
      `[0:v][ph]overlay=x=360:y=53:shortest=0,${finish(len)}[v];` +
      `[2:a]adelay=${LEAD * 1000}|${LEAD * 1000},apad,atrim=0:${len},aresample=48000[a]`,
    "-map", "[v]", "-map", "[a]",
    "-t", len.toFixed(3),
    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", String(FPS),
    "-c:a", "aac", "-b:a", "192k", "-ac", "2",
    out,
  ]);
  console.log("segment", id, len.toFixed(2), "s");
  return out;
}

/** The problem card: three lines appear one by one while the narration runs. */
function problem(id) {
  const total = vlen(id) + LEAD + TAIL;
  const parts = [total * 0.28, total * 0.3, total * 0.42];
  const names = parts.map((len, i) => {
    const png = `${CARDS}02-problem-${i + 1}.png`;
    return segment(`${id}-${i + 1}`, ["-loop", "1", "-framerate", String(FPS), "-i", png],
      `scale=1920:1080,fps=${FPS},format=yuv420p${i === 0 ? ",fade=t=in:st=0:d=0.35:color=0xfaf9f6" : ""}${i === 2 ? `,fade=t=out:st=${(len - 0.35).toFixed(3)}:d=0.35:color=0xfaf9f6` : ""}`,
      len, null);
  });
  // One voice track over the three stills.
  const list = `${SEG}${id}-list.txt`;
  writeFileSync(list, names.map((n) => `file '${n}'`).join("\n"));
  const out = `${SEG}${id}.mp4`;
  ff([
    "-f", "concat", "-safe", "0", "-i", list, "-i", voice(id),
    "-filter_complex", `[1:a]adelay=${LEAD * 1000}|${LEAD * 1000},apad,atrim=0:${total},aresample=48000[a]`,
    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-t", total.toFixed(3), out,
  ]);
  return out;
}

const only = process.argv[2]; // optional: rebuild one segment, for example "07-receipt"
const plan = [
  ["01-title", () => card("01-title", `${CARDS}01-title.png`, "01-title", 5)],
  ["02-problem", () => problem("02-problem")],
  ["03-setup", () => scene("03-setup")],
  ["04-masters", () => scene("04-masters")],
  ["05-order", () => scene("05-order")],
  ["06-trip", () => scene("06-trip")],
  ["07-receipt", () => phoneScene("07-receipt")],
  ["08-approvals", () => scene("08-approvals", { voiceId: "08-director" })],
  ["09-accounts", () => scene("09-accounts")],
  ["10-status", () => card("10-status", `${CARDS}10-status.png`, "10-status")],
  ["11-end", () => card("11-end", `${CARDS}11-end.png`, "11-end", 5)],
];
const segs = plan.map(([name, make]) => {
  const file = `${SEG}${name}.mp4`;
  if (!only || only === name || !existsSync(file)) return make();
  return file;
});

// Join the segments, then put the music under the voice. The voice pushes the music down (sidechain).
const list = `${SEG}all.txt`;
writeFileSync(list, segs.map((s) => `file '${s}'`).join("\n"));
const joined = `${W}joined.mp4`;
ff(["-f", "concat", "-safe", "0", "-i", list, "-c", "copy", joined]);
const total = probe(joined);
const out = `${dir}out/${HI ? "neev-intro-hi-draft" : "neev-intro-draft"}.mp4`;
ff([
  "-i", joined, "-i", process.env.MUSIC ?? `${W}music.wav`,
  "-filter_complex",
  `[0:a]asplit=2[vo][key];` +
    `[1:a]atrim=0:${total},volume=0.9,afade=t=in:st=0:d=1.5,afade=t=out:st=${(total - 3).toFixed(2)}:d=3[mu];` +
    `[mu][key]sidechaincompress=threshold=0.03:ratio=6:attack=40:release=600[duck];` +
    `[vo][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]`,
  "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
  out,
]);
console.log("video", out, total.toFixed(1), "s");
