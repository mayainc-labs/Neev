// Shared parts for recording app scenes: a visible cursor, a caption, the "Sample data" tag,
// and slow, human-speed actions. Each scene is one Playwright context with its own video file.
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";

import { launch } from "./browser.mjs";

export const APP_URL = process.env.APP_URL ?? "http://localhost:3000";
export const API_URL = process.env.API_URL ?? "http://localhost:8011";
const OUT = new URL("./work/scenes/", import.meta.url).pathname;
mkdirSync(OUT, { recursive: true });

// Runs in the page before the app. It adds the overlays when the body exists.
const OVERLAY = () => {
  const css = `
    #v-cursor { position: fixed; left: 0; top: 0; width: 26px; height: 26px; z-index: 2147483647; pointer-events: none;
      transform: translate(-100px, -100px); transition: transform var(--v-move, 700ms) cubic-bezier(0.45, 0, 0.2, 1); }
    #v-cursor svg { filter: drop-shadow(0 2px 3px rgba(0,0,0,0.35)); }
    #v-ring { position: fixed; z-index: 2147483646; pointer-events: none; width: 44px; height: 44px; margin: -22px 0 0 -22px;
      border-radius: 50%; border: 3px solid #2b3ae0; opacity: 0; transform: scale(0.4); }
    #v-ring.on { animation: v-ring 520ms ease-out; }
    @keyframes v-ring { 0% { opacity: 0.9; transform: scale(0.4); } 100% { opacity: 0; transform: scale(1.4); } }
    #v-tag { position: fixed; right: 18px; bottom: 16px; z-index: 2147483645; pointer-events: none;
      font: 600 13px/1 var(--font-roboto-mono), monospace; letter-spacing: 0.08em; text-transform: uppercase;
      color: #625e56; background: rgba(250,249,246,0.92); border: 1px solid #dad7cf; padding: 7px 10px; border-radius: 4px; }
    #v-cap { position: fixed; left: 50%; bottom: 44px; z-index: 2147483645; pointer-events: none;
      transform: translate(-50%, 16px); opacity: 0; transition: opacity 300ms, transform 300ms;
      font: 500 26px/1.25 var(--font-flex), sans-serif; color: #faf9f6; background: rgba(17,17,17,0.88);
      padding: 14px 24px; border-radius: 8px; max-width: 70vw; text-align: center; }
    #v-cap.on { opacity: 1; transform: translate(-50%, 0); }
    nextjs-portal { display: none !important; }
    html.v-phone #v-tag { right: 10px; bottom: 10px; font-size: 10px; padding: 5px 7px; }
    html.v-phone #v-cap { display: none; }
    html.v-phone #v-cursor { width: 34px; height: 34px; }`;
  // The overlays live outside <body>, because React owns <body>. Added after load, checked again
  // every half second (a full page load in the app removes nothing outside <body>).
  const add = () => {
    if (document.getElementById("v-cursor")) return;
    const host = document.documentElement;
    const style = document.createElement("style");
    style.id = "v-style";
    style.textContent = css;
    const cursor = document.createElement("div");
    cursor.id = "v-cursor";
    cursor.innerHTML = window.__vPhone
      ? `<svg width="34" height="34" viewBox="0 0 34 34"><circle cx="17" cy="17" r="13" fill="rgba(17,17,17,0.28)" stroke="#fff" stroke-width="2.5"/></svg>`
      : `<svg width="26" height="26" viewBox="0 0 26 26"><path d="M3 2 L3 21 L8.5 16 L12 24 L15.5 22.5 L12 14.8 L19.5 14.8 Z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
    const ring = document.createElement("div");
    ring.id = "v-ring";
    const tag = document.createElement("div");
    tag.id = "v-tag";
    tag.textContent = "Sample data";
    const cap = document.createElement("div");
    cap.id = "v-cap";
    host.append(style, cursor, ring, tag, cap);
    if (window.__vPos) {
      const off = window.__vPhone ? 17 : 3;
      cursor.style.transform = `translate(${window.__vPos[0] - off}px, ${window.__vPos[1] - off}px)`;
    }
    if (window.__vPhone) host.classList.add("v-phone");
  };
  window.addEventListener("load", () => {
    add();
    setInterval(add, 500);
  });
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Open a page and wait until its heading and data are on screen (the dev server never goes idle). */
async function open(page, path) {
  await page.goto(`${APP_URL}${path}`, { waitUntil: "load" });
  await page.locator("main h1").first().waitFor({ timeout: 30000 });
  await page.waitForFunction(() => !document.body.innerText.includes("Loading…"), null, { timeout: 15000 }).catch(() => {});
  await sleep(700);
}

/** Helpers that a scene uses. All actions move the visible cursor first. */
function helpers(page, phone) {
  let pos = phone ? [300, 600] : [720, 405];
  const h = {
    page,
    sleep,
    async move(x, y, ms = 700) {
      const d = Math.hypot(x - pos[0], y - pos[1]);
      const dur = Math.max(250, Math.min(ms, 200 + d * 0.9));
      pos = [x, y];
      await page.evaluate(
        ([px, py, t]) => {
          window.__vPos = [px, py];
          const c = document.getElementById("v-cursor");
          if (!c) return;
          c.style.setProperty("--v-move", `${t}ms`);
          const off = window.__vPhone ? 17 : 3;
          c.style.transform = `translate(${px - off}px, ${py - off}px)`;
        },
        [x, y, dur],
      );
      await sleep(dur + 60);
    },
    async point(locator, ms) {
      await locator.scrollIntoViewIfNeeded();
      const box = await locator.boundingBox();
      if (!box) throw new Error("No box for the element");
      await h.move(box.x + Math.min(box.width / 2, 60), box.y + box.height / 2, ms);
      // The page can move while the cursor travels (a list loads). Follow the element.
      const again = await locator.boundingBox();
      if (again && (Math.abs(again.y - box.y) > 6 || Math.abs(again.x - box.x) > 6)) {
        await h.move(again.x + Math.min(again.width / 2, 60), again.y + again.height / 2, 300);
        return again;
      }
      return box;
    },
    async ring() {
      await page.evaluate(([x, y]) => {
        const r = document.getElementById("v-ring");
        if (!r) return;
        r.style.left = `${x}px`;
        r.style.top = `${y}px`;
        r.classList.remove("on");
        void r.offsetWidth;
        r.classList.add("on");
      }, pos);
    },
    async click(locator, { after = 700 } = {}) {
      await h.point(locator);
      await sleep(120);
      await h.ring();
      await locator.click();
      await sleep(after);
    },
    async type(locator, text, { after = 400, clear = true } = {}) {
      await h.click(locator, { after: 150 });
      if (clear) await locator.fill("");
      await locator.pressSequentially(text, { delay: 70 });
      await sleep(after);
    },
    async select(locator, label, { after = 600 } = {}) {
      await h.point(locator);
      await h.ring();
      await locator.selectOption({ label });
      await sleep(after);
    },
    async caption(text, ms = 0) {
      await page.evaluate((t) => {
        const c = document.getElementById("v-cap");
        if (!c) return;
        if (t) {
          c.textContent = t;
          c.classList.add("on");
        } else c.classList.remove("on");
      }, text);
      if (ms) await sleep(ms);
    },
    async scroll(dy, { at, steps = 12, ms = 900 } = {}) {
      if (at) await h.move(at[0], at[1], 400);
      for (let i = 0; i < steps; i++) {
        await page.mouse.wheel(0, dy / steps);
        await sleep(ms / steps);
      }
      await sleep(300);
    },
    async goto(path) {
      await open(page, path);
    },
  };
  return h;
}

/**
 * Record one scene to work/scenes/<id>.mp4. The browser sends a frame for each screen change
 * (DevTools screencast); each frame is held until the next one, at a constant 30 fps.
 */
export async function recordScene({ id, path, phone = false, user, run }) {
  const browser = await launch();
  const size = phone ? { width: 390, height: 844 } : { width: 1440, height: 810 };
  const context = await browser.newContext({
    viewport: size,
    deviceScaleFactor: phone ? 2 : 4 / 3,
    isMobile: phone,
    hasTouch: false,
    reducedMotion: "no-preference",
    locale: "en-IN",
    timezoneId: "Asia/Kolkata",
  });
  if (phone) await context.addInitScript(() => (window.__vPhone = true));
  await context.addInitScript(OVERLAY);
  if (user) {
    // Another user: send the API calls to the backend that runs as that user.
    await context.route(`${API_URL}/**`, async (route) => {
      const req = route.request();
      const url = req.url().replace(API_URL, user.api);
      const headers = { ...req.headers(), "x-dev-user": user.email };
      const response = await route.fetch({ url, headers });
      await route.fulfill({ response });
    });
  }
  const page = await context.newPage();
  await open(page, path);
  await sleep(600);

  const frames = `${OUT}${id}-frames/`;
  rmSync(frames, { recursive: true, force: true });
  mkdirSync(frames, { recursive: true });
  const shots = [];
  const cdp = await context.newCDPSession(page);
  cdp.on("Page.screencastFrame", (f) => {
    const file = `${frames}${String(shots.length).padStart(5, "0")}.jpg`;
    writeFileSync(file, Buffer.from(f.data, "base64"));
    shots.push({ file, t: f.metadata.timestamp });
    cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
  });
  const scale = phone ? 2 : 4 / 3;
  await cdp.send("Page.startScreencast", {
    format: "jpeg",
    quality: 92,
    maxWidth: Math.round(size.width * scale),
    maxHeight: Math.round(size.height * scale),
    everyNthFrame: 1,
  });
  // A tiny change makes the first frame come at once.
  await h0(page);
  const h = helpers(page, phone);
  let failed = null;
  try {
    await run(h);
  } catch (err) {
    failed = err;
    await page.screenshot({ path: `${OUT}${id}-error.png` });
  }
  const end = Date.now() / 1000;
  await cdp.send("Page.stopScreencast").catch(() => {});
  await context.close();
  await browser.close();
  if (failed) throw failed;

  // Concat list: each frame lasts until the next one; the last one until the end of the scene.
  const lines = [];
  shots.forEach((s, i) => {
    const next = i + 1 < shots.length ? shots[i + 1].t : end;
    lines.push(`file '${s.file}'`, `duration ${Math.max(0.001, next - s.t).toFixed(4)}`);
  });
  lines.push(`file '${shots[shots.length - 1].file}'`);
  writeFileSync(`${frames}list.txt`, lines.join("\n"));
  execFileSync("ffmpeg", [
    "-hide_banner", "-loglevel", "error", "-y",
    "-f", "concat", "-safe", "0", "-i", `${frames}list.txt`,
    "-vf", `scale=${Math.round(size.width * scale)}:${Math.round(size.height * scale)}:flags=lanczos,fps=30,format=yuv420p`,
    "-c:v", "libx264", "-preset", "medium", "-crf", "16",
    `${OUT}${id}.mp4`,
  ]);
  writeFileSync(`${OUT}${id}.json`, JSON.stringify({ start: 0 }));
  console.log("scene", id, shots.length, "frames", (end - shots[0].t).toFixed(1), "s");
}

async function h0(page) {
  await page.evaluate(() => {
    const t = document.getElementById("v-tag");
    if (t) t.style.opacity = "0.99";
  });
  await sleep(200);
}
