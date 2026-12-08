// Render the title cards of the Neev intro as 1920x1080 PNG files in work/cards/.
// The cards load the running app first, so they use its fonts (Roboto Flex, Roboto Mono) and colours.
// Run: APP_URL=http://localhost:3000 node cards.mjs        (LANG_CODE=hi: Hindi cards in work/cards-hi/)
import { mkdirSync } from "node:fs";
import { launch } from "./browser.mjs";

const APP_URL = process.env.APP_URL ?? "http://localhost:3000";
const HI = process.env.LANG_CODE === "hi";
const OUT = new URL(HI ? "./work/cards-hi/" : "./work/cards/", import.meta.url).pathname;

// Card text. Hindi uses a Devanagari font after the app font, and no letter spacing
// (spacing breaks the joined letters).
const T = HI
  ? {
      intro: "पेश है",
      tag: "आपके बिल्डिंग मटीरियल बिज़नेस की नींव।",
      problemHead: "यार्ड पर हर दिन",
      problem: ["ट्रक कम माल या टूटे ब्लॉक लेकर आते हैं।", "भाड़े और उतराई के बिल बाद में आते हैं।", "रजिस्टरों का हिसाब नहीं मिलता।"],
      statusHead: "नीव आज कहाँ है · दिसंबर 2026",
      ready: "आज तैयार",
      next: "आगे",
      readyItems: ["कंपनी, यार्ड, यूज़र और रोल", "पार्टी और आइटम", "पर्चेज़ ऑर्डर और ट्रिप", "लैंडेड कॉस्ट के साथ गुड्स रसीद", "सप्लायर बिल और क्लेम", "ट्रांसफ़र और एडजस्टमेंट", "डायरेक्टर की मंज़ूरी लिस्ट"],
      nextItems: ["स्टॉक और खातों में पोस्टिंग <span class=\"small\">(CA की जाँच के बाद)</span>", "स्टॉक की स्थिति", "बिक्री और डिलीवरी", "पेमेंट और वसूली", "जीएसटी रजिस्टर और रिपोर्ट"],
      end: "हर ट्रक। हर रुपया।",
      contact: "संपर्क: जल्द जोड़ा जाएगा",
      sample: "दिखाया गया डेटा नमूना है",
      phoneHead: "यार्ड पर",
      phoneLine: "ट्रक का माल फ़ोन पर गिना जाता है।",
      phoneTag: "भाड़ा, सामान्य नुकसान और क्लेम, मंज़ूरी से पहले ही तय।",
    }
  : {
      intro: "Introducing",
      tag: "The foundation of your building-material business.",
      problemHead: "Every day at the yard",
      problem: ["Trucks arrive short or broken.", "Freight and labour bills come later.", "The registers do not agree."],
      statusHead: "Where Neev stands · December 2026",
      ready: "Ready today",
      next: "Next",
      readyItems: ["Company, yards, users and roles", "Parties and items", "Purchase orders and trips", "Goods receipt with landed cost", "Supplier bills and claims", "Transfers and adjustments", "The director's approval queue"],
      nextItems: ["Stock and accounts posting <span class=\"small\">(after CA review)</span>", "Stock on hand", "Sales and deliveries", "Payments and receipts", "GST registers and reports"],
      end: "Every truck. Every rupee.",
      contact: "Contact: to be added",
      sample: "Sample data shown is made up",
      phoneHead: "At the yard",
      phoneLine: "The truck is counted on a phone.",
      phoneTag: "Freight, normal loss and claims are worked out before anyone approves.",
    };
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
    ${HI ? `.card, .mono { font-family: var(--font-flex), "Kohinoor Devanagari", "Devanagari Sangam MN", sans-serif; }
      .mono { letter-spacing: 0; text-transform: none; font-weight: 600; }
      .line { font-weight: 700; letter-spacing: 0; line-height: 1.35; }
      .tag { line-height: 1.4; }
      .small { font-size: 30px; }
      .phone-side .line { font-size: 54px !important; }` : ""}
  </style>`;

const cards = {
  "01-title": `<div class="card">
      <div class="mono small">${T.intro}</div>
      <div class="word">Neev</div><div class="rule"></div>
      <div class="tag">${T.tag}</div>
    </div>`,
  "02-problem-1": problem(1),
  "02-problem-2": problem(2),
  "02-problem-3": problem(3),
  "10-status": `<div class="card">
      <div class="mono small">${T.statusHead}</div>
      <div class="cols">
        <div><h3 class="mono">${T.ready}</h3><ul>
          ${T.readyItems.map((x) => `<li class="ok">${x}</li>`).join("")}
        </ul></div>
        <div><h3 class="mono">${T.next}</h3><ul>
          ${T.nextItems.map((x) => `<li class="next">${x}</li>`).join("")}
        </ul></div>
      </div>
    </div>`,
  "11-end": `<div class="card">
      <div class="word">Neev</div><div class="rule"></div>
      <div class="tag">${T.end}</div>
      <div class="foot mono small"><span>${T.contact}</span><span>${T.sample}</span></div>
    </div>`,
  // Background for the phone scene: a phone body; the recording goes on top of the screen area.
  "07-phone-bg": `<div class="card" style="padding:0">
      <div class="phone-bezel"></div>
      <div class="phone-side">
        <div class="mono small">${T.phoneHead}</div>
        <div class="line" style="font-size:64px">${T.phoneLine}</div>
        <div class="tag" style="font-size:36px;margin-top:24px">${T.phoneTag}</div>
      </div>
    </div>`,
};

function problem(n) {
  const lines = T.problem;
  return `<div class="card">
      <div class="mono small">${T.problemHead}</div>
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
