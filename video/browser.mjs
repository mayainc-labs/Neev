// Start Chromium for the video scripts without a download. This Playwright version expects newer
// builds of Chromium and its ffmpeg than the cached ones, so a local folder in work/ links to the
// cached builds, and Chromium starts from its cached path.
import { existsSync, mkdirSync, symlinkSync } from "node:fs";
import { homedir } from "node:os";

const CACHE = `${homedir()}/Library/Caches/ms-playwright`;
const LOCAL = new URL("./work/pw-browsers/", import.meta.url).pathname;
const CHROME = `${CACHE}/chromium-1234/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing`;

if (!process.env.PLAYWRIGHT_BROWSERS_PATH && existsSync(`${CACHE}/ffmpeg-1011`)) {
  mkdirSync(LOCAL, { recursive: true });
  for (const rev of ["1011", "1012", "1013", "1014"]) {
    const link = `${LOCAL}ffmpeg-${rev}`;
    if (!existsSync(link)) symlinkSync(`${CACHE}/ffmpeg-1011`, link);
  }
  process.env.PLAYWRIGHT_BROWSERS_PATH = LOCAL;
}

const { chromium } = await import("playwright");

export function launch() {
  const executablePath = process.env.CHROME_PATH ?? (existsSync(CHROME) ? CHROME : undefined);
  return chromium.launch({ executablePath, headless: true });
}
