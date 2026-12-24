# Design spec

Reference images: Apple-style month card (top), Windows calendar flyout dots (top),
agenda list (bottom). All UI text is in English.

## Layout

Two separate cards stacked vertically, same width (480 px), 10 px gap, transparent window.

```
┌──────────────────────────────────────────┐  Overview card
│ DECEMBER     ‹      Dec 2026       ›      │  radius 28 px
│ Tuesday      M  T  W  T  F  S  S          │
│              ─────────────────────        │
│              30  1  2  3  4  5  6         │  dots under numbers
│   15          …                            │
└──────────────────────────────────────────┘
┌──────────────────────────────────────────┐  Agenda card
│ TUESDAY 12/15/26          (sticky header) │  radius 28 px, scrolls
│ ☐ Task                                    │
│ ● 3:15 – 5:45 PM                          │
│   Event title (bold)                      │
│   Location (muted, ellipsis)              │
└──────────────────────────────────────────┘
```

## Overview card (top)

- Left column (selected day): month uppercase muted gray, weekday in red bold,
  large light-weight day number.
- Header: `‹  Dec 2026  ›`, month white bold, year red bold.
- Weekday labels Monday-first `M T W T F S S`, muted; today's weekday in blue.
  Thin separator under the labels.
- 6×7 grid (always 42 days). Other-month days dim gray.
- Row of the selected day: full-width subtle light band.
- Today: blue rounded rectangle, white number. Selected (not today): translucent gray
  rounded rectangle.
- Up to 4 dots under each number: one per calendar color with events that day,
  white dot when open tasks are due.
- Clicking a day selects it and scrolls the agenda to it. Arrows go to the previous/next
  month (today if that month contains today, else day 1).

## Agenda card (bottom)

- One section per day, every day in range (empty days show "No events").
- Sticky day header: weekday uppercase bold + `M/d/yy`; today's weekday in red.
- Tasks first: checkbox + title (white bold; completed = gray, checked). Overdue open
  tasks appear under today with a red "Overdue" line.
- Events: colored dot (calendar color; hollow ring if not yet accepted), time line
  (`3:15 – 5:45 PM`, `8:00 – 10:00 PM`, `All day`, `Until 2:00 PM`, `From 9:00 PM`),
  bold title (wraps, max 2 lines), muted location (one line, ellipsis).
- Scrolling updates the selected day (top card follows, including month change).
- Each day header has a muted `+` on the right. It opens the **New event** sheet, which
  covers the agenda card: title, date, All day, start–end time, calendar (only calendars
  the user can write to, with color dot), location; Cancel / blue Add. Defaults: next full
  hour today, 9:00–10:00 on other days. Esc closes. After Add the agenda scrolls to the event.

## Tokens

| Token | Value |
|---|---|
| Card background | `#1e1e1e` → `#181818` gradient, 1 px `#ffffff10` border |
| Red accent | `#ff2a2a` |
| Blue accent | `#3d8ef5` |
| Muted text | `#8e8e93` |
| Dim text | `#5c5c60` |
| Font | Segoe UI Variable (Display for the big number) |
