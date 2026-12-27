---
paths:
  - "web/src/components/**"
  - "web/src/gallery/**"
  - "web/src/app.css"
  - "web/src/themes/**"
---

# The look and UX of a screen

Goal: a reader sees at once what to do on a screen, and nothing distracts
from reading. The app is used on a phone first. These are the conventions
that make a screen do that, and the components give most of them.

1. Copy `web/src/components/SubmittedScreen.tsx`, or for a screen with
   fields `web/src/components/SignInScreen.tsx`.
2. `web/src/components/ui/ScreenFrame.tsx` gives the title, the way back at
   the top and the one primary action at the bottom, in reach of a thumb.
   What a reader reads is above it.
3. Every other control is a part of `web/src/components/ui`: a quiet or a
   text button, a field, a notice, a cover.
4. A colour, a size, a space and a radius is a token of `web/src/app.css`. A
   new colour has a value for light and for dark in one `light-dark()`, and
   each further theme of `web/src/themes` gives its own value. A text keeps
   a contrast of 7:1 with its background.
5. One layout serves a phone and a desktop. A wider window gives more room
   and no other behaviour.
6. Nothing moves while a reader reads or writes.
7. A new component or state joins `web/src/gallery/Gallery.tsx`. `make
   run-web` serves it at `/gallery` in the light and the dark theme, and at
   `/gallery?theme=<theme>` in a further one.
8. An action is on the screen of the thing it acts on. The books screen
   chooses a book; what is done with one book is on the book screen.
9. Actions that end or remove something sit together at the end of the
   screen, in `web/src/components/ui/EndActions.tsx`, the one that deletes
   last.
10. An action that cannot be undone asks first, with
    `web/src/components/AskFirst.tsx`: a warning that names what is lost, and
    two answers.
11. A number about reading is a statistic of `web/src/logic/statistics.ts`,
    shown with `web/src/components/ui/Statistics.tsx`. A screen names the
    ones it shows in a list.
12. Look at a new or changed screen at the width of a phone, in the gallery or
    `make run-web`. Each control reads as a part of the block around it.

An idea may leave these conventions. Try it in the gallery, and name it with
its reason in the commit proposal. `make review-flags` reports a raw colour,
a second primary action and a low contrast; it fails nothing.
