'use strict';
// Small LED-ring simulator: each preview is 24 "LEDs" animated like the WLED effect,
// so the picture matches what the real ring does.
const RING_LEDS = 24;
const WLED_PRIMARY = [255, 160, 0];  // WLED's default primary color
const rings = new Set();

function hsvRgb(h, s = 1, v = 1) {
  const f = n => { const k = (n + h * 6) % 6; return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1)))); };
  return [f(5), f(3), f(1)];
}
function hexRgb(h) { return h ? [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)) : null; }
function scale(c, v) { return c.map(x => Math.round(x * Math.max(0, Math.min(1, v)))); }
function mix(a, b, t) { return a.map((x, i) => Math.round(x + (b[i] - x) * t)); }
function hash(a, b = 0) { let x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return x - Math.floor(x); }
const tri = x => 1 - Math.abs((x % 2) - 1);

// name -> (t seconds, i led, n leds, c1, c2) -> [r,g,b]
const EFFECTS = {
  off: () => [0, 0, 0],
  solid: (t, i, n, c1) => c1,
  blink: (t, i, n, c1, c2) => Math.floor(t * 2) % 2 ? c2 : c1,
  strobe: (t, i, n, c1, c2) => (t * 7) % 1 < 0.18 ? c1 : c2,
  breathe: (t, i, n, c1, c2) => mix(c2, c1, 0.15 + 0.85 * (0.5 - 0.5 * Math.cos(t * 2.2))),
  fade: (t, i, n, c1, c2) => mix(c1, c2, 0.5 - 0.5 * Math.cos(t * 1.6)),
  heartbeat: (t, i, n, c1) => { const b = (t * 1.1) % 1; return scale(c1, 0.12 + Math.max(Math.exp(-(((b - 0.05) / 0.05) ** 2)), 0.7 * Math.exp(-(((b - 0.26) / 0.06) ** 2)))); },
  rainbow: (t, i, n) => hsvRgb((i / n + t * 0.25) % 1),
  colorloop: (t) => hsvRgb((t * 0.15) % 1),
  dynamic: (t, i) => hsvRgb(hash(i, Math.floor(t * 2 + hash(i) * 3))),
  running: (t, i, n, c1, c2) => mix(c2, c1, 0.5 + 0.5 * Math.sin((i / n * 4 - t * 1.4) * Math.PI * 2)),
  chase: (t, i, n, c1, c2) => ((i - Math.floor(t * 10)) % n + n) % n < 4 ? c1 : c2,
  scan: (t, i, n, c1, c2) => Math.abs(i - Math.round(tri(t * 0.9) * (n - 1))) < 1 ? c1 : c2,
  meteor: (t, i, n, c1) => { const d = ((t * 12 - i) % n + n) % n; return d < 9 ? scale(c1, (1 - d / 9) ** 2) : [0, 0, 0]; },
  lighthouse: (t, i, n, c1) => { const d = Math.min(Math.abs(i - (t * 8) % n), n - Math.abs(i - (t * 8) % n)); return scale(c1, 0.06 + Math.exp(-((d / 2.2) ** 2))); },
  'fire flicker': (t, i, n, c1) => scale(c1, 0.45 + 0.55 * hash(i, Math.floor(t * 14))),
  fireworks: (t, i) => { const k = Math.floor(t * 3), f = (t * 3) % 1; return hash(i, k) < 0.14 ? scale(hsvRgb(hash(i, k + 9)), 1 - f) : [0, 0, 0]; },
  twinkle: (t, i, n, c1) => scale(c1, Math.max(0, Math.sin(t * 1.8 + hash(i) * 6.28)) ** 3),
  sparkle: (t, i, n, c1, c2) => Math.floor(hash(Math.floor(t * 12)) * n) === i ? [255, 255, 255] : c2,
  lightning: (t) => { const k = Math.floor(t * 1.2), f = (t * 1.2) % 1; return hash(k) < 0.55 && f < 0.2 && Math.floor(f * 30) % 2 ? [255, 255, 255] : [0, 0, 0]; },
};
const DEFAULT_COLORS = {'fire flicker': [255, 90, 0], lighthouse: [255, 230, 180]};

// Returns the preview element. name: WLED effect name; colors: hex strings; speed: 0.5–1.8.
function ledRing(name, colors = [], speed = 1) {
  const ring = document.createElement('span');
  ring.className = 'ring'; ring.setAttribute('aria-hidden', 'true');
  for (let k = 0; k < RING_LEDS; k++) {
    const led = document.createElement('i');
    led.style.setProperty('--k', k);
    ring.append(led);
  }
  const key = String(name).toLowerCase();
  ring._fx = EFFECTS[key] || EFFECTS.solid;
  ring._c1 = hexRgb(colors[0]) || DEFAULT_COLORS[key] || WLED_PRIMARY;
  ring._c2 = hexRgb(colors[1]) || [0, 0, 0];
  ring._speed = speed;
  if (key === 'off') ring.classList.add('off');
  rings.add(ring);
  paint(ring, 1.3);
  return ring;
}
function paint(ring, seconds) {
  const t = seconds * ring._speed;
  ring.childNodes.forEach((led, i) => {
    const [r, g, b] = ring._fx(t, i, RING_LEDS, ring._c1, ring._c2);
    led.style.backgroundColor = `rgb(${r},${g},${b})`;
  });
}
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
let lastFrame = 0;
function animateRings(now) {
  if (now - lastFrame > 33 && !reduceMotion.matches) {
    lastFrame = now;
    for (const ring of rings) {
      if (!ring.isConnected) { rings.delete(ring); continue; }
      if (ring.offsetParent !== null) paint(ring, now / 1000);
    }
  }
  requestAnimationFrame(animateRings);
}
requestAnimationFrame(animateRings);
