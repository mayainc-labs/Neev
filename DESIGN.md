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

<!-- impeccable:design-map -->
Name: Neev ERP
Colors: primary: accent #2b3ae0; neutral: paper #faf9f6; signal: critical #b3261e; primary: accent-strong #1f2bb8; neutral: leaf #ffffff; neutral: ink #111111; neutral: ink-2 #3a3833 (+12 more in the sidecar)
Fonts: Roboto Flex (display, headline, amount, body, body-strong, brand); Roboto Mono (title, label)
Spacing: gutter 20px, gutter-md 28px, cell-x 10px, control-sm 32px, control-md 40px, row 52px, rail 232px, detail-panel 400px
Radius: xs 1px, sm 2px
North Star: "Weight Is Value"
Rules:
- The One Accent Rule. Use ultramarine only for selection and for the primary action.
- The Word First Rule. A signal color always goes with a word.
- The Weight Is Value Rule. Set every amount with the Amount component.
- The Mono Label Rule. Labels are Roboto Mono caps at 11px.
- The Flat Paper Rule. Do not use box shadows, drop shadows, or gradients.
Don't:
- Don't set an amount weight by hand or change the weight scale for one screen.
- Don't convert money to a float for arithmetic.
- Don't show status with color alone.
- Don't use shadows or gradients.
- Don't use a corner radius larger than 2px.
- Don't put a kicker (a small label above a heading or a total).
- Don't put a colored stripe on one side of a row, card, notice, or nav item.
- Don't use ultramarine for links, icons, or decoration.
- Don't add a hex value outside the token list.
Do:
- Do set every amount with the Amount component, so that the same amount has the same weight on every screen.
- Do format money in Indian groups (₹1,23,45,678.00) and dates as DD-MM-YYYY with the functions in `frontend/src/lib/format.ts`.
- Do keep money as a decimal string.
- Do use ultramarine (#2b3ae0) only for selection and the primary action.
- Do show status as a boxed word.
- Do divide content with 1px rules on paper and leaf white.
- Do show the mono label "Sample data" on every screen that shows sample data.
- Do set transitions to 0ms when the user asks for reduced motion.
Map: frontend/src/lib/weight.ts
Map: frontend/src/lib/format.ts
Full: .impeccable/design-full.md (read a section when you need its detail)
