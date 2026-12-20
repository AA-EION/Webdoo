// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
// Animated 2D backgrounds of webdoo_motion: plain canvas, no library.
// Every scene is written for Webdoo from the published technique it names; see
// addons/webdoo_motion/SOURCES.md for the references and why no code was copied.
//
//   mount(container, {scene, colors: {bg, dark, a, b, c}, speed, still, time, side})
//   -> destroy()
//
// colors: a, b accents of the theme, c the text color of the block, bg its
// background, dark whether that background is dark. The drawing keeps clear of
// the text: on a wide block it fades in from the middle towards the end side
// (side: 'end' by default, 'full' to cover the block), on a narrow one it only
// rises from the bottom.

const TAU = Math.PI * 2;

// ---------------------------------------------------------------------------
// helpers
// ---------------------------------------------------------------------------

/** Deterministic random numbers (mulberry32), so a scene looks the same on every visit. */
function random(seed) {
    let s = seed >>> 0;
    return () => {
        s = (s + 0x6d2b79f5) >>> 0;
        let t = s;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

/** [r, g, b] of any CSS color. */
function rgb(color) {
    const m = String(color).match(/\d+(\.\d+)?/g);
    if (String(color).startsWith("#")) {
        let hex = color.slice(1);
        if (hex.length === 3) {
            hex = [...hex].map((ch) => ch + ch).join("");
        }
        return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
    }
    return m ? m.slice(0, 3).map(Number) : [128, 128, 128];
}

function rgba(color, alpha) {
    const [r, g, b] = rgb(color);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function mix(c1, c2, t) {
    const a = rgb(c1);
    const b = rgb(c2);
    return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(", ")})`;
}

/** Smooth 2D value noise in [-1, 1]. */
function noise2(seed) {
    const rand = random(seed);
    const perm = new Uint8Array(512);
    const grad = new Float32Array(256);
    for (let i = 0; i < 256; i++) {
        perm[i] = i;
        grad[i] = rand() * 2 - 1;
    }
    for (let i = 255; i > 0; i--) {
        const j = Math.floor(rand() * (i + 1));
        [perm[i], perm[j]] = [perm[j], perm[i]];
    }
    for (let i = 0; i < 256; i++) {
        perm[i + 256] = perm[i];
    }
    const fade = (t) => t * t * (3 - 2 * t);
    return (x, y) => {
        const xi = Math.floor(x) & 255;
        const yi = Math.floor(y) & 255;
        const xf = x - Math.floor(x);
        const yf = y - Math.floor(y);
        const v = (i, j) => grad[perm[perm[xi + i] + yi + j]];
        const u = fade(xf);
        const w = fade(yf);
        const top = v(0, 0) + (v(1, 0) - v(0, 0)) * u;
        const bottom = v(0, 1) + (v(1, 1) - v(0, 1)) * u;
        return top + (bottom - top) * w;
    };
}

// ---------------------------------------------------------------------------
// scenes: each returns {resize(width, height, area), step(dt, time), draw()}
// area: the part of the block where the drawing belongs (clear of the text)
// ---------------------------------------------------------------------------

const SCENES = {
    // Falling columns of code, the "digital rain" of terminal screensavers:
    // every column is a drop whose head is bright and whose trail fades out.
    code(ctx, colors) {
        const glyphs = "0123456789ABCDEF{}[]<>/=+*;:#$%&ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ";
        const rand = random(7);
        let size = 16;
        let columns = [];
        let width = 0;
        let height = 0;
        const head = colors.dark ? mix(colors.c, "#ffffff", 0.4) : colors.c;
        return {
            resize(w, h, area, ratio) {
                width = w;
                height = h;
                size = Math.round(15 * ratio);
                const count = Math.ceil(w / size);
                columns = Array.from({ length: count }, () => ({
                    y: rand() * h * 1.5 - h * 0.5,
                    speed: (0.35 + rand() * 0.9) * size * 14,
                    trail: 8 + Math.floor(rand() * 22),
                    chars: Array.from({ length: 40 }, () => glyphs[Math.floor(rand() * glyphs.length)]),
                }));
            },
            step(dt) {
                for (const col of columns) {
                    col.y += col.speed * dt;
                    if (col.y - col.trail * size > height) {
                        col.y = -rand() * height * 0.4;
                        col.trail = 8 + Math.floor(rand() * 22);
                    }
                    if (rand() < dt * 3) {
                        col.chars[Math.floor(rand() * col.chars.length)] = glyphs[Math.floor(rand() * glyphs.length)];
                    }
                }
            },
            draw() {
                ctx.clearRect(0, 0, width, height);
                ctx.font = `${size}px ui-monospace, SFMono-Regular, Menlo, Consolas, "DejaVu Sans Mono", monospace`;
                ctx.textBaseline = "top";
                columns.forEach((col, i) => {
                    const x = i * size;
                    const row = Math.floor(col.y / size);
                    for (let k = 0; k < col.trail; k++) {
                        const y = (row - k) * size;
                        if (y < -size || y > height) {
                            continue;
                        }
                        const fade = 1 - k / col.trail;
                        ctx.fillStyle = k === 0 ? head : rgba(colors.a, 0.85 * fade * fade);
                        ctx.fillText(col.chars[(row - k + 400) % col.chars.length], x, y);
                    }
                });
            },
        };
    },

    // A climbing rose: branches grown by space colonization (Runions et al.,
    // "Modeling Trees with a Space Colonization Algorithm", 2007), thickened
    // with the pipe model, then leaves, thorns and spiral blossoms at the tips.
    rose(ctx, colors) {
        let nodes = [];
        let attractors = [];
        let width = 0;
        let height = 0;
        let unit = 1;
        let grown = 0;
        let done = false;
        let blooms = [];
        let leaves = [];
        let trunk = 0;
        let doneAt = 0;
        let maxDepth = 1;
        let reveal = 0;
        const stem = colors.dark ? mix(colors.b, "#ffffff", 0.25) : colors.b;
        const petal = colors.a;
        const grow = () => {
            // one round of the algorithm: every attractor pulls its closest node
            const influence = 14 * unit;
            const kill = 1.6 * unit;
            const pulls = new Map();
            for (const p of attractors) {
                let best = null;
                let dist = influence;
                for (const n of nodes) {
                    const d = Math.hypot(n.x - p.x, n.y - p.y);
                    if (d < dist) {
                        dist = d;
                        best = n;
                    }
                }
                if (best) {
                    const v = pulls.get(best) || { x: 0, y: 0 };
                    v.x += (p.x - best.x) / dist;
                    v.y += (p.y - best.y) / dist;
                    pulls.set(best, v);
                }
            }
            if (!pulls.size) {
                if (!attractors.length || trunk > 400) {
                    return false;
                }
                // nothing in reach yet: the stem keeps climbing towards the cloud
                trunk++;
                const tip = nodes[nodes.length - 1];
                const goal = attractors[0];
                const len = Math.hypot(goal.x - tip.x, goal.y - tip.y) || 1;
                nodes.push({ x: tip.x + ((goal.x - tip.x) / len) * unit, y: tip.y + ((goal.y - tip.y) / len) * unit, parent: tip, depth: tip.depth + 1, load: 1 });
                return true;
            }
            for (const [n, v] of pulls) {
                const len = Math.hypot(v.x, v.y) || 1;
                const child = { x: n.x + (v.x / len) * unit, y: n.y + (v.y / len) * unit, parent: n, depth: n.depth + 1, load: 1 };
                nodes.push(child);
            }
            attractors = attractors.filter((p) => !nodes.some((n) => Math.hypot(n.x - p.x, n.y - p.y) < kill));
            return true;
        };
        const finishPlant = () => {
            // pipe model: a branch is as thick as everything it carries
            const children = new Map();
            for (const n of nodes) {
                n.load = 1;
                if (n.parent) {
                    children.set(n.parent, (children.get(n.parent) || 0) + 1);
                }
            }
            for (let i = nodes.length - 1; i >= 0; i--) {
                const n = nodes[i];
                if (n.parent) {
                    n.parent.load += n.load;
                }
            }
            const rand = random(11);
            const tips = nodes.filter((n) => !children.has(n) && n.depth > 6);
            blooms = tips.filter((n, i, all) => rand() < 0.6 && !all.slice(0, i).some((o) => o.bloom && Math.hypot(o.x - n.x, o.y - n.y) < unit * 7) && (n.bloom = true)).slice(0, 12).map((n) => ({ x: n.x, y: n.y, depth: n.depth, r: unit * (1.6 + rand() * 1.3), turn: rand() * TAU }));
            leaves = nodes.filter((n, i) => n.parent && n.load < 40 && i % 4 === 1).map((n) => ({
                x: n.x, y: n.y, depth: n.depth, angle: Math.atan2(n.y - n.parent.y, n.x - n.parent.x) + (rand() < 0.5 ? 1 : -1) * (0.7 + rand() * 0.5), size: unit * (1.1 + rand() * 0.7),
            }));
            maxDepth = nodes.reduce((m, n) => Math.max(m, n.depth), 1);
            done = true;
        };
        return {
            resize(w, h, area) {
                width = w;
                height = h;
                unit = Math.max(5, Math.min(area.w, area.h) / 48);
                const rand = random(3);
                // attractors fill a leaning crown above the bottom of the area:
                // the rose climbs into it from below
                attractors = [];
                const cx = area.x + area.w * 0.6;
                const cy = area.y + area.h * 0.42;
                while (attractors.length < 600) {
                    const x = rand() * 2 - 1;
                    const y = rand() * 2 - 1;
                    if (x * x + y * y < 1 && !(y > 0.35 && Math.abs(x) < 0.25)) {
                        attractors.push({ x: cx + x * area.w * 0.38 + y * area.w * 0.08, y: cy + y * area.h * 0.4 });
                    }
                }
                attractors.sort((p1, p2) => p2.y - p1.y);
                nodes = [{ x: cx + area.w * 0.05, y: h + unit, parent: null, depth: 0, load: 1 }];
                trunk = 0;
                done = false;
                grown = 0;
                blooms = [];
                leaves = [];
                // the plant is computed at once (a fraction of a second); the
                // animation then draws it in from the root, depth by depth
                while (grow() && nodes.length < 1400) {
                    grown++;
                }
                finishPlant();
                reveal = 0;
                doneAt = null;
            },
            step(dt, time) {
                if (reveal < maxDepth) {
                    reveal = Math.min(maxDepth, reveal + (dt * maxDepth) / 4);
                } else if (doneAt === null) {
                    doneAt = time;
                }
            },
            draw(time) {
                ctx.clearRect(0, 0, width, height);
                ctx.lineCap = "round";
                for (const n of nodes) {
                    if (!n.parent || n.depth > reveal) {
                        continue;
                    }
                    ctx.strokeStyle = stem;
                    ctx.lineWidth = Math.min(unit * 0.9, 0.6 + Math.sqrt(n.load) * 0.32);
                    ctx.beginPath();
                    ctx.moveTo(n.parent.x, n.parent.y);
                    ctx.lineTo(n.x, n.y);
                    ctx.stroke();
                    if (n.depth % 11 === 5 && n.load > 6) {
                        // a thorn
                        const a = Math.atan2(n.y - n.parent.y, n.x - n.parent.x) + 1.1;
                        ctx.fillStyle = stem;
                        ctx.beginPath();
                        ctx.moveTo(n.x, n.y);
                        ctx.lineTo(n.x + Math.cos(a) * unit * 0.6, n.y + Math.sin(a) * unit * 0.6);
                        ctx.lineTo(n.parent.x, n.parent.y);
                        ctx.fill();
                    }
                }
                const open = doneAt === null ? 0 : Math.min(1, (time - doneAt) / 1.5);
                for (const leaf of leaves) {
                    if (leaf.depth > reveal) {
                        continue;
                    }
                    ctx.save();
                    ctx.translate(leaf.x, leaf.y);
                    ctx.rotate(leaf.angle + Math.sin(time * 0.8 + leaf.x) * 0.05);
                    ctx.fillStyle = rgba(stem, 0.85);
                    const l = leaf.size * 2 * Math.max(open, 0.3);
                    ctx.beginPath();
                    ctx.moveTo(0, 0);
                    ctx.quadraticCurveTo(l * 0.5, -l * 0.32, l, 0);
                    ctx.quadraticCurveTo(l * 0.5, l * 0.32, 0, 0);
                    ctx.fill();
                    ctx.restore();
                }
                for (const bloom of blooms) {
                    // a rose seen from above: petals on a golden-angle spiral
                    const r = bloom.r * open;
                    if (r <= 0.5) {
                        continue;
                    }
                    for (let k = 13; k >= 0; k--) {
                        const a = bloom.turn + k * 2.399;
                        const d = r * 0.18 * Math.sqrt(k);
                        ctx.fillStyle = mix(petal, colors.dark ? "#000000" : "#ffffff", 0.08 * (k % 3));
                        ctx.strokeStyle = rgba(colors.dark ? "#000000" : "#ffffff", 0.35);
                        ctx.lineWidth = 1;
                        ctx.beginPath();
                        ctx.ellipse(bloom.x + Math.cos(a) * d, bloom.y + Math.sin(a) * d, r * (0.25 + k * 0.03), r * (0.18 + k * 0.022), a, 0, TAU);
                        ctx.fill();
                        ctx.stroke();
                    }
                }
            },
        };
    },

    // A tribal sweep: one long S-curved blade with sharp barbs that peel off
    // its outer edge and hook back, mirrored top to bottom like a pair of
    // wings. Every blade is a turtle path whose curvature changes sign along
    // its length; its width swells and then tapers to a point at both ends.
    tribal(ctx, colors) {
        let blades = [];
        let width = 0;
        let height = 0;
        let progress = 0;
        const ink = colors.dark ? mix(colors.c, colors.a, 0.35) : mix(colors.c, colors.a, 0.25);
        const path = (x, y, angle, length, thickness, bend, hook, profile, depth) => {
            const steps = 60;
            const pts = [];
            let a = angle;
            let px = x;
            let py = y;
            for (let i = 0; i <= steps; i++) {
                const t = i / steps;
                pts.push({ x: px, y: py, a, w: thickness * profile(t) });
                // S-curve: bend one way, then the other, then a tight hook at the tip
                const k = bend * (1 - 2 * t) + hook * t * t * t * 3;
                a += (k * 3) / steps;
                px += (Math.cos(a) * length) / steps;
                py += (Math.sin(a) * length) / steps;
            }
            return { pts, depth };
        };
        const spindle = (t) => Math.pow(Math.sin(Math.PI * (0.3 + 0.7 * t)), 0.9);
        const thorn = (t) => Math.pow(1 - t, 1.3);
        const outline = (pts, upto, flip) => {
            const n = Math.max(2, Math.floor(pts.length * upto));
            const left = [];
            const right = [];
            for (let i = 0; i < n; i++) {
                const p = pts[i];
                const w = i === n - 1 && upto < 1 ? 0 : p.w;
                left.push([p.x - Math.sin(p.a) * w, p.y + Math.cos(p.a) * w]);
                right.push([p.x + Math.sin(p.a) * w, p.y - Math.cos(p.a) * w]);
            }
            ctx.beginPath();
            left.concat(right.reverse()).forEach(([x, y], i) => {
                const my = y;
                i ? ctx.lineTo(x, my) : ctx.moveTo(x, my);
            });
            ctx.closePath();
            ctx.fill();
        };
        return {
            resize(w, h, area) {
                width = w;
                height = h;
                const rand = random(5);
                const s = Math.min(area.w * 0.7, area.h * 0.8);
                const x0 = area.x + area.w * 0.28;
                const y0 = area.y + area.h * 0.86 - s * 0.3;
                blades = [];
                // three sweeps from one root, not mirrored: up and over, out to
                // the side, and a short curl back underneath; barbs on the
                // outer edges point back towards the root
                const sweeps = [
                    path(x0, y0 + s * 0.28, -0.9, s * 0.9, s * 0.045, -0.35, 1.6, spindle, 0),
                    path(x0 + s * 0.05, y0 + s * 0.3, -0.05, s * 0.7, s * 0.035, 0.3, -1.4, spindle, 0.3),
                    path(x0 + s * 0.02, y0 + s * 0.31, 0.75, s * 0.38, s * 0.028, -0.2, -1.6, spindle, 0.6),
                ];
                blades.push(...sweeps);
                sweeps.slice(0, 2).forEach((main, m) => {
                    const side = m ? 1 : -1;
                    for (let k = 0; k < 3 - m; k++) {
                        const at = main.pts[Math.floor(main.pts.length * (0.3 + k * 0.2))];
                        blades.push(path(
                            at.x + side * Math.sin(at.a) * at.w * 0.5, at.y - side * Math.cos(at.a) * at.w * 0.5,
                            at.a + side * (2.3 - k * 0.15), s * (0.22 - k * 0.04) * (0.9 + rand() * 0.2), at.w * 0.8,
                            0, side * -(1.3 + rand() * 0.4), thorn, 1 + k * 0.2 + m * 0.3,
                        ));
                    }
                });
                progress = 0;
            },
            step(dt) {
                progress = Math.min(1, progress + dt * 0.3);
            },
            draw(time) {
                ctx.clearRect(0, 0, width, height);
                ctx.fillStyle = ink;
                const sway = Math.sin(time * 0.5) * 0.004;
                ctx.save();
                ctx.translate(0, height);
                ctx.rotate(sway);
                ctx.translate(0, -height);
                for (const b of blades) {
                    const p = Math.max(0, Math.min(1, progress * 1.8 - b.depth * 0.35));
                    if (p > 0) {
                        outline(b.pts, p, false);
                    }
                }
                ctx.restore();
            },
        };
    },

    // Particles following a smooth noise field (a "flow field"), leaving trails.
    flow(ctx, colors) {
        const field = noise2(9);
        let particles = [];
        let width = 0;
        let height = 0;
        let unit = 1;
        const rand = random(13);
        const tones = [colors.a, colors.b, colors.dark ? colors.c : colors.a];
        let frames = 0;
        return {
            resize(w, h, area, ratio) {
                width = w;
                height = h;
                unit = ratio;
                ctx.clearRect(0, 0, w, h);
                particles = Array.from({ length: Math.round((w * h) / (900 * ratio * ratio)) }, (_, i) => {
                    const x = rand() * w;
                    const y = rand() * h;
                    return { x, y, px: x, py: y, life: rand() * 200, tone: tones[i % 3] };
                });
            },
            step(dt, time) {
                for (const p of particles) {
                    p.px = p.x;
                    p.py = p.y;
                    const x = p.x / (190 * unit);
                    const y = p.y / (190 * unit);
                    const angle = (field(x, y + time * 0.02) + 0.5 * field(x * 2.3 + 7, y * 2.3)) * TAU * 1.5;
                    p.x += Math.cos(angle) * 40 * unit * dt;
                    p.y += Math.sin(angle) * 40 * unit * dt;
                    p.life -= dt * 20;
                    if (p.life < 0 || p.x < 0 || p.x > width || p.y < 0 || p.y > height) {
                        p.x = p.px = rand() * width;
                        p.y = p.py = rand() * height;
                        p.life = 100 + rand() * 200;
                    }
                }
            },
            draw() {
                // fade the old trails without painting over the block's background
                // (now and then a stronger pass: tiny alphas stop fading in
                // 8-bit canvases and would leave ghost lines forever)
                ctx.globalCompositeOperation = "destination-out";
                frames = (frames + 1) % 40;
                ctx.fillStyle = frames ? "rgba(0, 0, 0, 0.04)" : "rgba(0, 0, 0, 0.12)";
                ctx.fillRect(0, 0, width, height);
                ctx.globalCompositeOperation = "source-over";
                ctx.lineWidth = 1.4 * unit;
                for (const p of particles) {
                    ctx.strokeStyle = rgba(p.tone, 0.55);
                    ctx.beginPath();
                    ctx.moveTo(p.px, p.py);
                    ctx.lineTo(p.x, p.y);
                    ctx.stroke();
                }
            },
            trails: true,
        };
    },

    // Truchet tiles (Sébastien Truchet, 1704; Smith's quarter-circle version):
    // every tile joins its sides with two arcs, and tiles keep turning a quarter.
    truchet(ctx, colors) {
        let tiles = [];
        let size = 40;
        let cols = 0;
        let width = 0;
        let height = 0;
        const rand = random(17);
        let clock = 0;
        return {
            resize(w, h, area, ratio) {
                width = w;
                height = h;
                size = Math.round(56 * ratio);
                cols = Math.ceil(w / size) + 1;
                const rows = Math.ceil(h / size) + 1;
                tiles = Array.from({ length: cols * rows }, () => ({ turn: rand() < 0.5 ? 0 : 1, from: 0, t: 1 }));
            },
            step(dt) {
                clock += dt;
                while (clock > 0.12) {
                    clock -= 0.12;
                    const tile = tiles[Math.floor(rand() * tiles.length)];
                    if (tile.t >= 1) {
                        tile.from = tile.turn;
                        tile.turn += 1;
                        tile.t = 0;
                    }
                }
                for (const tile of tiles) {
                    tile.t = Math.min(1, tile.t + dt * 1.2);
                }
            },
            draw() {
                ctx.clearRect(0, 0, width, height);
                ctx.lineWidth = Math.max(2, size * 0.14);
                ctx.lineCap = "round";
                tiles.forEach((tile, i) => {
                    const x = (i % cols) * size;
                    const y = Math.floor(i / cols) * size;
                    const e = tile.t * tile.t * (3 - 2 * tile.t);
                    const angle = (tile.from + (tile.turn - tile.from) * e) * (Math.PI / 2);
                    ctx.save();
                    ctx.translate(x + size / 2, y + size / 2);
                    ctx.rotate(angle);
                    ctx.strokeStyle = rgba(i % 5 ? colors.a : colors.b, 0.7);
                    ctx.beginPath();
                    ctx.arc(-size / 2, -size / 2, size / 2, 0, Math.PI / 2);
                    ctx.stroke();
                    ctx.beginPath();
                    ctx.arc(size / 2, size / 2, size / 2, Math.PI, Math.PI * 1.5);
                    ctx.stroke();
                    ctx.restore();
                });
            },
        };
    },

    // Circuit traces: random walks on a grid that only turn by 45 degrees,
    // ending in pads, with pulses of light running along them.
    circuit(ctx, colors) {
        let traces = [];
        let width = 0;
        let height = 0;
        let unit = 1;
        let grown = 0;
        const pulse = colors.dark ? mix(colors.c, "#ffffff", 0.3) : colors.b;
        return {
            resize(w, h, area, ratio) {
                width = w;
                height = h;
                unit = 18 * ratio;
                const rand = random(19);
                const dirs = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
                const used = new Set();
                traces = [];
                const tries = Math.round((area.w * area.h) / (unit * unit * 6));
                for (let n = 0; n < tries; n++) {
                    let gx = Math.floor((area.x + rand() * area.w) / unit);
                    let gy = Math.floor((area.y + rand() * area.h) / unit);
                    if (used.has(`${gx},${gy}`)) {
                        continue;
                    }
                    let d = Math.floor(rand() * 4) * 2;
                    const pts = [[gx, gy]];
                    used.add(`${gx},${gy}`);
                    const length = 4 + Math.floor(rand() * 18);
                    for (let i = 0; i < length; i++) {
                        if (rand() < 0.25) {
                            d = (d + (rand() < 0.5 ? 1 : 7)) % 8;
                        }
                        const nx = gx + dirs[d][0];
                        const ny = gy + dirs[d][1];
                        if (used.has(`${nx},${ny}`) || nx * unit < 0 || nx * unit > w || ny * unit < 0 || ny * unit > h) {
                            break;
                        }
                        used.add(`${nx},${ny}`);
                        gx = nx;
                        gy = ny;
                        pts.push([gx, gy]);
                    }
                    if (pts.length > 3) {
                        traces.push({ pts, offset: rand() * 10, speed: 2 + rand() * 4 });
                    }
                }
                grown = 0;
            },
            step(dt) {
                grown = Math.min(1, grown + dt * 0.5);
            },
            draw(time) {
                ctx.clearRect(0, 0, width, height);
                ctx.lineWidth = Math.max(1.5, unit * 0.12);
                ctx.lineJoin = "round";
                for (const trace of traces) {
                    const n = Math.max(2, Math.ceil(trace.pts.length * grown));
                    ctx.strokeStyle = rgba(colors.a, 0.6);
                    ctx.beginPath();
                    for (let i = 0; i < n; i++) {
                        const [x, y] = trace.pts[i];
                        i ? ctx.lineTo(x * unit, y * unit) : ctx.moveTo(x * unit, y * unit);
                    }
                    ctx.stroke();
                    for (const [x, y] of [trace.pts[0], trace.pts[n - 1]]) {
                        ctx.fillStyle = rgba(colors.a, 0.8);
                        ctx.beginPath();
                        ctx.arc(x * unit, y * unit, unit * 0.22, 0, TAU);
                        ctx.fill();
                    }
                    if (grown >= 1) {
                        const k = ((time * trace.speed + trace.offset) % (trace.pts.length + 6)) - 3;
                        const i = Math.floor(k);
                        if (i >= 0 && i < trace.pts.length - 1) {
                            const f = k - i;
                            const [x1, y1] = trace.pts[i];
                            const [x2, y2] = trace.pts[i + 1];
                            ctx.fillStyle = pulse;
                            ctx.beginPath();
                            ctx.arc((x1 + (x2 - x1) * f) * unit, (y1 + (y2 - y1) * f) * unit, unit * 0.18, 0, TAU);
                            ctx.fill();
                        }
                    }
                }
            },
        };
    },
};

export const scenes = Object.keys(SCENES);

export function mount(container, options) {
    const build = SCENES[options.scene] || SCENES.flow;
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");
    if (!ctx) {
        return () => {};
    }
    canvas.setAttribute("aria-hidden", "true");
    canvas.style.cssText = "display:block;width:100%;height:100%";
    container.appendChild(canvas);
    const scene = build(ctx, options.colors, options);
    const speed = options.speed || 1;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    let time = 0;
    const resize = () => {
        const { width, height } = container.getBoundingClientRect();
        if (!width || !height) {
            return;
        }
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
        const w = canvas.width;
        const h = canvas.height;
        const wide = width / height > 1.2;
        const full = options.side === "full";
        // keep clear of the text: the end side of a wide block, the bottom of a narrow one
        const end = getComputedStyle(container).direction === "rtl" ? "270deg" : "90deg";
        // on a narrow block the drawing only lives below the text: where the
        // text ends is given by options.textBottom (0-1 of the block height)
        const below = Math.max(0.58, Math.min(1, options.textBottom?.() ?? 0));
        const mask = full ? "none" : wide
            ? `linear-gradient(${end}, transparent 0%, transparent 42%, #000 72%)`
            : below > 0.85
                ? "linear-gradient(transparent, transparent)"
                : `linear-gradient(180deg, transparent 0%, transparent ${below * 100}%, #000 ${Math.min(100, below * 100 + 25)}%)`;
        container.style.maskImage = mask;
        container.style.webkitMaskImage = mask;
        const area = full ? { x: 0, y: 0, w, h } : wide ? { x: w * 0.5, y: 0, w: w * 0.5, h }
            : { x: 0, y: h * below, w, h: Math.max(h * (1 - below), 1) };
        scene.resize(w, h, area, ratio);
        // fast-forward to the moment asked for (screenshots, reduced motion)
        const target = options.still ? (options.time ?? 60) : (options.time ?? 0);
        for (let t = 0; t < target; t += 1 / 30) {
            scene.step(1 / 30, t);
            if (scene.trails && target - t < 4) {
                scene.draw(t);
            }
        }
        time = target;
        scene.draw(time);
    };
    resize();
    if (options.still) {
        return () => canvas.remove();
    }
    let last = performance.now();
    let frame = null;
    let visible = true;
    const loop = (now) => {
        const dt = Math.min((now - last) / 1000, 0.1);
        if (dt >= 1 / 31) {  // 30 frames a second is plenty for a background
            last = now;
            time += dt * speed;
            scene.step(dt * speed, time);
            scene.draw(time);
        }
        frame = visible ? requestAnimationFrame(loop) : null;
    };
    frame = requestAnimationFrame(loop);
    const observer = new IntersectionObserver(([entry]) => {
        visible = entry.isIntersecting;
        if (visible && !frame) {
            last = performance.now();
            frame = requestAnimationFrame(loop);
        }
    });
    observer.observe(container);
    let resizeTimer = null;
    const onResize = new ResizeObserver(() => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(resize, 150);
    });
    onResize.observe(container);
    return () => {
        cancelAnimationFrame(frame);
        observer.disconnect();
        onResize.disconnect();
        clearTimeout(resizeTimer);
        canvas.remove();
    };
}
