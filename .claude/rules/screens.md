---
paths:
  - "web/src/components/**"
  - "web/src/gallery/**"
  - "web/src/app.css"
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
   new colour has a value for both themes in one `light-dark()`. A text
   keeps a contrast of 7:1 with its background.
5. One layout serves a phone and a desktop. A wider window gives more room
   and no other behaviour.
6. Nothing moves while a reader reads or writes.
7. A new component or state joins `web/src/gallery/Gallery.tsx`. `make
   run-web` serves it at `/gallery`, in both themes.

An idea may leave these conventions. Try it in the gallery, and name it with
its reason in the commit proposal. `make review-flags` reports a raw colour,
a second primary action and a low contrast; it fails nothing.
