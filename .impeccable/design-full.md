---
name: Neev ERP
description: An approval-first ERP for a building-material supplier, where the weight of each amount shows its value.
colors:
  paper: "#faf9f6"
  leaf: "#ffffff"
  ink: "#111111"
  ink-2: "#3a3833"
  muted: "#625e56"
  faint: "#8a867d"
  rule: "#dad7cf"
  rule-soft: "#e7e5df"
  rail: "#111111"
  rail-text: "#bdb9b0"
  rail-label: "#8f8b82"
  rail-hover: "#1f1e1b"
  rail-active: "#2a2925"
  accent: "#2b3ae0"
  accent-strong: "#1f2bb8"
  critical: "#b3261e"
  critical-tint: "#fbeceb"
  caution: "#8a5a00"
  caution-tint: "#fbf3e2"
  done: "#1d6b3a"
typography:
  display:
    fontFamily: "Roboto Flex, ui-sans-serif, system-ui, sans-serif"
    fontSize: "64px"
    fontWeight: 900
    lineHeight: 1
    letterSpacing: "-0.02em"
    fontVariation: "'opsz' 144, 'wdth' 80"
  headline:
    fontFamily: "Roboto Flex, ui-sans-serif, system-ui, sans-serif"
    fontSize: "24px"
    fontWeight: 450
    lineHeight: 1.33
  amount:
    fontFamily: "Roboto Flex, ui-sans-serif, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 320
    lineHeight: 1.4
    fontFeature: "'tnum' 1"
    fontVariation: "'wdth' 90"
  title:
    fontFamily: "Roboto Mono, ui-monospace, monospace"
    fontSize: "18px"
    fontWeight: 500
    lineHeight: 1.55
  body:
    fontFamily: "Roboto Flex, ui-sans-serif, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.43
    fontFeature: "'tnum' 1"
  body-strong:
    fontFamily: "Roboto Flex, ui-sans-serif, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 650
    lineHeight: 1.43
  label:
    fontFamily: "Roboto Mono, ui-monospace, monospace"
    fontSize: "11px"
    fontWeight: 500
    lineHeight: 1.45
    letterSpacing: "0.12em"
  brand:
    fontFamily: "Roboto Flex, ui-sans-serif, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 900
    letterSpacing: "-0.01em"
    fontVariation: "'wdth' 115"
rounded:
  xs: "1px"
  sm: "2px"
spacing:
  gutter: "20px"
  gutter-md: "28px"
  cell-x: "10px"
  control-sm: "32px"
  control-md: "40px"
  row: "52px"
  rail: "232px"
  detail-panel: "400px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.leaf}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.sm}"
    padding: "0 16px"
    height: "{spacing.control-md}"
  button-primary-hover:
    backgroundColor: "{colors.accent-strong}"
  button-secondary:
    backgroundColor: "{colors.leaf}"
    textColor: "{colors.ink}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.sm}"
    padding: "0 16px"
    height: "{spacing.control-md}"
  button-secondary-hover:
    backgroundColor: "{colors.paper}"
  button-quiet:
    textColor: "{colors.ink}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.sm}"
    padding: "0 12px"
    height: "{spacing.control-sm}"
  button-danger:
    backgroundColor: "{colors.leaf}"
    textColor: "{colors.critical}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.sm}"
    padding: "0 16px"
    height: "{spacing.control-md}"
  button-danger-hover:
    backgroundColor: "{colors.critical-tint}"
  status-mark:
    textColor: "{colors.ink}"
    rounded: "{rounded.xs}"
    padding: "0 8px"
    height: "24px"
  status-mark-flag:
    textColor: "{colors.critical}"
    rounded: "{rounded.xs}"
    padding: "0 8px"
    height: "24px"
  status-mark-posted:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.leaf}"
    rounded: "{rounded.xs}"
    padding: "0 8px"
    height: "24px"
  checkbox:
    backgroundColor: "{colors.leaf}"
    rounded: "{rounded.xs}"
    size: "16px"
  checkbox-checked:
    backgroundColor: "{colors.accent}"
  nav-item:
    backgroundColor: "{colors.rail}"
    textColor: "{colors.rail-text}"
    padding: "0 20px"
    height: "{spacing.control-md}"
  nav-item-hover:
    backgroundColor: "{colors.rail-hover}"
    textColor: "{colors.leaf}"
  nav-item-active:
    backgroundColor: "{colors.rail-active}"
    textColor: "{colors.leaf}"
  nav-count:
    backgroundColor: "{colors.leaf}"
    textColor: "{colors.ink}"
    rounded: "{rounded.xs}"
    padding: "0 6px"
  tab:
    textColor: "{colors.ink-2}"
    padding: "0 12px"
    height: "{spacing.control-md}"
  tab-active:
    textColor: "{colors.ink}"
  input-text:
    backgroundColor: "{colors.leaf}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "8px 12px"
  table-row:
    height: "{spacing.row}"
  table-row-open:
    backgroundColor: "{colors.leaf}"
  wait-bar:
    backgroundColor: "{colors.ink}"
    height: "6px"
