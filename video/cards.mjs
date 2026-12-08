// Render the title cards of the Neev intro as 1920x1080 PNG files in work/cards/.
// The cards load the running app first, so they use its fonts (Roboto Flex, Roboto Mono) and colours.
// Run: APP_URL=http://localhost:3000 node cards.mjs
import { mkdirSync } from "node:fs";
import { launch } from "./browser.mjs";

const APP_URL = process.env.APP_URL ?? "http://localhost:3000";
const OUT = new URL("./work/cards/", import.meta.url).pathname;
mkdirSync(OUT, { recursive: true });

const base = `
  <style>
    .card { position: fixed; inset: 0; background: #faf9f6; color: #111; font-family: var(--font-flex), sans-serif;
            display: flex; flex-direction: column; justify-content: center; padding: 0 160px; }
    .mono { font-family: var(--font-roboto-mono), monospace; letter-spacing: 0.08em; text-transform: uppercase; }
    .word { font-size: 260px; font-weight: 900; font-stretch: 115%; letter-spacing: -0.02em; line-height: 0.9; }
    .rule { height: 6px; width: 120px; background: #2b3ae0; margin: 44px 0 36px; }
    .tag { font-size: 52px; font-weight: 450; color: #3a3833; max-width: 1300px; line-height: 1.2; }
    .small { font-size: 24px; color: #625e56; }
    .line { font-size: 72px; font-weight: 750; letter-spacing: -0.01em; line-height: 1.15; margin: 18px 0; }
    .line.dim { color: #dad7cf; }
    .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 120px; margin-top: 56px; }
    .cols h3 { font-size: 26px; margin: 0 0 24px; color: #625e56; }
    .cols li { font-size: 38px; line-height: 1.5; list-style: none; padding-left: 0; }
    .cols ul { margin: 0; padding: 0; }
    .ok::before { content: "■ "; color: #1d6b3a; font-size: 26px; vertical-align: 6px; }
    .next::before { content: "□ "; color: #2b3ae0; font-size: 26px; vertical-align: 6px; }
    .foot { position: fixed; left: 160px; right: 160px; bottom: 64px; display: flex; justify-content: space-between; }
    .phone-bezel { position: fixed; left: 340px; top: 34px; width: 489px; height: 1011px; border-radius: 56px;
                   background: #111; box-shadow: 0 30px 80px rgba(17,17,17,0.18); }
    .phone-side { position: fixed; left: 980px; right: 160px; top: 0; bottom: 0; display: flex; flex-direction: column;
                  justify-content: center; }
  </style>`;

const cards = {
  "01-title": `<div class="card">
      <div class="mono small">Introducing</div>
      <div class="word">Neev</div><div class="rule"></div>
      <div class="tag">The foundation of your building-material business.</div>
    </div>`,
  "02-problem-1": problem(1),
  "02-problem-2": problem(2),
  "02-problem-3": problem(3),
  "10-status": `<div class="card">
      <div class="mono small">Where Neev stands · December 2026</div>
      <div class="cols">
        <div><h3 class="mono">Ready today</h3><ul>
          <li class="ok">Company, yards, users and roles</li>
          <li class="ok">Parties and items</li>
          <li class="ok">Purchase orders and trips</li>
          <li class="ok">Goods receipt with landed cost</li>
          <li class="ok">Supplier bills and claims</li>
          <li class="ok">Transfers and adjustments</li>
          <li class="ok">The director's approval queue</li>
        </ul></div>
        <div><h3 class="mono">Next</h3><ul>
          <li class="next">Stock and accounts posting <span class="small">(after CA review)</span></li>
          <li class="next">Stock on hand</li>
          <li class="next">Sales and deliveries</li>
          <li class="next">Payments and receipts</li>
          <li class="next">GST registers and reports</li>
        </ul></div>
      </div>
    </div>`,
  "11-end": `<div class="card">
      <div class="word">Neev</div><div class="rule"></div>
      <div class="tag">Every truck. Every rupee.</div>
      <div class="foot mono small"><span>Contact: to be added</span><span>Sample data shown is made up</span></div>
    </div>`,
  // Background for the phone scene: a phone body; the recording goes on top of the screen area.
  "07-phone-bg": `<div class="card" style="padding:0">
      <div class="phone-bezel"></div>
      <div class="phone-side">
        <div class="mono small">At the yard</div>
        <div class="line" style="font-size:64px">The truck is counted on a phone.</div>
        <div class="tag" style="font-size:36px;margin-top:24px">Freight, normal loss and claims are worked out before anyone approves.</div>
      </div>
    </div>`,
};

function problem(n) {
  const lines = ["Trucks arrive short or broken.", "Freight and labour bills come later.", "The registers do not agree."];
  return `<div class="card">
      <div class="mono small">Every day at the yard</div>
      ${lines.map((l, i) => `<div class="line ${i < n ? "" : "dim"}">${l}</div>`).join("")}
    </div>`;
}

const browser = await launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
await page.goto(`${APP_URL}/dashboard`, { waitUntil: "networkidle" });
for (const [name, html] of Object.entries(cards)) {
  await page.evaluate((markup) => {
    document.body.innerHTML = markup;
  }, base + html);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: `${OUT}${name}.png` });
  console.log("card", name);
}
await browser.close();
