# Sources and licenses

Every generator and effect in this module was written for Webdoo. No code was
copied from the projects below; they were studied to choose the techniques,
the look and what is worth offering. Where a technique comes from a paper,
the paper is named in the code.

The module is LGPL-3 like the rest of Webdoo. A project is marked "avoid"
when its license would not let us reuse its code (non-commercial, copyleft
that is stricter than LGPL-3, or a custom license), so nothing from it should
ever be copied in, even later.

## Techniques used

| Effect | Technique | Reference |
| --- | --- | --- |
| Code rain | falling glyph columns, bright head and fading trail | common technique; studied in the projects marked "code rain" |
| Climbing rose | space colonization | A. Runions, B. Lane, P. Prusinkiewicz, "Modeling Trees with a Space Colonization Algorithm", Eurographics Workshop on Natural Phenomena, 2007 |
| Climbing rose (branch width) | pipe model | K. Shinozaki et al., 1964 (the "pipe model theory" of plant form) |
| Climbing rose (petals) | golden-angle spiral (phyllotaxis) | H. Vogel, "A better way to construct the sunflower head", 1979 |
| Tribal | tapered turtle paths whose curvature changes sign (S-curves) | turtle geometry, as in L-systems (Prusinkiewicz and Lindenmayer, "The Algorithmic Beauty of Plants", 1990) |
| Flow field | particles moving along the angle of a smooth value-noise field | K. Perlin, "An image synthesizer", SIGGRAPH 1985 |
| Truchet tiles | quarter-circle Truchet tiles (Smith's variant) | S. Truchet, 1704; C. S. Smith, 1987 |
| Circuit | random walk on a 45 degree grid with pads | common technique |
| Decode | characters settle in order while the rest change | studied in the "text" projects |
| Typewriter | letters revealed one by one behind a caret | studied in the "text" projects |
| Blur, Wipe | CSS keyframes with `filter` and `clip-path` | CSS specifications |
| Duotone | SVG `feColorMatrix` and `feComponentTransfer` | SVG Filter Effects specification |
| Tilt | perspective rotation following the pointer | studied in vanilla-tilt.js |

## Projects reviewed

| Project | Kind | License | Decision |
| --- | --- | --- | --- |
| Rezmason/matrix | code rain (WebGL, regl) | MIT | studied only; too heavy, and its glyph fonts have their own terms |
| koroshiya HTML5 matrix rain (and similar small demos) | code rain (canvas) | not checked | looked at only |
| twinji/digital-rain | code rain | not checked | looked at only |
| nylki/lindenmayer | L-systems | MIT | studied only |
| anvaka/lsystem | L-systems | MIT | studied only |
| eliben/lsystem | L-systems | not checked | looked at only |
| fdb/lsys.js | L-systems | not checked | looked at only |
| Auoja/lindenmayer.js | L-systems | not checked | looked at only |
| jasonwebb/2d-space-colonization-experiments | space colonization | CC BY-NC-SA 4.0 | avoid (non-commercial); our rose follows the 2007 paper instead |
| ykadosh/truchet.js | Truchet tiles | not checked | looked at only |
| two-n/flow-fields | flow fields | not checked | looked at only |
| kchapelier/wavefunctioncollapse | tile generation | MIT | studied only (idea for later) |
| cuulee/geopattern | SVG patterns | MIT | studied only |
| imagico/jsdotpattern | dot patterns | not checked | looked at only |
| qrohlf/trianglify | low-poly backgrounds | GPL-3 | avoid (stricter copyleft) |
| mrdoob/texgen.js | procedural textures | MIT | studied only |
| tengbao/vanta | animated backgrounds (three.js, p5) | MIT | studied only; Webdoo already ships its own 3D module |
| tsparticles/tsparticles | particles | MIT | studied only; too large for a background |
| sarathsaleem/granim.js | gradient animation | MIT | studied only |
| camwiegert/baffle | text scramble | MIT | studied only (Decode) |
| Recidvst/scrambling-letters | text scramble | not checked | looked at only |
| mattboldt/typed.js | typewriter | MIT | studied only (Typewriter) |
| shshaw/splitting | splitting text for CSS effects | MIT | studied only |
| micku7zu/vanilla-tilt.js | tilt on hover | MIT | studied only (Tilt) |
| animate-css/animate.css (v4) | CSS animations | Hippocratic License 2.1 | avoid (not an OSI license) |
| codrops CSSGlitchEffect and other codrops demos | glitch, reveal | custom codrops license | avoid (no redistribution as is) |
| joneubank/tartanator | tartan patterns | not checked | looked at only (idea for later) |
| mareklode/patina | generated textures | not checked | looked at only |

Licenses are as stated in each project's repository or package when this
module was written (December 2026); "not checked" means we only looked at the
demo and its license was not confirmed. Check again before copying anything from one of
them; today the module contains none of their code.