---

# Design System: Neev ERP

## Overview

**Creative North Star: "Weight Is Value"**

Each amount on the screen is a type specimen of money. One variable grotesk, Roboto Flex, sets every figure. The weight axis of the font is bound to the size of the amount on one fixed log scale. Thus the largest commitments find the eye before a badge or a color does. The world rejects the category default of equal-weight rows with colored status pills.

The ground is warm paper. The shell is an ink rail. One ultramarine accent marks selection and the primary action. Hairline rules (1px) divide the content. Corners are almost square (2px or less). Fills are flat. Labels are small tracked mono caps. Status is a word in a hairline box. Time that a document waits is an ink bar of exact length.

The density is high, because the director and the accountants use these screens many times each day. Rows are 52px. The detail panel opens beside the list on a wide screen and replaces the list on a phone.

**Key Characteristics:**
- Amount weight comes from amount value (wght 320 at ₹5,000 or less, wght 900 at ₹5,00,000 or more, log scale).
- Paper ground, ink rail, one ultramarine accent.
- Hairline rules, radius 2px or less, flat fills, no shadows.
- Roboto Flex for all text that people read. Roboto Mono for labels, document numbers, and the wght readout.
- Status is a boxed word. Color never carries status alone.
- Indian number format (₹1,23,45,678.00) and DD-MM-YYYY dates.

### Future (not shipped)

These ideas came from the finish review. They are not in the build. Do not treat them as rules until a build ships them.
- A weight-axis ramp (wght 320 to 900) with a marker at the total.
- Weight motion when an amount changes value.
- Board-style vertical hairline columns in tables.

## Colors

The palette is warm paper and ink with one cold ultramarine accent and three signal colors.

### Primary
- **Ultramarine** (accent): the selection color and the primary action color. It fills the primary button, the checked checkbox, the active tab underline, the focus outline, and the text selection.
- **Deep Ultramarine** (accent-strong): the hover fill of the primary button.

### Neutral
- **Warm Paper** (paper): the page ground and the fixed bulk bar.
- **Leaf White** (leaf): raised content. The detail panel, the open row, the hover row, and the inputs use it.
- **Ink** (ink): body text, the rail, the table header rule, the open-row outline, and the wait bar.
- **Soft Ink** (ink-2): secondary text and the input border.
- **Stone** (muted): notes, column labels, and counts. The contrast is 6.0:1 on paper.
- **Pale Stone** (faint): decorative text and text of 14px bold or larger only. The wght readout uses it.
- **Hairline** (rule): section rules and control borders.
- **Soft Hairline** (rule-soft): row rules and skeleton blocks.
- **Rail Ink** (rail), **Rail Text** (rail-text), **Rail Hover** (rail-hover), **Rail Active** (rail-active): the shell rail and its item states.

### Signal
- **Brick Red** (critical) with **Brick Wash** (critical-tint): flags, the reject action, field errors.
- **Ochre** (caution) with **Ochre Wash** (caution-tint): returned documents and partial results.
- **Ledger Green** (done): a message that confirms a completed action.

### Named Rules
**The One Accent Rule.** Use ultramarine only for selection and for the primary action. Do not use it for links, icons, headings, or decoration.

**The Word First Rule.** A signal color always goes with a word. A colored dot, fill, or border without text is not a status.

## Typography

**Display Font:** Roboto Flex (with ui-sans-serif, system-ui)
**Body Font:** Roboto Flex (with ui-sans-serif, system-ui)
**Label/Mono Font:** Roboto Mono (with ui-monospace)

