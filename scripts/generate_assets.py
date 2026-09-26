"""Generate the profile assets from a real Aeromine capture.

Everything 3D in the README is built from lato-points.bin: the 298,242-point capture
of the Lato quarry that rotates in the hero of aeromine.gr. The file is downloaded
from the website on first run and cached in scripts/.cache/.

- assets/header.svg       animated banner: the logo with spinning propellers, and the
                          quarry point cloud on a turntable under a scanning drone
- assets/pipeline.svg     capture -> model -> twin, drawn on the same quarry
- assets/lato-quarry.stl  full-resolution terrain block (binary STL, opens in
                          GitHub's 3D viewer)
- README.md               a lighter STL of the same block between the STL markers,
                          which GitHub renders as an interactive viewer

Run: python3 scripts/generate_assets.py
"""

import array
import math
import re
import struct
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

CLOUD_URL = "https://www.aeromine.gr/models/lato-points.bin"
CLOUD_CACHE = ROOT / "scripts" / ".cache" / "lato-points.bin"
# The file stores int16 x, y, z normalised to this box (metres), as the website decodes it
BOX_MIN = (-343.9, -241.38, -82.79)
BOX_MAX = (337.0, 300.59, 35.31)
RELIEF = BOX_MAX[2] - BOX_MIN[2]

# Brand: the website's height ramp and the deck neutrals
RAMP = [(0.0, 0x233F48), (0.45, 0x8C640C), (0.75, 0xE8B84B), (1.0, 0xFDF6C0)]
INK, CARD, HAIR = "#1C2120", "#222928", "#353C3B"
MUTED, PAPER, GOLD = "#A8B2B6", "#F5F7F9", "#E8B84B"

SANS = '-apple-system, "Segoe UI", Helvetica, Arial, sans-serif'
MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace'


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #

def load_cloud():
    if not CLOUD_CACHE.exists():
        CLOUD_CACHE.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(CLOUD_URL) as response:
            CLOUD_CACHE.write_bytes(response.read())
    raw = array.array("h")
    raw.frombytes(CLOUD_CACHE.read_bytes())
    if sys.byteorder == "big":
        raw.byteswap()
    size = [BOX_MAX[k] - BOX_MIN[k] for k in range(3)]
    points = []
    for i in range(0, len(raw), 3):
        u = [(raw[i + k] + 32768) / 65535 for k in range(3)]
        points.append(((u[0] - 0.5) * size[0], (u[1] - 0.5) * size[1], u[2] * size[2]))
    return points


