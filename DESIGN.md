---
name: CGU Mail Copilot
description: A professional mail client that turns each university email into an action card.
colors:
  canvas: "#f5f6f8"
  surface: "#ffffff"
  surface-2: "#f7f8fa"
  surface-3: "#eef0f3"
  line: "#e3e6ea"
  line-strong: "#cfd4da"
  ink: "#1b1f24"
  ink-2: "#424852"
  ink-3: "#626a75"
  accent: "#0f6cbd"
  accent-hover: "#0c5ca3"
  accent-soft: "#e8f1fb"
  accent-ink: "#0b4f8a"
  high: "#c50f1f"
  high-ink: "#a10d1a"
  high-soft: "#fdecee"
  medium: "#d68a00"
  medium-ink: "#8a5800"
  medium-soft: "#fff4dc"
  low: "#8a929c"
  ok: "#1f7a4d"
  ok-soft: "#e7f4ec"
typography:
  headline:
    fontFamily: "'Segoe UI Variable Text', 'Segoe UI', -apple-system, BlinkMacSystemFont, 'SF Pro Text', system-ui, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Thonburi', 'Leelawadee UI', 'Noto Sans Thai', sans-serif"
    fontSize: "22px"
    fontWeight: 650
    lineHeight: 1.3
    letterSpacing: "-0.012em"
  title:
    fontFamily: "'Segoe UI Variable Text', 'Segoe UI', -apple-system, BlinkMacSystemFont, 'SF Pro Text', system-ui, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Thonburi', 'Leelawadee UI', 'Noto Sans Thai', sans-serif"
    fontSize: "18px"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  title-sm:
    fontFamily: "'Segoe UI Variable Text', 'Segoe UI', -apple-system, BlinkMacSystemFont, 'SF Pro Text', system-ui, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Thonburi', 'Leelawadee UI', 'Noto Sans Thai', sans-serif"
    fontSize: "15.5px"
    fontWeight: 650
    lineHeight: 1.35
  body:
    fontFamily: "'Segoe UI Variable Text', 'Segoe UI', -apple-system, BlinkMacSystemFont, 'SF Pro Text', system-ui, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Thonburi', 'Leelawadee UI', 'Noto Sans Thai', sans-serif"
    fontSize: "14.5px"
    fontWeight: 400
    lineHeight: 1.5
  body-reading:
    fontFamily: "'Segoe UI Variable Text', 'Segoe UI', -apple-system, BlinkMacSystemFont, 'SF Pro Text', system-ui, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Thonburi', 'Leelawadee UI', 'Noto Sans Thai', sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.7
  label:
    fontFamily: "'Segoe UI Variable Text', 'Segoe UI', -apple-system, BlinkMacSystemFont, 'SF Pro Text', system-ui, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Thonburi', 'Leelawadee UI', 'Noto Sans Thai', sans-serif"
    fontSize: "13.5px"
    fontWeight: 600
    lineHeight: 1.4
  caption:
    fontFamily: "'Segoe UI Variable Text', 'Segoe UI', -apple-system, BlinkMacSystemFont, 'SF Pro Text', system-ui, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Thonburi', 'Leelawadee UI', 'Noto Sans Thai', sans-serif"
    fontSize: "12px"
    fontWeight: 600
    lineHeight: 1.4
    fontFeature: "'tnum'"
  mono:
    fontFamily: "ui-monospace, 'SF Mono', 'Cascadia Code', Consolas, monospace"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.7
rounded:
  hair: "3px"
  pin: "4px"
  control: "6px"
  card: "8px"
  pill: "999px"
spacing:
  xs: "6px"
  sm: "8px"
  md: "12px"
  section: "18px"
  card: "22px"
  page: "32px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "0 13px"
    height: "34px"
    typography: "{typography.label}"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  button-primary-active:
    backgroundColor: "{colors.accent-ink}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 13px"
    height: "34px"
  button-secondary-hover:
    backgroundColor: "{colors.surface-2}"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 13px"
    height: "34px"
  button-ghost-hover:
    backgroundColor: "{colors.surface-3}"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "7px 11px"
    height: "36px"
    typography: "{typography.body}"
  chip:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.pill}"
    padding: "0 11px"
    height: "30px"
  chip-selected:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent-ink}"
  nav-item:
    backgroundColor: "transparent"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.control}"
    padding: "0 10px"
    height: "36px"
  nav-item-active:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent-ink}"
  list-row:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    padding: "12px 16px 12px 14px"
  list-row-selected:
    backgroundColor: "{colors.accent-soft}"
  badge:
    backgroundColor: "{colors.surface-3}"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.pill}"
    padding: "0 8px"
    height: "22px"
    typography: "{typography.caption}"
  badge-soon:
    backgroundColor: "{colors.medium-soft}"
    textColor: "{colors.medium-ink}"
  badge-overdue:
    backgroundColor: "{colors.high-soft}"
    textColor: "{colors.high-ink}"
  badge-done:
    backgroundColor: "{colors.ok-soft}"
    textColor: "{colors.ok}"
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "20px 22px"
  citation-pin:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.pin}"
    padding: "0 6px"
    height: "20px"