**Character:** One variable grotesk carries every reading voice. Its weight axis carries value, and its width axis compresses large figures. The mono face gives labels and document numbers a ledger feel.

The site loads Roboto Flex with the opsz and wdth axes. All numerals are tabular.

### Hierarchy
- **Display** (weight from the scale, 64px on desktop and 40px on a phone, line height 1, wdth 80, opsz 144): the total amount that waits. One for each page, at the top.
- **Headline** (450, 24px on desktop and 18px on a phone): the sentence beside the total, in Stone.
- **Amount** (weight from the scale, 17px, wdth 90, tabular): each amount in a list row.
- **Title** (Roboto Mono 500, 18px): the document number at the top of the detail panel. Document numbers in rows use Roboto Mono 500 at 13px.
- **Body** (400, 14px, line height 20px): text, facts, notes, and messages.
- **Body strong** (650, 14px): button text, empty-state and error headings.
- **Label** (Roboto Mono 500, 11px, line height 16px, 0.12em tracking, uppercase): column headings, rail group names, table captions, the wght readout, and the sample data label.
- **Brand:** show the approved logo mark beside the SVG wordmark in the desktop rail. Show only the mark on phones.

### Named Rules
**The Weight Is Value Rule.** Set every amount with the Amount component. It applies the fixed scale in `frontend/src/lib/weight.ts`. The display total is the one exception: it applies the same scale directly at display size. Do not set an amount weight by hand, and do not change the scale for one screen.

**The Mono Label Rule.** Labels are Roboto Mono caps at 11px. Do not put a label above a heading or a total as a kicker.

## Layout

The shell is a fixed ink rail (232px) on screens of 1024px and wider. Below 1024px, the rail becomes a 48px top bar with a full-screen drawer.

The work area has three rows: a header, the content, and a fixed foot bar. Page padding is 20px, and 28px from 768px.

- **Header:** the display total, the headline sentence, one line of muted context, then type tabs and a sort control. A hairline rule closes the header.
- **List:** a dense table from 768px. Rows are 52px with 10px cell padding. Below 768px, the table becomes a list of stacked items with 44px touch targets for each checkbox.
- **Detail panel:** 400px wide beside the list from 1280px. At 1280px and wider, the first document opens when the page loads. Below 1280px, the panel covers the list and has a "Back to queue" bar.
- **Columns drop by the width of the list, not the window.** The table is a size container. The Waiting column appears at 672px, Status at 896px, and By at 1024px.
- **Foot bar:** fixed at the bottom, minimum 56px, with an ink rule at the top. It shows the selection count, the selection total, the bulk actions, and the sample data label.

Rules divide content. Cards do not.

## Elevation & Depth

The system is flat. There are no shadows. Depth comes from tone and line: leaf white on warm paper, a 1px ink outline on the open row, and an opacity of 70% on the other rows while a row is open. The sticky header bars and the foot bar use a solid fill and a rule, not a shadow.

### Named Rules
**The Flat Paper Rule.** Do not use box shadows, drop shadows, or gradients. Show a raised item with leaf white, an ink outline, or a rule.

## Shapes

Corners are almost square. Controls, notices, and inputs use 2px. Status marks, checkboxes, and the rail count use 1px. Borders are 1px hairlines. The active tab has a 2px ultramarine underline. Rules in ink (1px) mark the table header and the foot bar. The wait bar is a 6px ink bar with square ends.

## Components

### Buttons
Firm, flat, almost square controls.
- **Shape:** almost square corners (2px), 1px border.
- **Primary:** ultramarine fill, white text, 650 weight. Height 40px, or 32px for the small size. Use one primary button in each action group.
- **Secondary:** leaf white fill, ink border, ink text. Hover fill is paper.
- **Quiet:** no fill and no border. A hairline border appears on hover. Use it for Cancel, Back, and Clear.
- **Danger:** leaf white fill, Brick Red border and text. Hover fill is Brick Wash.
- **Hover / Focus:** color change in 150ms. Focus is a 2px ultramarine outline at 2px offset.
- **Busy:** the `pending` prop disables the button, sets `aria-busy`, and shows `pendingLabel`.
- **Disabled:** 45% opacity, cursor not allowed.

