// Record the app scenes of the Neev intro against the showcase data.
// Run: node record.mjs [scene-id ...]   (no ids: all scenes, in order)
// Scenes 04, 07 and 08 change the data. Before a full new run, restore the showcase database
// (see README.md).
import { recordScene } from "./lib.mjs";

const YARD = { email: "vikas@example.test", api: process.env.YARD_API_URL ?? "http://localhost:8012" };

const row = (page, text) => page.locator("tr", { hasText: text }).first();
const optionLabel = async (select, part) => {
  await select.locator("option", { hasText: part }).first().waitFor({ state: "attached", timeout: 10000 });
  const labels = await select.locator("option").allTextContents();
  const hit = labels.find((l) => l.includes(part));
  if (!hit) throw new Error(`No option with "${part}" in ${labels.join(" | ")}`);
  return hit;
};

const scenes = {
  // You set up Neev once: company and GST, yards, people and roles.
  "03-setup": {
    path: "/settings",
    async run(h) {
      const { page } = h;
      await h.move(315, 142);
      await h.sleep(1800);
      await h.move(248, 274);
      await h.sleep(1400);
      await h.click(page.getByRole("tab", { name: "Locations" }), { after: 2200 });
      await h.click(page.getByRole("tab", { name: "Users" }), { after: 3200 });
      await h.move(525, 300);
      await h.sleep(1200);
    },
  },

  // Suppliers, transporters, customers; items the way the trade knows them. Live: a new AAC size.
  "04-masters": {
    path: "/parties",
    async run(h) {
      const { page } = h;
      await h.sleep(800);
      await h.click(row(page, "Kaveri"), { after: 2600 });
      await h.click(page.getByRole("link", { name: "Catalog" }), { after: 1600 });
      await h.move(675, 360);
      await h.sleep(1200);
      await h.click(page.getByRole("button", { name: "New item" }), { after: 900 });
      const field = (name) => page.getByLabel(name, { exact: true });
      // The form opens with the AAC block product and the Kaveri brand chosen.
      await h.point(page.getByRole("combobox", { name: "Product" }));
      await h.sleep(500);
      await h.point(page.getByRole("combobox", { name: "Brand" }));
      await h.sleep(500);
      await h.type(field("Length mm"), "600", { after: 150 });
      await h.type(field("Width mm"), "200", { after: 150 });
      await h.type(field("Height mm"), "200", { after: 250 });
      await h.type(field("Weight of one unit, kg"), "14.4", { after: 250 });
      await h.type(field("Normal loss %"), "1", { after: 500 });
      await h.click(page.getByRole("button", { name: "Save item" }), { after: 2600 });
    },
  },

  // A purchase order: what, at what rate, and whether freight and unloading are in the rate.
  "05-order": {
    path: "/purchasing/orders",
    async run(h) {
      const { page } = h;
      await h.click(page.getByRole("tab", { name: /^All/ }), { after: 900 });
      await h.click(row(page, "PO/26-27/0007"), { after: 2400 });
      await h.move(1275, 390);
      await h.scroll(500, { at: [1275, 450] });
      await h.sleep(2500);
    },
  },

  // Every truck is a trip.
  "06-trip": {
    path: "/logistics/trips",
    async run(h) {
      const { page } = h;
      await h.click(row(page, "TRP/26-27/0014"), { after: 2000 });
      await h.move(1275, 420);
      await h.scroll(400, { at: [1275, 450] });
      await h.sleep(2200);
    },
  },

  // The yard team on a phone: pick the truck, count, mark damage, save, see the landed cost, submit.
  "07-receipt": {
    path: "/purchasing/receipts",
    phone: true,
    user: YARD,
    async run(h) {
      const { page } = h;
      await h.click(page.getByRole("button", { name: "New receipt" }), { after: 1200 });
      await h.click(page.getByText("TRP/26-27/0014").first(), { after: 1500 });
      await h.type(page.getByLabel("Document number", { exact: true }), "MAC/INV/4630", { after: 400 });
      await h.click(page.getByRole("button", { name: "All received" }), { after: 900 });
      for (const item of ["AAC", "BJM"]) {
        const card = page.locator("li", { hasText: item }).first();
        const line = card.getByLabel("Order line");
        await h.select(line, await optionLabel(line, "PO/26-27/0007"), { after: 500 });
      }
      const first = page.locator("li", { hasText: "AAC" }).first();
      await h.type(first.getByLabel("Accepted"), "786", { after: 300 });
      await h.type(first.getByLabel("Damaged"), "14", { after: 600 });
      await h.click(page.getByRole("button", { name: "Save", exact: true }), { after: 2500 });
      // The landed cost and the claim question appear after the save.
      const claim = page.getByLabel("Claim on").first();
      await claim.waitFor({ timeout: 15000 });
      await h.point(claim);
      await h.sleep(600);
      await h.select(claim, "Supplier", { after: 900 });
      const cost = page.getByText("Landed cost", { exact: true }).last();
      if (await cost.count()) {
        await h.point(cost);
        await h.sleep(2500);
      }
      await h.click(page.getByRole("button", { name: "Save and submit" }), { after: 3000 });
    },
  },

  // The director: one queue, problems marked, a decision with a reason.
  "08-approvals": {
    path: "/approvals",
    async run(h) {
      const { page } = h;
      await h.move(525, 225);
      await h.sleep(1500);
      await h.click(page.getByRole("button", { name: /GRN\/26-27\/0013/ }), { after: 2600 });
      await h.click(page.getByRole("button", { name: "Approve with override" }), { after: 700 });
      await h.type(page.locator("#reason"), "Breakage checked with the driver. Claim raised on Mulshi.", {
        after: 600,
      });
      await h.click(page.getByRole("button", { name: "Approve with override" }).last(), { after: 2800 });
    },
  },

  // Accounts: a bill with a rate difference; claims until settled or written off.
  "09-accounts": {
    path: "/purchasing/bills",
    async run(h) {
      const { page } = h;
      await h.click(page.getByRole("tab", { name: /^All/ }), { after: 800 });
      await h.click(row(page, "SBL/26-27/0002"), { after: 3200 });
      await h.scroll(400, { at: [1275, 450] });
      await h.sleep(1200);
      await h.click(page.getByRole("link", { name: "Claims", exact: true }), { after: 1200 });
      await h.click(page.getByRole("tab", { name: /^All/ }), { after: 800 });
      await h.click(row(page, "Kaveri"), { after: 3500 });
    },
  },
};

const ids = process.argv.slice(2);
for (const [id, scene] of Object.entries(scenes)) {
  if (ids.length && !ids.includes(id)) continue;
  await recordScene({ id, ...scene });
}
