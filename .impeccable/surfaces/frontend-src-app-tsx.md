---
version: 1
slug: "frontend-src-app-tsx"
primary_target: "frontend/src/App.tsx"
related_targets: []
---

# Surface brief: CGU Mail Copilot app (all pages)

Scope: whole app UI (Inbox, reading pane / action card, Ask AI, Digest, Fetch, Settings). Visitor mode: Operate.
Audience: international CGU students triaging Chinese university notices, laptop and phone; also the live final presentation (projector + phone).
Task: know what matters, what to do, by when. Hero moment: Inbox -> action card in the reading pane.
Constraints: keep every function, state-survival across tabs, citation buttons, summary field parsing. Priority never by color alone. CJK/Thai rendering. Phone width must work.
History: the "Campus Notice Case" world (seed 30d8b3f1, first round) was built, then rejected by the user as too playful. Replaced by the category standard.

## Direction contract

THESIS: A professional modern mail client, executed straight: the inbox list sorted by what is due, and a reading pane that turns the selected email into an action card. Refuses decorative metaphor, gradients, hero banners and metric-card rows.

OWN-WORLD: Neutral light UI. Canvas #f5f6f8, surfaces #ffffff, hairline borders #e3e6ea, ink #1b1f24, one accent blue #0f6cbd for selection, primary actions and links. Red #c50f1f only for High priority and overdue; amber for Medium. Priority marks keep shape + text (square / circle / ring). System UI type (Segoe UI on Windows, SF on Mac) with CJK/Thai OS fonts, tabular figures for dates.

STORY: Student opens Inbox, sees the "This week" view first with counts per view, scans compact rows (office, subject, due badge), selects one, reads the action card (deadline, numbered steps, next step, details), marks it done, then asks Ask AI and gets cited answers.

FIRST VIEWPORT: Left nav (product name, Inbox with count, Ask AI, Digest, Fetch mail; Settings and saved-count at the bottom). Middle: list pane with search, view tabs (This week / Coming up / No date / Done / All) with counts, filter menu, rows. Right: reading pane with the action card, or an empty state. Phone: bottom tab bar, list full width, reading pane full screen with Back.

FORM: Category standard (canon), quality bar Outlook on the web + Linear, seed key 30d8b3f1 (re-roll round 2). Decision record: page e1b5d2e2 logged "challenger-reference" (Scholarly Reference) at 00:30 after the build thread had already seen that page close; the reopened page 14ec149a logged "canon" at 00:45, and the user then answered the reference-products question with "Outlook web + Linear". The latest pick, canon, is the decision.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
