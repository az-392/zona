# Animation rules

Every animation on the report page follows these rules. Read this before adding or changing motion in
`assets/report.html`. If a rule blocks something you need, raise it, do not work around it.

The page is something you read, once or twice a day, mostly on a phone. Motion may show what changed and
where you are. It may show off once, when the report opens.

## 1. Principles

1. **Text you are reading never moves.** No cards that fade or slide in on scroll, no parallax.
2. **Every animation has a named purpose:** feedback, where something came from, what changed, or (only
   when the report opens) delight. No purpose, no animation.
3. **The more often you see it, the less it moves.** Scrolling is constant, the menu is a few times per
   report, opening is once.
4. **Nothing waits for an animation.** Buttons react on press, and links work while things still move.
   One exception: during the 450 ms light and dark circle the browser ignores taps.
5. **Interruptible.** Tap again halfway and it turns around from where it is. Use CSS transitions for
   anything that opens and closes, never `@keyframes`.
6. **It leaves the way it came,** and leaving is never slower than arriving.
7. **No bounce.** Nothing on this page is thrown or dragged.
8. **No loops.**

## 2. Curves and times

No other curves. If a new time is needed, add it here first.

| Curve | Value | Use |
| --- | --- | --- |
| out | `cubic-bezier(.23,1,.32,1)` | things that appear |
| move | `cubic-bezier(.32,.72,0,1)` | things that change size or place |
| `ease-out` | keyword | fades and press feedback |
| roll | `cubic-bezier(.33,1,.68,1)` | the crest rolling in, slows down evenly |
| spread | `cubic-bezier(.77,0,.175,1)` | the light and dark circle |

| Time | Use |
| --- | --- |
| 100 ms | press feedback |
| 110 ms | menu links fading in, 18 ms apart |
| 150 ms | hover colour, and closing |
| 200 ms | menu links sliding up, and more posts fading in while they slide |
| 250 ms | labels, the line under a heading, and the dark layer behind the menu |
| 300 ms | the largest things that open: the menu card, more posts, a picture |

Three moments run longer because they are rare: the crest rolling in (1400 ms), light and dark (450 ms) and
the crest at the end of the page (420 ms).

## 3. What may be animated

- `transform`, `opacity` and `clip-path`. Colours on small things.
- Not `width`, `height`, `top`, `margin` or `padding`. Two exceptions:
  - The crest button changes `width` to fit the section name. It is fixed on top of the page, so nothing else is laid out again.
  - "Još N objava" changes `height`, so the stories below slide and don't jump. Picked on 2026-12-26 from
    `.impeccable/options/jos.html`. Only what is below the button moves, never the text above it that you are reading.
- Name the properties. Never `transition: all`.
- Nothing starts from nothing (`scale` of 0). The menu card starts as exactly the shape of the button it comes from.
- Never scale a box that has text in it by different amounts in width and height, it squashes the text. Uncover it with `clip-path`.
- A container never opens empty. What is in it arrives with it, and leaves with it.
- Links in a scrolling box start no lower than its padding (8 px). Lower, and the box can scroll and flashes a scrollbar.
- Pressed buttons shrink to 0.96. Hover effects only where there is a mouse, `@media (hover: hover)`.

## 4. Scroll

- A value tied to scroll follows the finger exactly, with no easing. The ring around the crest does this.
- Everything else tied to scroll switches between states.
- The scroll listener is passive and only writes to the crest button and the left side.

## 5. The crest

- It is the club's crest: never stretched, recoloured or left tilted. If it moves, it ends upright.
- One crest animation at a time.

## 6. Reduced motion

Every animation ships with its `prefers-reduced-motion` version in the same commit. Movement is dropped,
colour and fades stay, and the state change always happens. JavaScript animations check `matchMedia` first,
because the CSS rule does not stop them.

## 7. Technical limits

- One self-contained file, no libraries. CSS first, then `element.animate()`.
- Newer features (view transitions, `scrollend`) need a fallback that simply switches.

## 8. What is built

Picked on 2026-12-24 and 25 from `.impeccable/options/animacije.html`, `animacije2.html` and `izbornik2.html`.

| Moment | What moves | Reduced motion |
| --- | --- | --- |
| Opening the menu (phone) | The card is uncovered from the shape of the crest button, 300 ms, move. Links come with it, closest to the thumb first, 18 ms apart, and all are readable at 180 ms. Closing takes 150 ms, back into the button. | The card fades, 150 ms |
| "Još N objava" | The posts slide open under the button in 300 ms, move, and fade in over 200 ms. Closing takes 150 ms. A second press turns it around from where it is. | The posts fade, 150 ms, and what is below moves at once |
| Sources ("N izvora") | Nothing, one row of names is there at once | The same |
| Tapping a picture | It grows from its place, size and crop on the page, 300 ms, move, over a dark layer. A tap or Esc takes it back in 150 ms. | It fades, 150 ms |
| Opening the report | Only the crest: it rolls in from the right (on desktop from the left edge, because the title is on its right), one turn per circumference, 1400 ms, roll. The title stands still. | Nothing moves |
| Jumping to a section | The page scrolls, then a line draws under the heading in 250 ms and is gone after 1.5 s | Jumps, the line appears and fades |
| Reading down the page (desktop) | Nothing. The left side marks the section and the story at once | The same |
| Reading down the page (phone) | The ring follows the scroll. Section names slide in, 250 ms. At the end the crest grows once and the button says "Pročitano" for 1.8 s. Once per visit, and not after a jump. | Names fade, the crest stays still |
| All reports (`assets/days.html`) | The list of dates is uncovered from the side of the date that was pressed, 300 ms, move. Closing takes 150 ms. | It fades, 150 ms |
| Sun and moon | The new look spreads in a circle from the button, 450 ms, spread | Switches at once |

## 9. Before you call it done

1. Curves and times come from section 2.
2. Tap twice fast: no jump, no lock.
3. Works the same backwards.
4. Checked with reduced motion on.
5. Watched in slow motion, on a phone and on desktop, in light and dark.
6. Tests pass.