---

# Design System: CGU Mail Copilot

## Overview

**Creative North Star: "The Triage Desk"**

The system is a professional mail client executed straight, measured against Outlook on the web and Linear. A cool neutral canvas holds white panes separated by hairlines; a single blue marks where the student is and what they can do next. Everything else is ink in three strengths. Nothing on screen is decorative: the only color that is not navigation or action is the priority and deadline signal, and that signal always travels with a shape or a word.

Density is a working density. Rows are compact (12px vertical padding, 14.5px subjects clamped to two lines), the list pane is a fixed 340 to 420px column, and the reading pane turns one email into a single action card whose sections are divided by hairlines rather than boxed separately. Type is the operating system's own UI face, with CJK and Thai OS fonts in the stack, because the mail is Traditional Chinese and the reading language may be Vietnamese, Thai or English; tabular figures keep dates and counts aligned.

The world explicitly refuses decorative metaphor, gradients used as surface, hero banners and metric-card rows. It replaced an earlier notice-board direction; none of that world's paper, seals or stamps carry forward except the component name `Seal`, which now renders a plain priority mark.

**Key Characteristics:**
- Cool neutral canvas (#f5f6f8 family), white working surfaces, 1px hairlines.
- One accent blue for selection, primary action, links, focus and counts that need attention.
- Red and amber are priority and deadline signals only, never decoration.
- System UI typeface with multilingual OS fallbacks; headings at weight 650, not 700.
- Flat at rest; shadow only for lifted state (selected segment) and the sticky reader bar's blur.
- Gently rounded: 6px controls, 8px cards, full pills for badges and chips.

## Colors

A cool, near-colorless neutral ramp with one Outlook-family blue and a strictly semantic red, amber and green.

### Primary
- **Mail Blue** (accent): the only brand color. Primary buttons, the active nav item and view tab underline, the selected row tint, focus rings, links, the caret, checkboxes and range inputs, unread or due counts, and the brand mark and favicon tile.
- **Pressed Blue** (accent-hover): hover on primary buttons; Settings' ghost-button text.
- **Blue Ink** (accent-ink): text on blue-tinted backgrounds (active nav, selected chip, citation pin, selected view tab) and the active state of primary buttons.
- **Selection Wash** (accent-soft): background of the selected row, active nav item, pressed chip, info callout and citation pins.

### Secondary
- **Overdue Red** (high), **Red Ink** (high-ink), **Red Wash** (high-soft): High priority marks, overdue badges and the overdue deadline block. The same values serve as the danger tokens (`--danger`, `--danger-soft`) for destructive buttons and error callouts.
- **Due-Soon Amber** (medium), **Amber Ink** (medium-ink), **Amber Wash** (medium-soft): Medium priority marks, due-soon badges, the unsaved-changes dot and the matched-term highlight in Ask AI sources. Amber ink doubles as `--warn`.

### Tertiary
- **Done Green** (ok) and **Done Wash** (ok-soft): the Done badge, completed step counters, readiness checks and success callouts. Never a priority color.

### Neutral
- **Canvas** (canvas): app background and the reading pane behind the action card.
- **Surface** (surface): list pane, cards, inputs, buttons, tab bar.
- **Sidebar Gray** (surface-2): left nav, search field at rest, deadline block, card headers, file rows.
- **Well Gray** (surface-3): neutral badges, counts, segmented-control track, ghost and nav hover.
- **Hairline** (line): every divider and card border.
- **Control Edge** (line-strong): input and secondary-button borders, scrollbar thumbs, dashed answer footers.
- **Ink** (ink), **Ink 2** (ink-2), **Ink 3** (ink-3): primary text, secondary text and labels, metadata and placeholders-adjacent hints. Ink 3 is the faintest text color in use.
- **Low Gray** (low): the hollow ring of a Low priority mark only.

### Named Rules
**The One Blue Rule.** Blue means "you are here" or "do this". It is never used to decorate a heading, illustrate a category or fill a card.

**The Signal-Only Red Rule.** Red appears only for High priority, overdue, destructive actions and errors. If a screen shows red, something is actually late or dangerous.

**The Shape-Plus-Color Rule.** Priority is never color alone: High is a filled square, Medium a filled circle, Low a hollow ring, and the labelled form adds the word.

### Themes: Light, Dark, System
The student picks Light, Dark or System with the labelled Appearance switch at the top of Settings. The choice is stored per device in `localStorage` (`cgu_theme`), and an inline script in `index.html` applies it before first paint so the page never flashes. System sets no `data-theme` and follows `prefers-color-scheme`. Light and Dark set `data-theme` on `<html>`. Both themes use the same role tokens; only their values change (`:root[data-theme='dark']` and the matching `prefers-color-scheme: dark` block in `index.css`).

- **Dark neutrals:** canvas `#141619`, surface `#1c1f23`, surface-2 `#212429`, surface-3 `#2a2e34`, lines `#31363d` / `#40464f`, ink `#e9ebee` / `#c3c8cf` / `#9aa1ab`.
- **Accent split:** `--accent` (`#4ea4f2` in dark) is for text, rings and links. `--accent-fill` (`#1d74c7` in dark, `#0f6cbd` in light) is for primary buttons and count badges, so white text keeps its contrast.
- **Status colors lift in dark:** High `#e5484d`, Medium `#e0a33a`, done `#46b37f`. Their soft fills become deep tints (`#3a1b1e`, `#372a13`, `#16302a`).
- **Native controls follow the theme:** `color-scheme` is set per theme, so scrollbars, checkboxes and date pickers match.
- **No raw colors in components:** every tone (callout lines, focus ring, selection, console log) is a token with a light and a dark value.

## Typography

**Display Font:** none; the system has no display tier.
**Body Font:** Segoe UI Variable Text / Segoe UI on Windows, SF Pro Text on macOS (with system-ui, then PingFang TC, Microsoft JhengHei, Noto Sans TC, Thonburi, Leelawadee UI, Noto Sans Thai).
**Label/Mono Font:** ui-monospace, SF Mono, Cascadia Code, Consolas, for the fetch log, variables and inline code.

**Character:** The OS's own UI face, so the app reads like a native mail client on the student's machine and Chinese, Thai and Vietnamese render in fonts the OS already tunes. Hierarchy comes from size steps and a 650 semibold, not from a second family.

### Hierarchy
- **Headline** (650, 22px, 1.3, -0.012em): page titles and the action-card subject; drops to 19 to 20px under 960px.
- **Title** (650, 18px, 1.25, -0.01em): pane titles (Inbox list head) and section titles in Ask AI and Digest.
- **Title Small** (650, 15.5px): card titles and settings section heads; 14px at 650 for in-card section heads ("What you need to do", "Summary").
- **Body** (400, 14.5px, 1.5): base text, inputs, row subjects (at 600), action-card text at 1.65.
- **Body Reading** (400, 15px, 1.7, max 72ch): rendered AI answers and digest prose.
- **Label** (600, 13.5px): form labels, row sender, fact terms, chips, segmented buttons.
- **Caption** (600, 12px, tabular): badges, counts, citation pins, deadline label at 12.5px.

### Named Rules
**The 650 Rule.** Headings and emphasis use weight 650; 600 is for labels and row text; 400 for reading. Weight 700 and above is not part of the ramp.

**The Tabular Dates Rule.** Any date, count, time or email ID uses tabular figures so columns of dates do not jitter.

## Layout

The shell is a two-column grid: a 236px left nav on Sidebar Gray and a scrolling stage. Inbox splits the stage into a list pane (340 to 420px, 300 to 360px under 1180px) and a reading pane on Canvas whose action card centers at a max of 860px. Other pages use a page frame with 26px top and 32px side padding, max 1360px, with a headline and a 68ch lede, then a two-column work area (form or options column of 320 to 420px plus a main column, 24 to 28px gap) that collapses to one column under about 1100px.

Spacing is a working rhythm rather than a token scale: 6 to 8px between inline items, 10 to 12px inside rows and between list items, 18px between card sections, 20 to 22px card padding, 32px page gutters. Under 960px the Inbox list and reader take turns (reader full screen with Back); under 860px the left nav is replaced by a 60px bottom tab bar with five items, and page padding tightens to 18px 16px. The reader bar and Settings save bar are sticky.

## Elevation & Depth

Flat by default. Depth is carried by tone (Canvas behind white surfaces, Sidebar Gray for chrome) and 1px hairlines. Shadows exist as tokens but are used sparingly: the small shadow lifts the selected segment in a segmented control and one Digest callout card. The sticky reader bar uses a 94% Canvas fill with an 8px backdrop blur so content scrolls under it legibly. The Fetch log is the one dark surface (ink background) because it is a console.

### Shadow Vocabulary
- **Lift** (`box-shadow: 0 1px 2px rgba(16, 24, 40, 0.06), 0 1px 3px rgba(16, 24, 40, 0.05)`): the selected option in a segmented control; a callout card that needs to read as raised.
- **Raised** (`box-shadow: 0 4px 12px -2px rgba(16, 24, 40, 0.1), 0 2px 4px -2px rgba(16, 24, 40, 0.06)`): defined for menus and popovers; not used by any shipped component yet.
- **Pop** (`box-shadow: 0 12px 32px -8px rgba(16, 24, 40, 0.22), 0 4px 8px -4px rgba(16, 24, 40, 0.08)`): defined for dialogs; not used by any shipped component yet.

### Named Rules
**The Hairline-Not-Shadow Rule.** Separate things with a 1px line or a tonal step. A shadow means the element is lifted above its neighbours by state, not that it is important.

## Shapes

Gently rounded and consistent. Controls (buttons, inputs, selects, nav items, file rows, callouts) use a 6px radius; cards, the deadline block, filter tray and digest list use 8px; badges, counts, chips and example questions are full pills (radius half their height); citation pins are 4px; inline code and matched terms 3px. The brand mark and favicon are a 7px-rounded blue tile with a white envelope. Priority marks are geometric: a 2px-rounded square, a circle, a 2px ring. Selected view tabs get a 2px accent underline that sits on the pane's hairline. Lists inside one card are joined, separated by hairlines, with the card clipping its corners.

## Components

### Buttons
Quiet, compact, clearly clickable.
- **Shape:** gently rounded (6px), 34px tall, 13px side padding; small 30px, large 40px.
- **Primary:** Mail Blue fill, white 14px/600 text. Hover Pressed Blue, active Blue Ink.
- **Secondary (default):** white with a Control Edge border and ink text; hover Sidebar Gray with a slightly darker border, active Well Gray.
- **Ghost:** transparent, no border; hover Well Gray.
- **Danger:** red text on white with a pale red border, hover Red Wash; a solid red variant confirms deletion.
- **Icon button:** 32px square, transparent, ink-2 icon, Well Gray on hover.
- **Focus:** 2px Mail Blue outline at 2px offset. Disabled at 50% opacity. Transitions are 120ms ease-out on background, border and color.

### Chips
- **Style:** white pill, 30px tall, Control Edge border, ink-2 13.5px/600 text.
- **State:** pressed uses Selection Wash with a light blue border and Blue Ink text. Used as toggle filters (Digest priority and type).

### Badges
- **Style:** 22px pills in Well Gray with ink-2 12px/600 text: due dates, type labels, demo tag, counts.
- **State:** due soon in Amber Wash and Amber Ink; overdue in Red Wash and Red Ink; Done in Done Wash and green with a check icon. A relative phrase ("in 4 days") follows at weight 500.

### Cards / Containers
- **Corner Style:** 8px.
- **Background:** Surface, on Canvas.
- **Shadow Strategy:** none at rest (see Elevation & Depth).
- **Border:** 1px Hairline.
- **Internal Padding:** 20px 22px, 16px on phones. Card headers sit on Sidebar Gray with a hairline below.

### Inputs / Fields
- **Style:** white, 1px Control Edge border, 6px radius, 36px tall, 7px 11px padding, 14.5px text; the search field rests on Sidebar Gray with a leading icon and turns white on focus. Selects carry an inline chevron.
- **Focus:** border turns Mail Blue with a 3px 18% blue ring; no outline.
- **Labels:** 13.5px/600 ink-2 above, hints 13px ink-3 below.

### Segmented control
A Well Gray track with 2px padding; options are 30px, 5px radius, ink-2 text. The selected option becomes a white tile with ink text and the Lift shadow. Used for reading-language and range toggles.

### Navigation
- **Desktop:** 36px nav items on Sidebar Gray, 14px/500 ink-2 with a leading line icon; hover Well Gray; current page Selection Wash with Blue Ink at 600. Counts sit right as pills (blue when items are due). Settings and the saved-email count sit at the bottom behind a hairline.
- **Projector widths (861 to 1199px):** the sidebar collapses to a 64px icon rail. Labels stay as tooltips and accessible names, and the due count becomes a small badge on the Inbox icon.
- **Keyboard (Inbox):** j / k move, e marks done, / focuses search, Esc closes the email. A hint line sits under the list on desktop.
- **Phone:** a white bottom tab bar, 60px plus safe area, five icon-over-label items at 11.5px; current item in Mail Blue; a blue badge or dot for attention.
- **Inbox views:** This week (needs action, due within 7 days, or 21 days for High priority; this alone drives the nav badge), Missed (deadline passed, still needs action, with a Contact-the-office path), Later (later, undated or for information only), Done, All. The selected view shows Blue Ink text and a 2px underline. They stay on one line at every width. Rows lead with the reading-language summary, then "Next:" and the first step.
- **Email card:** the heading follows the language switch (reading-language one-liner, or the English subject under EN), with the English subject and the Chinese original underneath. For-information emails get "Got it" in the action bar. Reclassify and delete sit folded under "Fix classification or delete" at the bottom.
- **Fetch:** when Outlook or the CGU AIR key is missing, the form is locked and one line says the rest of the app works from saved emails.
- **Phone email actions:** a bar fixed above the tab bar (44px targets) with Back, the primary action and the secondary one.
- **View tabs (Inbox):** text tabs at 13px/600 ink-3 with count pills; selected is Blue Ink with a 2px blue underline.

### Mail list row (signature)
A two-column grid: an 18px priority-mark column and the content. Sender line (13.5px/600 ink-2, ellipsis) with the time right-aligned; subject 14.5px/600 clamped to two lines; one-line preview in ink-3; a tag line with due badge, type badge and attachment count. Rows are separated by hairlines; hover Sidebar Gray; selected Selection Wash with an inset light blue 1px ring. Done rows drop sender and subject to ink-3 at 500.

### Action card (signature)
One white card per email in the reading pane: subject headline, original-language subject in ink-3, a meta line with the labelled priority mark, type badge, sender and received time. Then the deadline block (Sidebar Gray, 8px, calendar icon, 17px/650 date, relative pill; amber when soon, Red Wash with a solid red pill when overdue), numbered steps with 22px round counters, a suggested next step marked by a blue icon, and hairline-separated Summary and Details sections where details are a 160px term column beside values.

### Citation pin (signature)
`[Email #id]` in AI answers renders as a 20px, 4px-radius button in Selection Wash with a light blue border and Blue Ink 12px/650 tabular text. Clicking highlights the source with a 3px blue outline.

## Do's and Don'ts

### Do:
- **Do** keep every screen to one accent: Mail Blue (#0f6cbd) for selection, primary action, links and focus.
- **Do** pair every priority color with its shape (square, circle, ring) and, where space allows, the word.
- **Do** separate content with 1px Hairline (#e3e6ea) borders and tonal steps between Canvas, Surface and Sidebar Gray.
- **Do** use the system UI stack with the CJK and Thai fallbacks, weight 650 for headings, and tabular figures for dates and counts.
- **Do** use line icons from the shipped icon set for status, file types and actions.
- **Do** keep transitions at 120ms ease-out for hover and color; entrance motion is a 200 to 260ms rise of 6 to 12px, and all motion collapses under reduced-motion.

### Don't:
- **Don't** use red or amber for anything except priority, deadlines, warnings, errors and destructive actions.
- **Don't** add hero banners, metric-card rows, gradient surfaces or decorative metaphor (paper, seals, stamps, pins on a board).
- **Don't** add a shadow to a card at rest; use a hairline.
- **Don't** introduce a second typeface or a display face; hierarchy is size and weight within the system UI stack.
- **Don't** put uppercase tracked labels above headings; section heads are sentence-case 14px/650.
