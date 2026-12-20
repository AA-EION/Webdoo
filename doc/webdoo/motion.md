# Motion effects (`webdoo_motion`)

`webdoo_motion` adds generative backgrounds, new animation effects and image
effects to the website builder. Everything is plain JavaScript and CSS written
for Webdoo (no library); the techniques and the projects that were studied are
listed, with their licenses, in `addons/webdoo_motion/SOURCES.md`.

## Where each effect lives

| Builder place | What it adds | Applies to |
| --- | --- | --- |
| *Style > Animated Background* | Code rain, Climbing rose, Tribal, Flow field, Truchet tiles, Circuit; *Speed*; *Placement* (beside the text, or the whole block) | any section, and the panel of *Motion Split* |
| *Animation > Effect* | Blur, Wipe (with a direction), Decode, Typewriter | anything the website's Animation option already handles: texts (also a selection of text in the toolbar), images, columns, buttons, cards |
| *Image > Image Effect* | Tilt on hover, Duotone in the theme colors | images |
| *Blocks* | Motion Hero (intro, code rain and a decoding title), Motion Banner (a band of Truchet tiles), Motion Split (text beside a panel where a rose grows) | |

The backgrounds use the colors of the block: its background, the theme
colors 1 and 2, and its text color when an accent would not show on that
background. Beside the text, the drawing fades in from the middle of a wide
block towards its end side (right, or left in right-to-left languages) and
only rises from the bottom of a narrow one, so it never runs under the text.

Decode and Typewriter play on the text when the element appears and always
put the original text back; they only run on the public site, never while
editing, so the saved page is never touched. Duotone builds its SVG filter in
the browser from the theme palette.

## Weight and behavior

* The generators are one file, `static/lib/webdoo_motion.js` (about 31 KB,
  9 KB with gzip), **only downloaded by pages with an animated background**.
  Every page carries the three small interactions and the CSS (about 16 KB
  before minifying).
* Backgrounds pause while off screen and are capped at 30 frames a second
  and a pixel ratio of 2.
* Visitors who ask for reduced motion get one still frame of the background,
  plain fades instead of the new animation effects, and no tilt.
* The page only stores attributes and classes (`data-webdoo-motion`,
  `data-webdoo-motion-speed`, `data-webdoo-motion-side`,
  `data-webdoo-image-effect`, `o_anim_*`). Without the module the blocks keep
  their normal background, the texts appear with the website's own fade and
  images show unchanged, so sites stay portable.

## Themes

Six themes start from one generator each (`motion=` and `anim=` in
`tools/webdoo/themes.py`): Cifra (code rain, security and infrastructure),
Rosal (climbing rose, florists), Tinta (tribal, tattoo studios), Viento (flow
field, wind and climate engineering), Azulejo (Truchet tiles, tile and
interior studios) and Placa (circuit, electronics labs). Their homepages use
only standard blocks; the background and the title effect are attributes and
classes, so the themes do not depend on the module.

## Adding a generator

Add a function to `SCENES` in `static/lib/webdoo_motion.js` returning
`{resize(w, h, area, ratio), step(dt, time), draw(time)}` (see the comment at
the top of the file), then an item to the select of
`static/src/builder/webdoo_motion_options.xml` and the name to
`MOTION_SCENES` in `tools/webdoo/themes.py`. Credit its technique in
`SOURCES.md`; never copy code under a license that LGPL-3 cannot take.