### Status Mark
- **Style:** a word in a 1px box, 24px high, 12px text at weight 700, 1px corners.
- **Tones:** Pending and Approved are ink. Returned is Ochre. Rejected is Brick Red. Posted is ink fill with white text. Reversed is Stone with a line through the word.
- **Flag:** a flag such as "Over credit limit" replaces the status word, in Brick Red.
- **Lists:** do not show the routine "Pending" word in a list of pending documents. Show only a flag or a non-routine status. The detail panel shows the status word.

### Wait Bar
- **Style:** an ink bar, 6px high, 3px for each hour of wait, with a minimum of 2px. Above 48 hours, the bar stops at 144px and adds a 4px end block.
- **Text:** the wait time follows the bar in 13px Soft Ink ("40 min", "6 h", "2 d 3 h").

### Amount
- **Style:** Indian money format with two decimals, tabular numerals, weight from the fixed log scale. The weight changes in 300ms.
- **Readout:** the document total in the detail panel shows "wght N" under the amount in a Pale Stone label.

### Checkbox
- **Style:** 16px square, 1px corners, Soft Ink border, leaf white fill.
- **Checked:** ultramarine fill and border with a white tick. Partly checked shows a white dash.

### Inputs / Fields
- **Style:** leaf white fill, 1px Soft Ink border, 2px corners, 8px by 12px padding, 14px text.
- **Focus:** 2px ultramarine outline. The caret is ultramarine.
- **Error:** the border becomes Brick Red, and a Brick Red message under the field explains the fix.
- **Select:** 32px high, Hairline border.

### Navigation
- **Rail:** ink fill, 232px. The brand sits at the top. Module names are 14px with a 16px line icon. Group names (Trade, Books) are mono labels.
- **States:** the default text is Rail Text. Hover fills Rail Hover with white text. The active item fills the full row with Rail Active and sets the text to white at weight 750. There is no side stripe.
- **Not built:** a module that is not ready shows at 50% opacity with no link.
- **Count:** a white box with ink text, 1px corners, for the number of documents that wait.
- **Phone:** a 48px ink top bar with a menu button that opens the rail as a full-screen drawer.

### Tabs
- **Style:** 40px high, 14px text. The inactive tab is Soft Ink at weight 450. The active tab is ink at weight 750 with a 2px ultramarine underline. Each tab shows its count in Stone.

### Notices
- **Style:** a 1px box with 2px corners. A confirmation uses a Ledger Green border and text. A partial result uses an Ochre border, Ochre Wash fill, and Ochre text. A flag in the detail panel uses Brick Red on Brick Wash with an alert icon.

### Approval Queue Row
- **Default:** 52px high with a Soft Hairline rule under it.
- **Hover:** leaf white fill.
- **Open:** leaf white fill with a 1px ink outline. The other rows go to 70% opacity. The change takes 200ms.

### Sample Data Label
- **Style:** the mono label "Sample data" in Stone, at the right end of the foot bar. Every screen that shows sample data must show this label.

## Do's and Don'ts

### Do:
- **Do** set every amount with the Amount component, so that the same amount has the same weight on every screen.
- **Do** format money in Indian groups (₹1,23,45,678.00) and dates as DD-MM-YYYY with the functions in `frontend/src/lib/format.ts`.
- **Do** keep money as a decimal string. Add and compare money with `sumMoney` and `compareMoney`.
- **Do** use ultramarine (#2b3ae0) only for selection and the primary action.
- **Do** show status as a boxed word. Give each signal color a word.
- **Do** divide content with 1px rules on paper and leaf white.
- **Do** show the mono label "Sample data" on every screen that shows sample data.
- **Do** set transitions to 0ms when the user asks for reduced motion.

### Don't:
- **Don't** set an amount weight by hand or change the weight scale for one screen.
- **Don't** convert money to a float for arithmetic.
- **Don't** show status with color alone. Don't show the routine "Pending" word in a list of pending documents.
- **Don't** use shadows or gradients.
- **Don't** use a corner radius larger than 2px. Don't use pills.
- **Don't** put a kicker (a small label above a heading or a total).
- **Don't** put a colored stripe on one side of a row, card, notice, or nav item. Show an active nav item with a full-row fill.
- **Don't** use ultramarine for links, icons, or decoration.
- **Don't** add a hex value outside the token list.