def ramp(t):
    t = min(max(t, 0.0), 1.0)
    for (t0, c0), (t1, c1) in zip(RAMP, RAMP[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            return "#%02x%02x%02x" % tuple(
                round(((c0 >> s) & 255) + (((c1 >> s) & 255) - ((c0 >> s) & 255)) * f)
                for s in (16, 8, 0))
    return "#%06x" % RAMP[-1][1]


def shade(hex_color, k):
    return "#%02x%02x%02x" % tuple(
        min(255, round(int(hex_color[i:i + 2], 16) * k)) for i in (1, 3, 5))


def top_surface(points, cell, keep=None):
    """Highest point per grid cell: an even, surface-first sample of the cloud."""
    best = {}
    for x, y, z in points:
        if keep and not keep(x, y):
            continue
        key = (math.floor(x / cell), math.floor(y / cell))
        if key not in best or z > best[key][2]:
            best[key] = (x, y, z)
    return list(best.values())


def height_grid(points, x0, y0, x1, y1, nx, ny):
    """Heightfield over a rectangle: highest point per cell, holes filled from
    neighbours, then a 3x3 median to knock down single-cell spikes."""
    cw, ch = (x1 - x0) / nx, (y1 - y0) / ny
    grid = [[None] * nx for _ in range(ny)]
    for x, y, z in points:
        i, j = int((x - x0) / cw), int((y - y0) / ch)
        if 0 <= i < nx and 0 <= j < ny and (grid[j][i] is None or z > grid[j][i]):
            grid[j][i] = z
    while any(v is None for row in grid for v in row):
        filled = [row[:] for row in grid]
        for j in range(ny):
            for i in range(nx):
                if grid[j][i] is None:
                    near = [grid[b][a] for a, b in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1))
                            if 0 <= a < nx and 0 <= b < ny and grid[b][a] is not None]
                    if near:
                        filled[j][i] = sum(near) / len(near)
        grid = filled
    smooth = [[0.0] * nx for _ in range(ny)]
    for j in range(ny):
        for i in range(nx):
            near = sorted(grid[b][a] for a in range(i - 1, i + 2) for b in range(j - 1, j + 2)
                          if 0 <= a < nx and 0 <= b < ny)
            smooth[j][i] = near[len(near) // 2]
    return smooth


def num(v, digits=1):
    s = f"{v:.{digits}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# --------------------------------------------------------------------------- #
# Logo: the gold mark from the website, with its four propellers split out
# --------------------------------------------------------------------------- #

LOGO_URL = "https://www.aeromine.gr/brand/logo_gold.svg"
LOGO_CACHE = ROOT / "scripts" / ".cache" / "logo_gold.svg"
LOGO_VIEWBOX = "38.8 41 238 238"
# (blade subpath, hub subpath, direction): diagonal pairs spin the same way, like a quad
PROPELLERS = [(2, 3, 1), (1, 4, -1), (17, 19, -1), (18, 20, 1)]


def logo_parts():
    if not LOGO_CACHE.exists():
        LOGO_CACHE.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(LOGO_URL) as response:
            LOGO_CACHE.write_bytes(response.read())
    d = re.search(r' d="([^"]+)"', LOGO_CACHE.read_text()).group(1)
    subpaths = [s.strip() for s in re.split(r"(?=M )", d) if s.strip()]
    props, used = [], set()
    for blade, hub, direction in PROPELLERS:
        nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", subpaths[hub])]
        cx = (min(nums[0::2]) + max(nums[0::2])) / 2
        cy = (min(nums[1::2]) + max(nums[1::2])) / 2
        props.append((subpaths[blade] + " " + subpaths[hub], cx, cy, direction))
        used |= {blade, hub}
    body = " ".join(s for i, s in enumerate(subpaths) if i not in used)
    return body, props


def logo_svg(x, y, size, spin=1.6):
    body, props = logo_parts()
    out = [f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="{LOGO_VIEWBOX}">',
           f'<path d="{body}" fill="{GOLD}" fill-rule="evenodd"/>']
    for d, cx, cy, direction in props:
        a, b = (0, 360) if direction > 0 else (360, 0)
        out.append(
            f'<g><path d="{d}" fill="{GOLD}" fill-rule="evenodd"/>'
            f'<animateTransform attributeName="transform" type="rotate" '
            f'from="{a} {cx:.1f} {cy:.1f}" to="{b} {cx:.1f} {cy:.1f}" dur="{spin}s" '
            f'repeatCount="indefinite"/></g>')
    out.append("</svg>")
    return "".join(out)


# --------------------------------------------------------------------------- #
# Header: the quarry on a turntable, a drone scanning it
# --------------------------------------------------------------------------- #

W, H = 1000, 350
CX, CY = 786, 236          # turntable centre on screen
DISC = 250                 # metres of quarry around the turntable centre
CENTER = (-60.0, 20.0)     # turntable centre in the capture (metres)
SCALE = 0.66               # px per metre
TILT = 0.40                # ellipse ratio -> camera pitch
EXAG = 1.2                 # vertical exaggeration, for readability at banner size
PERIOD = 48                # seconds per turn
BANDS = 48                 # height bands; each band is one rotating path


def turntable(sample):
    """One rotating group per height band. Each band is a single path of zero-length
    segments with round caps and a non-scaling stroke, so every point stays a round
    dot after the tilt squash, and thousands of points cost a few bytes each."""
    bands = [[] for _ in range(BANDS)]
    for x, y, z in sample:
        k = min(int(z / RELIEF * BANDS), BANDS - 1)
        bands[k].append(((x - CENTER[0]) * SCALE, -(y - CENTER[1]) * SCALE))
    out = []
    for k, dots in enumerate(bands):
        if not dots:
            continue
        u = (k + 0.5) / BANDS
        lift = u * RELIEF * SCALE * EXAG
        d = "".join(f"M{x:.1f} {y:.1f}h0" for x, y in dots)
        out.append(
            f'<g transform="translate({CX} {CY - lift:.1f}) scale(1 {TILT})"><g>'
            f'<path d="{d}" stroke="{ramp(0.16 + 0.95 * u)}" stroke-width="{1.9 + 0.8 * u:.2f}" '
            f'stroke-linecap="round" vector-effect="non-scaling-stroke" opacity=".9"/>'
            f'<animateTransform attributeName="transform" type="rotate" from="0" to="360" '
            f'dur="{PERIOD}s" repeatCount="indefinite"/></g></g>')
    return "".join(out)


def drone(rotor_rx=11):
    """A quadcopter seen from slightly above, rotors blurring."""
    arms = f'<path d="M-21 -6L21 6M-21 6L21 -6" stroke="{MUTED}" stroke-width="2.2" stroke-linecap="round"/>'
    rotors = []
    for i, (x, y) in enumerate(((-21, -6), (21, -6), (-21, 6), (21, 6))):
        rotors.append(
            f'<ellipse cx="{x}" cy="{y - 2}" rx="{rotor_rx}" ry="2.6" fill="{GOLD}" fill-opacity=".22" '
            f'stroke="{GOLD}" stroke-opacity=".8" stroke-width="1">'
            f'<animate attributeName="rx" values="{rotor_rx};3;{rotor_rx}" dur=".22s" '
            f'begin="{i * 0.05:.2f}s" repeatCount="indefinite"/></ellipse>')
    body = (f'<rect x="-9" y="-5" width="18" height="9" rx="3.5" fill="#2B3133" stroke="{GOLD}" stroke-width="1.2"/>'
            f'<circle cx="0" cy="6.5" r="2.8" fill="{INK}" stroke="{GOLD}" stroke-width="1.1"/>'
            f'<circle cx="6" cy="-1" r="1.3" fill="#ff5a4e"><animate attributeName="opacity" '
            f'values="1;.1;1" dur="1.2s" repeatCount="indefinite"/></circle>')
    return arms + "".join(rotors) + body


def header_svg(points):
    sample = top_surface(points, 5.2, keep=lambda x, y: math.hypot(x - CENTER[0], y - CENTER[1]) <= DISC)
    rx = DISC * SCALE
    beam_len, foot = 150, 50

    chips = ["RTK drone", "360° capture", "photogrammetry", "digital twins"]
    chip_svg, x = [], 48
    for label in chips:
        w = 18 + 7.4 * len(label)
        chip_svg.append(
            f'<g transform="translate({x:.0f},276)"><g class="fade d6">'
            f'<rect width="{w:.0f}" height="26" rx="13" fill="{GOLD}" fill-opacity=".08" '
            f'stroke="{GOLD}" stroke-opacity=".4"/>'
            f'<text x="{w / 2:.0f}" y="17.5" text-anchor="middle" class="mono chip">{label}</text></g></g>')
        x += w + 8

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Aeromine R&amp;D: we turn real places into measurable digital twins">
<title>Aeromine R&amp;D. We turn real places into measurable digital twins. The point cloud is a real Aeromine capture of the Lato quarry.</title>
<defs>
  <linearGradient id="gold" x1="0" x2="1"><stop offset="0" stop-color="#FDF6C0"/><stop offset=".45" stop-color="{GOLD}"/><stop offset="1" stop-color="#D4A017"/></linearGradient>
  <linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GOLD}" stop-opacity=".38"/><stop offset="1" stop-color="{GOLD}" stop-opacity=".03"/></linearGradient>
  <radialGradient id="glowR" cx=".79" cy=".66" r=".42"><stop offset="0" stop-color="{GOLD}" stop-opacity=".13"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>
  <radialGradient id="glowL" cx=".05" cy=".02" r=".55"><stop offset="0" stop-color="#2F5663" stop-opacity=".45"/><stop offset="1" stop-color="#233F48" stop-opacity="0"/></radialGradient>
  <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="{HAIR}" fill-opacity=".7"/></pattern>
  <clipPath id="card"><rect width="{W}" height="{H}" rx="18"/></clipPath>
  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
    .chip {{ font-size: 12.5px; fill: #F7DA3E; }}
    .fade {{ opacity: 0; animation: up .8s cubic-bezier(.2,.7,.2,1) forwards; }}
    .d1 {{ animation-delay: .1s }} .d2 {{ animation-delay: .35s }} .d3 {{ animation-delay: .6s }}
    .d4 {{ animation-delay: .85s }} .d5 {{ animation-delay: 1.1s }} .d6 {{ animation-delay: 1.35s }}
    @keyframes up {{ from {{ opacity: 0; transform: translateY(10px) }} to {{ opacity: 1; transform: none }} }}
    .cursor {{ animation: blink 1.1s steps(1) infinite; }}
    @keyframes blink {{ 50% {{ opacity: 0 }} }}
    .ring {{ animation: dash {PERIOD}s linear infinite; }}
    @keyframes dash {{ to {{ stroke-dashoffset: -900 }} }}
  </style>
</defs>
<g clip-path="url(#card)">
  <rect width="{W}" height="{H}" fill="{INK}"/>
  <rect width="{W}" height="{H}" fill="url(#dots)"/>
  <rect width="{W}" height="{H}" fill="url(#glowR)"/>
  <rect width="{W}" height="{H}" fill="url(#glowL)"/>

  <!-- left: logo lockup and message -->
  <g class="fade d1">{logo_svg(40, 30, 124)}</g>
  <g class="fade d2"><text x="186" y="64" class="mono" font-size="13.5" fill="{MUTED}"><tspan fill="{GOLD}">~/aeromine-rnd</tspan> $ ./fly --site lato_quarry<tspan class="cursor" fill="{GOLD}"> ▍</tspan></text></g>
  <g class="fade d3"><text x="182" y="124" class="sans" font-size="62" font-weight="800" fill="{PAPER}" letter-spacing="-1.5">R&amp;D</text></g>
  <g class="fade d3"><text x="186" y="152" class="sans" font-size="15.5" font-weight="600" fill="{MUTED}">Drone intelligence for engineering &amp; construction</text></g>
  <g class="fade d4"><text x="46" y="214" class="sans" font-size="29" font-weight="800" fill="{PAPER}" letter-spacing="-.5">We turn real places into</text></g>
  <g class="fade d5"><text x="46" y="251" class="sans" font-size="29" font-weight="800" fill="url(#gold)" letter-spacing="-.5">measurable digital twins.</text></g>
  {"".join(chip_svg)}
  <g class="fade d6"><text x="48" y="{H - 18}" class="mono" font-size="11.5" fill="#6F7B80">athens, greece · capture → model → twin</text></g>

  <!-- right: the Lato quarry, {len(sample)} of {len(points):,} captured points -->
  <ellipse cx="{CX}" cy="{CY}" rx="{rx + 16:.0f}" ry="{(rx + 16) * TILT:.1f}" fill="none" stroke="{GOLD}" stroke-opacity=".35" stroke-dasharray="3 9" class="ring"/>
  <ellipse cx="{CX}" cy="{CY}" rx="{rx:.0f}" ry="{rx * TILT:.1f}" fill="{GOLD}" fill-opacity=".04" stroke="{GOLD}" stroke-opacity=".16"/>
  <g>{turntable(sample)}</g>

  <!-- the drone sweeps the site, scan pulses running down its beam -->
  <g>
    <animateMotion dur="14s" repeatCount="indefinite" calcMode="spline" keyTimes="0;.5;1"
      keySplines=".45 0 .55 1;.45 0 .55 1" path="M{CX - 105},{58} L{CX + 105},{64} L{CX - 105},{58}"/>
    <polygon points="-5,9 5,9 {foot},{beam_len} -{foot},{beam_len}" fill="url(#beam)"/>
    <ellipse cx="0" cy="{beam_len}" rx="{foot}" ry="{foot * TILT:.1f}" fill="{GOLD}" fill-opacity=".07" stroke="{GOLD}" stroke-opacity=".55"/>
    <ellipse cx="0" cy="9" rx="5" ry="2" fill="none" stroke="#FDF6C0" stroke-width="1.4">
      <animate attributeName="cy" values="9;{beam_len}" dur="1.8s" repeatCount="indefinite"/>
      <animate attributeName="rx" values="5;{foot}" dur="1.8s" repeatCount="indefinite"/>
      <animate attributeName="ry" values="2;{foot * TILT:.1f}" dur="1.8s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values=".9;0" dur="1.8s" repeatCount="indefinite"/>
    </ellipse>
    <g>{drone()}<animateTransform attributeName="transform" type="translate" values="0 0;0 -3;0 0" dur="3.2s" repeatCount="indefinite"/></g>
  </g>

  <!-- HUD -->
  <g stroke="{GOLD}" stroke-opacity=".5" stroke-width="1.5" fill="none">
    <path d="M{W - 392} 38v-14h16M{W - 30} 38v-14h-16M{W - 392} {H - 52}v14h16M{W - 30} {H - 52}v14h-16"/>
  </g>
  <g class="mono" font-size="11.5" fill="{MUTED}">
    <text x="{W - 26}" y="{H - 18}" text-anchor="end"><tspan fill="#ff5a4e" class="cursor">● </tspan>lato_quarry · {len(sample):,} of {len(points):,} pts · real capture</text>
  </g>
  <rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="18" fill="none" stroke="{HAIR}"/>
</g>
</svg>
"""


# --------------------------------------------------------------------------- #
# Pipeline: capture -> model -> twin, on the same quarry
# --------------------------------------------------------------------------- #

PW, PH = 1000, 300
PANEL_W, PANEL_GAP = 316, 18


class View:
    """Oblique view of the capture, fitted into a box on screen."""

    def __init__(self, points, box, angle=-32, tilt=0.55, exag=1.4, pad=6):
        self.cos, self.sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        self.tilt, self.exag = tilt, exag
        raw = [self.raw(*p) for p in points]
        x0, x1 = min(r[0] for r in raw), max(r[0] for r in raw)
        y0, y1 = min(r[1] for r in raw), max(r[1] for r in raw)
        bx, by, bw, bh = box
        self.k = min((bw - 2 * pad) / (x1 - x0), (bh - 2 * pad) / (y1 - y0))
        self.ox = bx + (bw - (x1 - x0) * self.k) / 2 - x0 * self.k
        self.oy = by + (bh - (y1 - y0) * self.k) / 2 - y0 * self.k

    def raw(self, x, y, z):
        rx, ry = x * self.cos - y * self.sin, x * self.sin + y * self.cos
        return rx, -ry * self.tilt - z * self.exag, ry

    def __call__(self, x, y, z):
        rx, ry, depth = self.raw(x, y, z)
        return self.ox + rx * self.k, self.oy + ry * self.k, depth


def panel_frame(i, step, name, tag):
    x = 8 + i * (PANEL_W + PANEL_GAP)
    return x, (
        f'<rect x="{x}" y="8" width="{PANEL_W}" height="{PH - 16}" rx="14" fill="{CARD}" stroke="{HAIR}"/>'
        f'<text x="{x + 20}" y="40" class="mono" font-size="12" fill="{GOLD}">{step}</text>'
        f'<text x="{x + 44}" y="41" class="sans" font-size="19" font-weight="800" fill="{PAPER}">{name}</text>'
        f'<text x="{x + PANEL_W - 18}" y="40" text-anchor="end" class="mono" font-size="10.5" fill="{MUTED}">{tag}</text>')


def capture_panel(points, x0):
    """Top-down site, a lawnmower flight plan, photo footprints appearing as the drone passes."""
    s = 0.37
    cx, cy = x0 + PANEL_W / 2, 58 + 110
    site = top_surface(points, 13)
    dots = [[] for _ in range(6)]
    for x, y, z in site:
        dots[min(int(z / RELIEF * 6), 5)].append(f"M{cx + x * s:.1f} {cy - y * s:.1f}h0")
    site_svg = "".join(
        f'<path d="{"".join(d)}" stroke="{ramp(0.2 + 0.9 * (k + .5) / 6)}" stroke-width="2.2" stroke-linecap="round" opacity=".6"/>'
        for k, d in enumerate(dots) if d)

    left, right = cx - 118, cx + 118
    rows = [cy - 88 + k * 25 for k in range(8)]
    path, pts = f"M{left} {rows[0]}", [(left, rows[0])]
    for k, yy in enumerate(rows):
        end = right if k % 2 == 0 else left
        path += f"H{end}"
        pts.append((end, yy))
        if k + 1 < len(rows):
            path += f"V{rows[k + 1]}"
            pts.append((end, rows[k + 1]))
    seg = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    total = sum(seg)
    dur = 16

    shots, spacing, walked = [], 26, 0.0
    for (a, b), length in zip(zip(pts, pts[1:]), seg):
        if a[1] != b[1]:          # turns between passes: no photos
            walked += length
            continue
        n = int(length // spacing)
        for k in range(n + 1):
            f = k / max(n, 1)
            px, py = a[0] + (b[0] - a[0]) * f, a[1]
            t = (walked + length * f) / total
            on = min(t + 0.005, 0.94)
            shots.append(
                f'<rect x="{px - 11:.1f}" y="{py - 14:.1f}" width="22" height="28" rx="1.5" fill="{GOLD}" '
                f'fill-opacity=".05" stroke="{GOLD}" stroke-opacity=".32" stroke-width=".8" opacity="0">'
                f'<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;{t:.3f};{on:.3f};.96;1" '
                f'dur="{dur}s" repeatCount="indefinite"/></rect>')
        walked += length

    rotor = "".join(f'<circle cx="{a}" cy="{b}" r="4.2" fill="{GOLD}" fill-opacity=".25" stroke="{GOLD}" stroke-width="1"/>'
                    for a, b in ((-6, -6), (6, -6), (-6, 6), (6, 6)))
    drone_top = (f'<g><animateMotion dur="{dur}s" repeatCount="indefinite" path="{path}"/>'
                 f'<path d="M-6 -6L6 6M-6 6L6 -6" stroke="{MUTED}" stroke-width="1.6"/>{rotor}'
                 f'<rect x="-3.2" y="-3.2" width="6.4" height="6.4" rx="1.5" fill="#2B3133" stroke="{GOLD}"/></g>')
    plan = f'<path d="{path}" fill="none" stroke="{GOLD}" stroke-opacity=".45" stroke-dasharray="4 4"/>'
    return site_svg + plan + "".join(shots) + drone_top


def model_panel(points, x0):
    """The same capture as a point cloud, assembling itself band by band."""
    sample = top_surface(points, 7.5, keep=lambda x, y: math.hypot(x - CENTER[0], y - CENTER[1]) <= DISC)
    view = View(sample, (x0 + 14, 54, PANEL_W - 28, PH - 96), tilt=0.72, exag=1.9)
    n_bands = 24
    bands = [[] for _ in range(n_bands)]
    for x, y, z in sample:
        sx, sy, _ = view(x, y, z)
        bands[min(int(z / RELIEF * n_bands), n_bands - 1)].append(f"M{sx:.1f} {sy:.1f}h0")
    out = []
    for k, d in enumerate(bands):
        if not d:
            continue
        a = 0.02 + 0.4 * k / n_bands
        out.append(
            f'<path d="{"".join(d)}" stroke="{ramp(0.3 + 0.85 * (k + .5) / n_bands)}" stroke-width="2.2" '
            f'stroke-linecap="round" opacity="0"><animate attributeName="opacity" values="0;0;.95;.95;0" '
            f'keyTimes="0;{a:.3f};{a + .04:.3f};.97;1" dur="8s" repeatCount="indefinite"/></path>')
    label = (f'<text x="{x0 + 20}" y="{PH - 24}" class="mono" font-size="10.5" fill="{MUTED}">'
             f'{len(points):,} points · {RELIEF:.0f} m of relief</text>')
    return "".join(out) + label


def twin_panel(points, x0):
    """A browser window with the quarry as a shaded surface, keypoints and a measurement."""
    bx, by, bw, bh = x0 + 14, 56, PANEL_W - 28, PH - 72
    vx, vy, vw, vh = bx, by + 23, bw, bh - 23
    nx, ny = 30, 22
    gx0, gy0, gx1, gy1 = BLOCK
    grid = height_grid(points, gx0, gy0, gx1, gy1, nx, ny)
    verts = [[(gx0 + (gx1 - gx0) * i / (nx - 1), gy0 + (gy1 - gy0) * j / (ny - 1), grid[j][i])
              for i in range(nx)] for j in range(ny)]
    view = View([v for row in verts for v in row], (vx, vy, vw, vh), tilt=0.62, exag=1.5, pad=14)

    light = (-0.45, 0.35, 0.82)
    quads = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a, b, c, d = verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]
            u = [c[k] - a[k] for k in range(3)]
            w = [d[k] - b[k] for k in range(3)]
            n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            lam = max(0.0, sum(n[k] * light[k] for k in range(3)) / (math.sqrt(sum(k * k for k in n)) or 1))
            zmean = (a[2] + b[2] + c[2] + d[2]) / 4
            proj = [view(*p) for p in (a, b, c, d)]
            depth = sum(p[2] for p in proj) / 4
            color = shade(ramp(0.12 + 0.95 * zmean / RELIEF), 0.35 + 0.85 * lam)
            quads.append((-depth, "M" + "L".join(f"{p[0]:.1f} {p[1]:.1f}" for p in proj) + "Z", color))
    quads.sort()
    surface = "".join(f'<path d="{d}" fill="{c}" stroke="{c}" stroke-width=".5"/>' for _, d, c in quads)

    # keypoints: the summit, the lowest ground near it, and a second high point further off
    nodes = [(verts[j][i][2], i, j) for j in range(2, ny - 2) for i in range(2, nx - 2)]
    hi = max(nodes)
    lo = min(v for v in nodes if math.hypot(v[1] - hi[1], v[2] - hi[2]) <= 9)
    far = max(v for v in nodes if math.hypot(v[1] - hi[1], v[2] - hi[2]) >= 12)
    world = lambda v: verts[v[2]][v[1]]
    screen = lambda v: view(*world(v))[:2]

    pins = []
    for k, v in enumerate((hi, lo, far)):
        px, py = screen(v)
        pins.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="none" stroke="{GOLD}" stroke-width="1.5">'
            f'<animate attributeName="r" values="4;13" dur="2.4s" begin="{k * .8}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values=".9;0" dur="2.4s" begin="{k * .8}s" repeatCount="indefinite"/></circle>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.2" fill="{GOLD}" stroke="{INK}" stroke-width="1.6"/>')
    (hx, hy), (lx, ly) = screen(hi), screen(lo)
    label = f"{math.dist(world(hi), world(lo)):.1f} m"
    lw = 14 + 6.6 * len(label)
    mx = min(max((hx + lx) / 2 - lw / 2, vx + 8), vx + vw - lw - 8)
    my = min(hy, ly) - 30
    measure = (f'<path d="M{hx:.1f} {hy:.1f}L{lx:.1f} {ly:.1f}" stroke="#FDF6C0" stroke-width="1.3" stroke-dasharray="4 3"/>'
               f'<g transform="translate({mx:.1f},{my:.1f})"><rect width="{lw:.0f}" height="19" rx="9.5" fill="{INK}" '
               f'stroke="{GOLD}" stroke-opacity=".7"/><text x="{lw / 2:.0f}" y="13.2" text-anchor="middle" class="mono" '
               f'font-size="10.5" fill="#FDF6C0">{label}</text></g>')

    chrome = (f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="9" fill="#161B1A" stroke="{HAIR}"/>'
              f'<path d="M{bx} {by + 22}H{bx + bw}" stroke="{HAIR}"/>'
              + "".join(f'<circle cx="{bx + 13 + k * 11}" cy="{by + 11}" r="3.2" fill="{c}"/>'
                        for k, c in enumerate(("#ff5a4e", "#f0c835", "#3fb97a")))
              + f'<rect x="{bx + 50}" y="{by + 4}" width="{bw - 64}" height="14" rx="7" fill="{INK}"/>'
              f'<text x="{bx + 60}" y="{by + 14.5}" class="mono" font-size="9.5" fill="{MUTED}">'
              f'twin / lato_quarry</text>'
              f'<text x="{bx + bw - 10}" y="{by + bh - 10}" text-anchor="end" class="mono" font-size="9.5" '
              f'fill="{MUTED}">no download · no plugin · no licence</text>')
    return chrome + f'<g clip-path="url(#twin{x0})">{surface}{measure}{"".join(pins)}</g>', (vx, vy, vw, vh)


def pipeline_svg(points):
    parts, clips = [], []
    x, frame = panel_frame(0, "01", "Capture", "RTK drone · 360°")
    parts.append(frame + capture_panel(points, x))
    x, frame = panel_frame(1, "02", "Model", "point cloud · mesh · DTM")
    parts.append(frame + model_panel(points, x))
    x, frame = panel_frame(2, "03", "Twin", "opens in a browser")
    twin, (cx, cy, cw, ch) = twin_panel(points, x)
    clips.append(f'<clipPath id="twin{x}"><rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="0"/></clipPath>')
    parts.append(frame + twin)
    arrows = "".join(
        f'<g transform="translate({8 + (k + 1) * (PANEL_W + PANEL_GAP) - PANEL_GAP / 2},{PH / 2})">'
        f'<circle r="10" fill="{INK}" stroke="{GOLD}" stroke-opacity=".6"/>'
        f'<path d="M-3 -4L2 0L-3 4" fill="none" stroke="{GOLD}" stroke-width="1.8" stroke-linecap="round"/></g>'
        for k in range(2))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {PW} {PH}" width="{PW}" height="{PH}" role="img" aria-label="Capture, model, twin: one engine, shown on the Lato quarry">
<title>One engine: capture, model, twin. All three panels are drawn from the same real Aeromine capture of the Lato quarry.</title>
<defs>{"".join(clips)}<style>.sans {{ font-family: {SANS}; }} .mono {{ font-family: {MONO}; }}</style></defs>
<rect width="{PW}" height="{PH}" rx="18" fill="{INK}"/>
{"".join(parts)}
{arrows}
</svg>
"""


# --------------------------------------------------------------------------- #
# STL: the quarry as a solid terrain block
# --------------------------------------------------------------------------- #

BLOCK = (-300.0, -150.0, 170.0, 190.0)    # fully covered rectangle of the capture
RIDGE = (-170.0, -130.0, 150.0, 150.0)    # tighter crop on the ridge, for the inline STL
PLINTH = 8.0                              # metres of block below the lowest ground


def terrain_triangles(points, rect, nx, ny):
    x0, y0, x1, y1 = rect
    grid = height_grid(points, x0, y0, x1, y1, nx, ny)
    base = min(min(row) for row in grid) - PLINTH
    xs = [x0 + (x1 - x0) * i / (nx - 1) for i in range(nx)]
    ys = [y0 + (y1 - y0) * j / (ny - 1) for j in range(ny)]
    # centre the block on the origin so viewers orbit around it
    ox, oy = (x0 + x1) / 2, (y0 + y1) / 2
    v = lambda i, j: (xs[i] - ox, ys[j] - oy, grid[j][i])
    tris = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a, b, c, d = v(i, j), v(i + 1, j), v(i + 1, j + 1), v(i, j + 1)
            tris += [(a, b, c), (a, c, d)]
    edges = ([(v(i, 0), v(i + 1, 0)) for i in range(nx - 1)]
             + [(v(nx - 1, j), v(nx - 1, j + 1)) for j in range(ny - 1)]
             + [(v(i + 1, ny - 1), v(i, ny - 1)) for i in range(nx - 1)]
             + [(v(0, j + 1), v(0, j)) for j in range(ny - 1)])
    for p, q in edges:
        pb, qb = (p[0], p[1], base), (q[0], q[1], base)
        tris += [(p, pb, qb), (p, qb, q)]
    corners = [(xs[0] - ox, ys[0] - oy, base), (xs[-1] - ox, ys[0] - oy, base),
               (xs[-1] - ox, ys[-1] - oy, base), (xs[0] - ox, ys[-1] - oy, base)]
    tris += [(corners[0], corners[2], corners[1]), (corners[0], corners[3], corners[2])]
    return tris


def normal(a, b, c):
    u = [b[k] - a[k] for k in range(3)]
    w = [c[k] - a[k] for k in range(3)]
    n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
    length = math.sqrt(sum(k * k for k in n)) or 1
    return tuple(k / length for k in n)


def stl_ascii(tris, name):
    lines = [f"solid {name}"]
    for a, b, c in tris:
        n = normal(a, b, c)
        lines += [f"facet normal {' '.join(num(k, 2) for k in n)}", "outer loop",
                  *(f"vertex {' '.join(num(k) for k in p)}" for p in (a, b, c)),
                  "endloop", "endfacet"]
    lines.append(f"endsolid {name}")
    return "\n".join(lines) + "\n"


def stl_binary(tris, name):
    header = f"{name}: Lato quarry, real Aeromine capture, metres".encode()[:80].ljust(80, b" ")
    body = b"".join(struct.pack("<12fH", *normal(a, b, c), *a, *b, *c, 0) for a, b, c in tris)
    return header + struct.pack("<I", len(tris)) + body


# --------------------------------------------------------------------------- #

def main():
    points = load_cloud()
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "header.svg").write_text(header_svg(points))
    (ASSETS / "pipeline.svg").write_text(pipeline_svg(points))
    full = terrain_triangles(points, BLOCK, 158, 115)
    (ASSETS / "lato-quarry.stl").write_bytes(stl_binary(full, "lato_quarry"))

    light = terrain_triangles(points, RIDGE, 25, 22)
    readme = ROOT / "README.md"
    text = readme.read_text()
    block = f"<!-- STL:START -->\n```stl\n{stl_ascii(light, 'lato_quarry')}```\n<!-- STL:END -->"
    text = re.sub(r"<!-- STL:START -->.*?<!-- STL:END -->", lambda _: block, text, flags=re.S)
    readme.write_text(text)
    print(f"wrote assets/header.svg, assets/pipeline.svg, assets/lato-quarry.stl "
          f"({len(full):,} triangles) and the README STL block ({len(light):,} triangles)")


if __name__ == "__main__":
    main()
