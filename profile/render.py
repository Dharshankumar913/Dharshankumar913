#!/usr/bin/env python3
"""Generates the animated SVG cards for the GitHub profile README.

Usage:  GITHUB_TOKEN=... python profile/render.py        (animated)
        STATIC=1 python profile/render.py                (final frame only)
Every card is a self-contained SVG: inline CSS keyframes + SMIL, no JavaScript,
fonts subset to the characters used and embedded as base64 WOFF.
"""
import base64, datetime as dt, html, io, json, math, os, pathlib, random, re, subprocess, urllib.request
from fontTools import subset as ftsubset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "cards"
USER = os.environ.get("PROFILE_USER", "Dharshankumar913")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
STATIC = os.environ.get("STATIC") == "1"

BG, BORDER, TEXT, MUTED = "#0F1012", "#26292E", "#F3EEE6", "#A29C94"
TANG, BUTTER, SAGE, BLUSH = "#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1"
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]
DARK = "#1A1208"
FALLBACKS = []  # which data sources fell back to sample data

ME = dict(
    name="Dharshan Kumar K", user=USER,
    roles=["Software Developer", "Data Science Enthusiast", "AI/ML Explorer", "Full-Stack Learner"],
    location="Chennai, India",
    college="SRM Institute of Science and Technology",
    degree="B.Tech ECE with Data Science",
    line3="3rd Year  ·  CGPA 9.49  ·  Learning React",
    status="Open to placements",
    leetcode=dict(user="VcQSWfx7co", solved=15, target=100),
    about=[
        "Hey! Who are you?",
        "Dharshan Kumar K, a 3rd-year ECE with Data Science student at SRM Institute of Science and Technology, Chennai.",
        "What are you aiming for?",
        "A Software Developer role through IT placements. CGPA 9.49 so far.",
        "What do you code in?",
        "Java, Python, C and SQL, plus HTML, CSS and JavaScript. React is what I'm learning now.",
        "What have you built?",
        "CrowdPulse, Pocket Comm, a salary predictor and EchoSense AI. DSA, OOP, AI/ML and Data Science keep me busy.",
    ],
    projects=[
        ("CrowdPulse", TANG, "IoT + AI",
         "IoT multi-sensor hardware telemetry with AI-powered real-time crowd density estimation for smarter crowd management and public safety.",
         [("t", "Telemetry"), ("t", "Multi-sensor"), ("t", "Crowd density")]),
        ("Pocket Comm", BLUSH, "ESP32 · LoRa",
         "Low-cost, long-range emergency messaging using ESP32 and LoRa SX1278 for areas with no cellular network.",
         [("espressif", "ESP32"), ("t", "LoRa SX1278")]),
        ("Employee Salary Prediction & Compensation Analytics", SAGE, "Python",
         "Predicts employee salaries with Python and Scikit-learn, comparing Linear Regression, Random Forest, Gradient Boosting and XGBoost.",
         [("pandas", "Pandas"), ("numpy", "NumPy"), ("scikitlearn", "Scikit-learn"), ("t", "XGBoost")]),
        ("EchoSense AI", BUTTER, "AI / ML",
         "AI system that identifies environmental sounds and converts them into visual alerts for deaf and hard-of-hearing users.",
         [("t", "Audio events"), ("t", "Accessibility")]),
    ],
)
GH_URL = f"https://github.com/{USER}"
LINKS = [("github", "GitHub", GH_URL),
         ("linkedin", "LinkedIn", "https://www.linkedin.com/in/dharshan-kumar-36a59b32b/"),
         ("gmail", "Email", "mailto:dharshankumar1441@gmail.com"),
         ("leetcode", "LeetCode", "https://leetcode.com/u/VcQSWfx7co/")]
FOOTER = "Thanks for stopping by — let's build something that scales."

ICONS = json.load(open(ROOT / "icons.json"))
BRAND = {"openjdk": "E76F00", "intellijidea": "FC801D", "github": "181717", "visualstudiocode": "007ACC"}


def esc(s):
    return html.escape(str(s), quote=True)


# ───────────────────────── fonts ─────────────────────────
def ensure_fonts():
    if not (ROOT / "node_modules/@fontsource/bricolage-grotesque").exists():
        subprocess.run(["npm", "install", "--prefix", str(ROOT), "--no-audit", "--no-fund", "--silent",
                        "@fontsource/bricolage-grotesque", "@fontsource/fragment-mono"], check=True)


class Font:
    def __init__(s, path):
        s.path = path
        s.tt = TTFont(path)
        s.cmap, s.hm, s.upm = s.tt.getBestCmap(), s.tt["hmtx"], s.tt["head"].unitsPerEm

    def w(s, text, size):
        tot = 0
        for ch in text:
            g = s.cmap.get(ord(ch))
            if g is None:
                print("  ! glyph missing:", repr(ch))
                g = s.cmap[ord("?")]
            tot += s.hm[g][0]
        return tot * size / s.upm

    def b64(s, chars):
        o = ftsubset.Options()
        o.layout_features = ["kern", "liga"]
        o.name_IDs = []
        o.notdef_outline = True
        f = TTFont(s.path)
        sub = ftsubset.Subsetter(o)
        sub.populate(text="".join(sorted(chars | {" "})))
        sub.subset(f)
        f.flavor = "woff"
        buf = io.BytesIO()
        f.save(buf)
        return base64.b64encode(buf.getvalue()).decode()


def load_fonts():
    ensure_fonts()
    d = ROOT / "node_modules/@fontsource"
    return {"F500": Font(d / "bricolage-grotesque/files/bricolage-grotesque-latin-500-normal.woff"),
            "F700": Font(d / "bricolage-grotesque/files/bricolage-grotesque-latin-700-normal.woff"),
            "F800": Font(d / "bricolage-grotesque/files/bricolage-grotesque-latin-800-normal.woff"),
            "FM": Font(d / "fragment-mono/files/fragment-mono-latin-400-normal.woff")}


FONTS = {}
WEIGHT = {"F500": 500, "F700": 700, "F800": 800, "FM": 400}


def tw(text, f, size):
    return FONTS[f].w(text, size)


def wrap(text, f, size, maxw):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if tw(t, f, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def fit(text, f, size, maxw, lo=14):
    while size > lo and tw(text, f, size) > maxw:
        size -= 1
    return size


# ───────────────────────── card scaffold ─────────────────────────
class Card:
    def __init__(s, name, w, h, label, bg=BG, stroke=BORDER, frame=True):
        s.name, s.w, s.h, s.label = name, w, h, label
        s.b, s.defs, s.acss, s.chars, s.n = [], [], [], {}, 0
        if frame:
            s.b.append(f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="18" fill="{bg}" stroke="{stroke}"/>')

    def id(s, p="k"):
        s.n += 1
        return f"{p}{s.n}"

    def add(s, x):
        s.b.append(x)

    def anim(s, css):
        if not STATIC:
            s.acss.append(css)

    def smil(s, x):
        return "" if STATIC else x

    def text(s, x, y, t, f="F500", size=16, fill=TEXT, anchor="start", cls="", extra=""):
        s.chars.setdefault(f, set()).update(t)
        c = f' class="{cls}"' if cls else ""
        s.b.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{f},sans-serif" font-size="{size}" fill="{fill}" '
                   f'text-anchor="{anchor}"{c}{extra}>{esc(t)}</text>')

    def svg(s):
        ff = "".join(f"@font-face{{font-family:{f};font-weight:{WEIGHT[f]};src:url(data:font/woff;base64,{FONTS[f].b64(ch)}) format('woff');}}"
                     for f, ch in s.chars.items())
        css = ff + "text{white-space:pre}"
        if not STATIC:
            css += ".rm{display:none}" + "".join(s.acss)
            css += "@media (prefers-reduced-motion:reduce){*{animation:none!important}.mo{display:none}.rm{display:inline}}"
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {s.w} {s.h}" width="{s.w}" height="{s.h}" '
                f'role="img" aria-label="{esc(s.label)}"><style>{css}</style><defs>{"".join(s.defs)}</defs>{"".join(s.b)}</svg>')

    def save(s):
        OUT.mkdir(parents=True, exist_ok=True)
        data = s.svg()
        (OUT / f"{s.name}.svg").write_text(data, encoding="utf-8")
        print(f"  {s.name}.svg  {len(data)/1024:.0f} KB")


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    ra, rb = hex_rgb(a), hex_rgb(b)
    return "#%02x%02x%02x" % tuple(round(ra[i] + (rb[i] - ra[i]) * t) for i in range(3))


def shade(h, k):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v * k))) for v in hex_rgb(h))


def brand(key):
    h = "#" + BRAND.get(key, ICONS[key]["hex"])
    r, g, b = hex_rgb(h)
    return shade(h, 0.62) if (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.62 else h


BALL_DEFS = ('<radialGradient id="ballg" cx=".35" cy=".3" r=".85"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".55" stop-color="#E2DACB"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>'
             '<radialGradient id="rim" cx=".5" cy=".5" r=".5"><stop offset=".78" stop-color="#3a3024" stop-opacity="0"/><stop offset="1" stop-color="#3a3024" stop-opacity=".4"/></radialGradient>'
             '<radialGradient id="shd" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#000" stop-opacity=".55"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>')


def ball(key, r=22):
    sc = r * 1.05 / 24
    return (f'<ellipse cx="0" cy="{r*1.12:.1f}" rx="{r*.85:.1f}" ry="{r*.2:.1f}" fill="url(#shd)"/>'
            f'<circle r="{r}" fill="url(#ballg)"/><circle r="{r}" fill="url(#rim)"/>'
            f'<path transform="translate({-12*sc:.2f},{-12*sc:.2f}) scale({sc:.3f})" d="{ICONS[key]["path"]}" fill="{brand(key)}"/>'
            f'<ellipse cx="{-r*.32:.1f}" cy="{-r*.5:.1f}" rx="{r*.36:.1f}" ry="{r*.19:.1f}" fill="#fff" opacity=".75" transform="rotate(-28 {-r*.32:.1f} {-r*.5:.1f})"/>')


def logo(key, x, y, size, fill):
    sc = size / 24
    return f'<path transform="translate({x:.1f},{y:.1f}) scale({sc:.3f})" d="{ICONS[key]["path"]}" fill="{fill}"/>'


def fmt(d):
    return f"{d:%b} {d.day}, {d.year}"


def short(d):
    return f"{d:%b} {d.day}"


def heat_level(n, mx):
    if n <= 0:
        return 0
    q = n / mx
    return 1 if q <= .15 else 2 if q <= .35 else 3 if q <= .6 else 4 if q <= .85 else 5


# ───────────────────────── data ─────────────────────────
def http(url, data=None, headers=None, binary=False):
    h = {"User-Agent": "profile-cards"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=25) as r:
        b = r.read()
    return b if binary else b.decode("utf-8", "replace")


GQL = """query($login:String!){user(login:$login){name avatarUrl createdAt followers{totalCount}
repositories(ownerAffiliations:OWNER,isFork:false,first:100,privacy:PUBLIC){totalCount nodes{stargazerCount
languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
repositoriesContributedTo(first:1,contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]){totalCount}
pullRequests{totalCount} issues{totalCount}
contributionsCollection{totalCommitContributions restrictedContributionsCount
contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""


def from_graphql():
    body = json.dumps({"query": GQL, "variables": {"login": USER}}).encode()
    r = json.loads(http("https://api.github.com/graphql", body,
                        {"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"}))["data"]["user"]
    cc = r["contributionsCollection"]
    langs = {}
    for n in r["repositories"]["nodes"]:
        for e in n["languages"]["edges"]:
            v = langs.setdefault(e["node"]["name"], [0, e["node"]["color"] or "#8a8f98"])
            v[0] += e["size"]
    days = [(dt.date.fromisoformat(d["date"]), d["contributionCount"])
            for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    return dict(followers=r["followers"]["totalCount"], stars=sum(n["stargazerCount"] for n in r["repositories"]["nodes"]),
                repos=r["repositories"]["totalCount"], commits=cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
                prs=r["pullRequests"]["totalCount"], issues=r["issues"]["totalCount"],
                contributed=r["repositoriesContributedTo"]["totalCount"],
                created=dt.date.fromisoformat(r["createdAt"][:10]), days=days,
                langs=sorted(((k, v[0], v[1]) for k, v in langs.items()), key=lambda x: -x[1]))


def from_public():
    """No token: public REST API + the public contribution calendar page."""
    u = json.loads(http(f"https://api.github.com/users/{USER}"))
    repos = json.loads(http(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner"))
    repos = [r for r in repos if not r["fork"]]
    langs = {}
    for r in repos[:30]:
        for k, v in json.loads(http(r["languages_url"])).items():
            langs[k] = langs.get(k, 0) + v
    page = http(f"https://github.com/users/{USER}/contributions")
    tips = {m[0]: m[1] for m in re.findall(r'for="(contribution-day-component-[\d-]+)"[^>]*>\s*(No|\d+) contribution', page)}
    days = []
    for td in re.findall(r"<td[^>]*ContributionCalendar-day[^>]*>", page):
        d, i = re.search(r'data-date="([\d-]+)"', td), re.search(r'id="([^"]+)"', td)
        if d and i:
            v = tips.get(i.group(1), "0")
            days.append((dt.date.fromisoformat(d.group(1)), 0 if v == "No" else int(v)))
    days.sort()
    if len(days) < 300:
        raise RuntimeError("calendar not parsed")
    cnt = lambda q: json.loads(http("https://api.github.com/search/issues?per_page=1&q=" + q))["total_count"]
    return dict(followers=u["followers"], stars=sum(r["stargazers_count"] for r in repos), repos=u["public_repos"],
                commits=sum(n for _, n in days), prs=cnt(f"author:{USER}+type:pr"), issues=cnt(f"author:{USER}+type:issue"),
                contributed=0, created=dt.date.fromisoformat(u["created_at"][:10]), days=days,
                langs=sorted(((k, v, "") for k, v in langs.items()), key=lambda x: -x[1]))


def sample_data():
    rnd = random.Random(42)
    end = dt.date.today()
    start = end - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    days, d = [], start
    while d <= end:
        base = rnd.random() ** 2.2
        days.append((d, int(base * 12) if rnd.random() > .35 and d.weekday() < 6 else 0))
        d += dt.timedelta(days=1)
    return dict(followers=12, stars=9, repos=14, commits=sum(n for _, n in days) - 40, prs=11, issues=4, contributed=6,
                created=end - dt.timedelta(days=900), days=days,
                langs=[("Python", 52000, "#3572A5"), ("Java", 31000, "#b07219"), ("C", 14000, "#8a8f98"),
                       ("JavaScript", 9000, "#f1e05a"), ("HTML", 6000, "#e34c26"), ("CSS", 4000, "#563d7c")])


def fetch_achievements():
    page = http(f"https://github.com/{USER}?tab=achievements")
    known = ["Pull Shark", "Quickdraw", "YOLO", "Starstruck", "Galaxy Brain", "Pair Extraordinaire", "Public Sponsor",
             "Open Sourcerer", "Heart On Your Sleeve", "Arctic Code Vault Contributor", "Mars 2020 Contributor",
             "Security Advisory Credit", "Highlight", "GitHub Star", "Developer Program Member"]
    out = []
    for m in re.finditer(r"<h3[^>]*>\s*([^<]+?)\s*</h3>", page):
        name = html.unescape(m.group(1))
        if name in known and name not in [o[0] for o in out]:
            t = re.search(r">\s*x(\d+)\s*<", page[m.end():m.end() + 900])
            out.append((name, int(t.group(1)) if t else 1))
    return out


def placeholder_avatar():
    im = Image.new("RGB", (256, 256))
    px = im.load()
    for y in range(256):
        for x in range(256):
            px[x, y] = tuple(int(a + (b - a) * (x + y) / 510) for a, b in zip(hex_rgb(TANG), hex_rgb(BUTTER)))
    d = ImageDraw.Draw(im)
    d.ellipse((78, 52, 178, 152), fill=hex_rgb(DARK))
    d.ellipse((38, 160, 218, 330), fill=hex_rgb(DARK))
    return im


def load_data():
    D = None
    try:
        D = from_graphql() if TOKEN else from_public()
        print("data:", "GraphQL" if TOKEN else "public REST/HTML")
    except Exception as e:
        print("  ! live data failed:", e)
        D = sample_data()
        FALLBACKS.append("stats")
    try:
        ach = fetch_achievements()
    except Exception as e:
        print("  ! achievements failed:", e)
        ach = []
    D["ach_sample"] = not ach
    if not ach:
        ach = [("Pull Shark", 2), ("Quickdraw", 1), ("YOLO", 1), ("Starstruck", 1)]
        FALLBACKS.append("achievements")
    D["ach"] = ach
    try:
        im = Image.open(io.BytesIO(http(f"https://avatars.githubusercontent.com/{USER}?s=256", binary=True))).convert("RGB")
    except Exception as e:
        print("  ! avatar failed:", e)
        im = placeholder_avatar()
        FALLBACKS.append("avatar")
    w, h = im.size
    m = min(w, h)
    im = im.crop(((w - m) // 2, (h - m) // 2, (w - m) // 2 + m, (h - m) // 2 + m)).resize((256, 256), Image.LANCZOS)
    D["avatar"] = im
    buf = io.BytesIO()
    im.resize((200, 200), Image.LANCZOS).save(buf, "JPEG", quality=82)
    D["avatar_b64"] = base64.b64encode(buf.getvalue()).decode()
    # derived
    days = sorted(D["days"])
    D["days"] = days
    today = days[-1][0]
    D["today"] = today
    D["total"] = sum(n for _, n in days[-365:])
    cur = best = run = 0
    cs = bs = rs = None
    for d, n in days:
        if n > 0:
            if run == 0:
                rs = d
            run += 1
            if run > best:
                best, bs, be = run, rs, d
        else:
            run = 0
    k = len(days) - 1
    if days[k][1] == 0:
        k -= 1
    ce = days[k][0] if k >= 0 else today
    while k >= 0 and days[k][1] > 0:
        cur += 1
        cs = days[k][0]
        k -= 1
    D["cur"], D["cur_range"] = cur, ((cs, ce) if cur else None)
    D["best"], D["best_range"] = best, ((bs, be) if best else None)
    D["years"] = max(0, (today - D["created"]).days / 365.25)
    sc = 2 * (1 - 2 ** -(D["commits"] / 250)) + 3 * (1 - 2 ** -(D["prs"] / 50)) + (1 - 2 ** -(D["issues"] / 25)) \
        + 4 * (D["stars"] / 50 / (1 + D["stars"] / 50)) + D["followers"] / 10 / (1 + D["followers"] / 10)
    pct = (1 - sc / 11) * 100
    D["rank_pct"] = pct
    D["rank"] = "S" if pct <= 1 else "A+" if pct <= 12.5 else "A" if pct <= 25 else "A-" if pct <= 37.5 else "B+" if pct <= 50 else "B"
    return D


def sample_chip(c, x, y, what=None):
    if FALLBACKS and (what is None or what in FALLBACKS):
        t = "SAMPLE DATA"
        w = tw(t, "FM", 11) + 16
        c.add(f'<rect x="{x - w:.1f}" y="{y}" width="{w:.1f}" height="20" rx="10" fill="none" stroke="{MUTED}" stroke-dasharray="3 3"/>')
        c.text(x - w / 2, y + 14, t, "FM", 11, MUTED, "middle")


# ───────────────────────── 1 header ─────────────────────────
def card_header(D):
    c = Card("01-header", 1280, 470, f"{ME['name']} — GitHub profile header")
    cx, cy = 250, 235
    c.defs += [BALL_DEFS,
               f'<linearGradient id="rg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{TANG}"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{SAGE}"/></linearGradient>',
               f'<clipPath id="av"><circle cx="{cx}" cy="{cy}" r="100"/></clipPath>',
               '<linearGradient id="sw" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>']
    c.anim(f".spin{{transform-origin:{cx}px {cy}px;animation:spin 9s linear infinite}}@keyframes spin{{to{{transform:rotate(360deg)}}}}")
    c.anim(".tl{transform-box:fill-box;transform-origin:center;animation:tile 14s cubic-bezier(.2,.8,.2,1) var(--d) infinite backwards}"
           "@keyframes tile{0%{transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0}4%{opacity:1}26%,80%{transform:none;opacity:1}"
           "90%,100%{transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0}}"
           ".ph{animation:ph 14s linear infinite}@keyframes ph{0%,28%{opacity:0}38%,80%{opacity:1}86%,100%{opacity:0}}"
           ".sc{animation:sc 14s linear infinite}@keyframes sc{0%,40%{transform:translateX(-90px);opacity:0}41%{opacity:1}55%{transform:translateX(190px);opacity:1}56%,100%{opacity:0}}"
           ".hb{animation:hb 3.2s ease-in-out infinite}@keyframes hb{0%,100%{opacity:.55}50%{opacity:1}}"
           ".orb{transform-origin:@@;animation:orb 40s linear infinite}@keyframes orb{to{transform:rotate(360deg)}}"
           ".orbi{transform-box:fill-box;transform-origin:center;animation:orbi 40s linear infinite}@keyframes orbi{to{transform:rotate(-360deg)}}"
           ".pls{animation:pls 2s ease-in-out infinite}@keyframes pls{0%,100%{opacity:1}50%{opacity:.35}}".replace("@@", f"{cx}px {cy}px"))
    # halo of weekly bars
    weeks = [sum(n for _, n in D["days"][i * 7:(i + 1) * 7]) for i in range(len(D["days"]) // 7)][-52:]
    mx = max(weeks) or 1
    for i, v in enumerate(weeks):
        a = -math.pi / 2 + i * 2 * math.pi / 52
        ln = 6 + 40 * (v / mx) ** .7
        col = HEAT[max(1, heat_level(v, mx))]
        c.add(f'<line class="hb" style="animation-delay:{i * .06:.2f}s" x1="{cx + 124 * math.cos(a):.1f}" y1="{cy + 124 * math.sin(a):.1f}" '
              f'x2="{cx + (124 + ln) * math.cos(a):.1f}" y2="{cy + (124 + ln) * math.sin(a):.1f}" stroke="{col}" stroke-width="5" stroke-linecap="round"/>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="200" fill="none" stroke="{BORDER}" stroke-width="1.5" stroke-dasharray="3 7"/>')
    c.add(f'<circle class="spin" cx="{cx}" cy="{cy}" r="112" fill="none" stroke="url(#rg)" stroke-width="6" stroke-linecap="round" stroke-dasharray="560 144"/>')
    # avatar: tiles -> photo
    if not STATIC:
        sm = D["avatar"].resize((24, 24), Image.LANCZOS)
        rnd, t = random.Random(7), 200 / 24
        for j in range(24):
            for i in range(24):
                if math.hypot(i + .5 - 12, j + .5 - 12) <= 12:
                    r, g, b = sm.getpixel((i, j))
                    dx, dy = rnd.choice([-1, 1]) * rnd.randint(90, 260), rnd.choice([-1, 1]) * rnd.randint(90, 260)
                    c.add(f'<rect class="tl" x="{cx - 100 + i * t:.2f}" y="{cy - 100 + j * t:.2f}" width="{t + .5:.2f}" height="{t + .5:.2f}" rx="1.5" '
                          f'fill="#{r:02x}{g:02x}{b:02x}" style="--dx:{dx}px;--dy:{dy}px;--r:{rnd.randint(-200, 200)}deg;--d:{rnd.random() * .8:.2f}s"/>')
    c.add(f'<g clip-path="url(#av)"><image class="ph" href="data:image/jpeg;base64,{D["avatar_b64"]}" x="{cx - 100}" y="{cy - 100}" width="200" height="200"/>'
          + (f'<rect class="sc" x="{cx - 170}" y="{cy - 100}" width="80" height="200" fill="url(#sw)"/>' if not STATIC else "") + "</g>")
    # orbiting tech logos
    keys = ["openjdk", "python", "c", "javascript", "react", "mysql", "git", "github"]
    for i, k in enumerate(keys):
        a = i * 2 * math.pi / 8 - math.pi / 2
        x, y = cx + 200 * math.cos(a), cy + 200 * math.sin(a)
        inner = f'<g transform="translate({x:.1f},{y:.1f})"><g class="orbi">{ball(k, 17)}</g></g>'
        c.add(f'<g class="orb">{inner}</g>' if not STATIC else inner)
    # status bubble
    tw_ = tw(ME["status"], "FM", 12) + 40
    c.add(f'<rect x="24" y="22" width="{tw_:.1f}" height="30" rx="15" fill="#17191C" stroke="{BORDER}"/>'
          f'<circle class="pls" cx="42" cy="37" r="5" fill="#62D26F"/>')
    c.text(54, 41.5, ME["status"], "FM", 12, TEXT)
    sample_chip(c, 1256, 20)
    # right column
    X = 500
    c.text(X, 66, "~/github", "FM", 20, MUTED)
    c.text(X + tw("~/github ", "FM", 20), 66, "$", "FM", 20, TANG)
    c.text(X + tw("~/github $ ", "FM", 20), 66, "whoami", "FM", 20, TEXT)
    c.text(X - 3, 150, ME["name"], "F800", 70, TEXT)
    # typewriter role line
    ry, rs = 212, 30
    c.text(X, ry, ">", "FM", rs, TANG)
    rx0 = X + tw("> ", "FM", rs)
    n = len(ME["roles"])
    for i, role in enumerate(ME["roles"]):
        W = tw(role, "FM", rs)
        inner = (f'<text x="{rx0:.1f}" y="{ry}" font-family="FM,monospace" font-size="{rs}" fill="{BUTTER}" xml:space="preserve">{esc(role)}</text>')
        c.chars.setdefault("FM", set()).update(role)
        if STATIC:
            if i == 0:
                c.add(inner + f'<rect x="{rx0 + W + 3:.1f}" y="{ry - 24}" width="15" height="29" fill="{TANG}"/>')
            continue
        a, b = i * 100 / n, (i + 1) * 100 / n
        steps = len(role)
        c.anim(f".r{i}{{animation:ro{i} 16s linear infinite}}@keyframes ro{i}{{0%,{a:.2f}%{{opacity:0}}{a + .01:.2f}%,{b - .5:.2f}%{{opacity:1}}{b:.2f}%,100%{{opacity:0}}}}"
               f".t{i}{{animation:ty{i} 16s infinite}}@keyframes ty{i}{{0%,{a:.2f}%{{transform:translateX(0);animation-timing-function:steps({steps},end)}}"
               f"{a + 12:.2f}%,100%{{transform:translateX({W:.1f}px)}}}}")
        c.add(f'<g class="r{i}" opacity="{1 if i == 0 else 0}">{inner}<g class="t{i}"><rect x="{rx0 + 3:.1f}" y="{ry - 24}" width="{W + 30:.1f}" height="34" fill="{BG}"/>'
              f'<rect x="{rx0 - 1:.1f}" y="{ry - 24}" width="15" height="29" fill="{TANG}"/></g></g>')
    # info lines with drawn icons
    icons = [("M8 1C5 1 3 3.2 3 6c0 3.6 5 9 5 9s5-5.4 5-9c0-2.8-2-5-5-5zm0 7.2A2.2 2.2 0 1 1 8 3.8a2.2 2.2 0 0 1 0 4.4z", SAGE, ME["location"]),
             ("M8 2 0 6l8 4 6-3v5h1.5V6.3L16 6zM3 9v3c0 1.2 2.2 2.5 5 2.5s5-1.3 5-2.5V9l-5 2.5z", BLUSH, f"{ME['college']}  ·  {ME['degree']}"),
             ("M1 2.5h5.2c1 0 1.8.8 1.8 1.8V14c0-.8-.7-1.5-1.5-1.5H1zM15 2.5H9.8C8.8 2.5 8 3.3 8 4.3V14c0-.8.7-1.5 1.5-1.5H15z", BUTTER, ME["line3"])]
    for i, (p, col, t) in enumerate(icons):
        y = 262 + i * 36
        c.add(f'<path transform="translate({X},{y - 15}) scale(1.15)" d="{p}" fill="{col}"/>')
        c.text(X + 30, y, t, "F500", 19, TEXT)
    # stats
    stats = [("followers", "FOLLOWERS", TANG), ("stars", "STARS", BUTTER), ("repos", "REPOS", SAGE), ("total", "CONTRIBUTIONS · 1Y", BLUSH)]
    for i, (k, lab, col) in enumerate(stats):
        x = X + i * 190
        c.text(x, 408, f"{D[k]:,}", "F800", 46, col)
        c.text(x, 436, lab, "FM", 12, MUTED)
    c.save()


# ───────────────────────── 2 about chat ─────────────────────────
def card_about(D):
    FS, LH, PX, PY, MAXW = 19, 26, 20, 13, 620
    lay, y = [], 104
    for i, t in enumerate(ME["about"]):
        side = i % 2
        ls = wrap(t, "F500", FS, MAXW)
        w = max(tw(l, "F500", FS) for l in ls) + 2 * PX
        h = len(ls) * LH + 2 * PY - 4
        lay.append((side, ls, w, h, y, i))
        y += h + 16
    H = int(y + 20)
    c = Card("02-about", 1280, H, "About me, as a chat conversation")
    c.add(f'<clipPath id="mav"><circle cx="58" cy="44" r="24"/></clipPath>')
    c.add(f'<image href="data:image/jpeg;base64,{D["avatar_b64"]}" x="34" y="20" width="48" height="48" clip-path="url(#mav)"/>'
          f'<circle cx="58" cy="44" r="25" fill="none" stroke="{TANG}" stroke-width="2"/>'
          f'<circle cx="76" cy="62" r="7" fill="#62D26F" stroke="{BG}" stroke-width="3"/>')
    c.text(98, 42, ME["name"], "F700", 22)
    c.text(98, 64, "online · usually replies in a commit", "FM", 13, SAGE)
    c.add(f'<line x1="24" y1="86" x2="1256" y2="86" stroke="{BORDER}"/>')
    c.anim(".dt{animation:dt .9s ease-in-out infinite}@keyframes dt{0%,60%,100%{transform:translateY(0)}30%{transform:translateY(-6px)}}")
    for side, ls, w, h, y, i in lay:
        x = 40 if side == 0 else 1240 - w
        fill, tc = ("#25282D", TEXT) if side == 0 else (TANG, DARK)
        s0 = i * 11.2 + 1.0
        s1 = s0 + 4.0
        c.anim(f".b{i}{{transform-box:fill-box;transform-origin:{'left' if side == 0 else 'right'} bottom;animation:b{i} 22s linear infinite}}"
               f"@keyframes b{i}{{0%,{s1:.2f}%{{opacity:0;transform:scale(.85)}}{s1 + 1.4:.2f}%{{opacity:1;transform:scale(1)}}93%{{opacity:1}}97%,100%{{opacity:0}}}}"
               f".d{i}{{animation:d{i} 22s linear infinite}}@keyframes d{i}{{0%,{s0:.2f}%{{opacity:0}}{s0 + .2:.2f}%,{s1 - .2:.2f}%{{opacity:1}}{s1:.2f}%,100%{{opacity:0}}}}")
        g = f'<g class="b{i}"><rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="20" fill="{fill}"/>'
        c.chars.setdefault("F500", set()).update("".join(ls))
        for k, l in enumerate(ls):
            g += f'<text x="{x + PX:.1f}" y="{y + PY + 16 + k * LH:.1f}" font-family="F500,sans-serif" font-size="{FS}" fill="{tc}">{esc(l)}</text>'
        c.add(g + "</g>")
        if not STATIC:
            dx = x if side == 0 else 1240 - 74
            d = f'<g class="d{i}" opacity="0"><rect x="{dx}" y="{y}" width="74" height="40" rx="20" fill="{fill}"/>'
            for k in range(3):
                d += f'<circle class="dt" style="animation-delay:{k * .15}s" cx="{dx + 21 + k * 16}" cy="{y + 20}" r="4.5" fill="{tc}" opacity=".75"/>'
            c.add(d + "</g>")
    c.save()


# ───────────────────────── 3 tech stack ─────────────────────────
def card_tech(D):
    c = Card("03-tech", 1280, 600, "Tech stack on three rotating 3D rings")
    c.defs.append(BALL_DEFS)
    c.text(40, 52, "Tech Stack", "F800", 30)
    c.text(40, 78, "what I build with", "FM", 13, MUTED)
    rings = [("LANGUAGES & WEB", TANG, [("openjdk", "Java"), ("python", "Python"), ("c", "C"), ("javascript", "JavaScript"), ("html5", "HTML5"), ("css3", "CSS3")], 1, 30),
             ("FRAMEWORKS & DATA", SAGE, [("react", "React"), ("mysql", "MySQL"), ("pandas", "Pandas"), ("numpy", "NumPy"), ("scikitlearn", "Scikit-learn")], -1, 36),
             ("TOOLS & HARDWARE", BUTTER, [("git", "Git"), ("github", "GitHub"), ("visualstudiocode", "VS Code"), ("intellijidea", "IntelliJ IDEA"), ("espressif", "ESP32")], 1, 32)]
    CX, RX, RY, N = 830, 340, 48, 48
    for ri, (title, col, items, d, dur) in enumerate(rings):
        cy = 190 + ri * 150
        c.text(40, cy - 6, title, "FM", 14, col)
        for k, l in enumerate(wrap("  ·  ".join(n for _, n in items), "FM", 12, 330)):
            c.text(40, cy + 16 + k * 18, l, "FM", 12, MUTED)
        c.defs.append(f'<clipPath id="bk{ri}"><rect x="0" y="{cy - RY - 40}" width="1280" height="{RY + 40}"/></clipPath>'
                      f'<clipPath id="fr{ri}"><rect x="0" y="{cy}" width="1280" height="{RY + 40}"/></clipPath>')
        ell = f'<ellipse cx="{CX}" cy="{cy}" rx="{RX}" ry="{RY}" fill="none" stroke="#2c3036" stroke-width="1.5" stroke-dasharray="4 7"/>'
        n = len(items)

        def pos(k, t):
            th = 2 * math.pi * (k / n + d * t)
            return CX + RX * math.cos(th), cy + RY * math.sin(th), math.sin(th)

        def static_layer():
            order = sorted(range(n), key=lambda k: pos(k, .0)[2])
            g = ""
            for k in order:
                x, y, s = pos(k, 0)
                sc = .72 + .28 * (1 + s) / 2
                g += f'<g transform="translate({x:.1f},{y:.1f}) scale({sc:.3f})" opacity="{.6 + .4 * (1 + s) / 2:.2f}">{ball(items[k][0])}</g>'
            return g

        def moving(k):
            tv, sv, ov = [], [], []
            for s_ in range(N + 1):
                x, y, s = pos(k, s_ / N)
                tv.append(f"{x:.1f},{y:.1f}")
                sv.append(f"{.72 + .28 * (1 + s) / 2:.3f}")
                ov.append(f"{.6 + .4 * (1 + s) / 2:.2f}")
            return (f'<g><animateTransform attributeName="transform" type="translate" values="{";".join(tv)}" dur="{dur}s" repeatCount="indefinite"/>'
                    f'<g><animateTransform attributeName="transform" type="scale" values="{";".join(sv)}" dur="{dur}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="{";".join(ov)}" dur="{dur}s" repeatCount="indefinite"/>{ball(items[k][0])}</g></g>')
        if STATIC:
            c.add(ell + static_layer())
            continue
        mv = "".join(moving(k) for k in range(n))
        c.add(f'<g class="mo"><g clip-path="url(#bk{ri})">{mv}</g>{ell}<g clip-path="url(#fr{ri})">{mv}</g></g>')
        c.add(f'<g class="rm">{ell}{static_layer()}</g>')
    c.save()


# ───────────────────────── 4a stats + coin ─────────────────────────
def card_stats(D):
    c = Card("04a-stats", 630, 440, "GitHub stats as isometric 3D bars and a rank coin")
    c.defs.append(f'<radialGradient id="gold" cx=".35" cy=".3" r=".9"><stop offset="0" stop-color="#FFF1B8"/><stop offset=".5" stop-color="#F2B93B"/><stop offset="1" stop-color="#B9791B"/></radialGradient>')
    c.text(30, 50, "GitHub Stats", "F800", 28)
    c.text(30, 74, f"@{USER}  ·  log-scaled", "FM", 12, MUTED)
    sample_chip(c, 600, 28, "stats")
    vals = [("COMMITS", D["commits"], TANG), ("PRS", D["prs"], BUTTER), ("ISSUES", D["issues"], SAGE),
            ("STARS", D["stars"], BLUSH), ("FOLLOWERS", D["followers"], TANG), ("REPOS", D["repos"], BUTTER)]
    mx = max(v for _, v, _ in vals) or 1
    floor, BW, DX, DY, P = 350, 38, 14, 8, 58
    c.anim("@keyframes grow{0%{transform:scaleY(0)}22%,92%{transform:scaleY(1)}100%{transform:scaleY(0)}}"
           "@keyframes pop{0%,18%{opacity:0;transform:translateY(8px)}28%,92%{opacity:1;transform:translateY(0)}100%{opacity:0}}")
    c.add(f'<polygon points="22,{floor} 372,{floor} 392,{floor - 14} 42,{floor - 14}" fill="#15171A" stroke="{BORDER}"/>')
    for i, (lab, v, col) in enumerate(vals):
        x = 40 + i * P
        h = 24 + 190 * math.log1p(v) / math.log1p(mx)
        dl = i * .12
        g = (f'<polygon points="{x},{floor} {x + BW},{floor} {x + BW},{floor - h:.1f} {x},{floor - h:.1f}" fill="{col}"/>'
             f'<polygon points="{x + BW},{floor} {x + BW + DX},{floor - DY} {x + BW + DX},{floor - h - DY:.1f} {x + BW},{floor - h:.1f}" fill="{shade(col, .62)}"/>'
             f'<polygon points="{x},{floor - h:.1f} {x + DX},{floor - h - DY:.1f} {x + BW + DX},{floor - h - DY:.1f} {x + BW},{floor - h:.1f}" fill="{shade(col, 1.18)}"/>')
        st = f'transform-origin:0 {floor}px;animation:grow 8s cubic-bezier(.2,.8,.2,1) {dl}s infinite'
        c.add(f'<g style="{st}">{g}</g>' if not STATIC else f"<g>{g}</g>")
        pst = f'animation:pop 8s ease-out {dl}s infinite;transform-box:fill-box' if not STATIC else ""
        c.text(x + BW / 2 + DX / 2, floor - h - DY - 8, f"{v:,}", "F800", 17, TEXT, "middle", extra=f' style="{pst}"' if pst else "")
        c.text(x + BW / 2 + DX / 2, floor + 22, lab, "FM", 10, MUTED, "middle")
    # rank coin
    ccx, ccy = 505, 215
    c.anim("@keyframes flip{0%,40%{transform:scaleX(1)}50%{transform:scaleX(.03)}60%,100%{transform:scaleX(1)}}")
    coin = (f'<circle cx="{ccx}" cy="{ccy + 9}" r="58" fill="#8a5a14"/><circle cx="{ccx}" cy="{ccy}" r="58" fill="url(#gold)"/>'
            f'<circle cx="{ccx}" cy="{ccy}" r="49" fill="none" stroke="#B9791B" stroke-width="3"/>'
            f'<circle cx="{ccx}" cy="{ccy}" r="53.5" fill="none" stroke="#FFF1B8" stroke-width="1" opacity=".7"/>'
            f'<ellipse cx="{ccx - 20}" cy="{ccy - 30}" rx="22" ry="9" fill="#fff" opacity=".3" transform="rotate(-30 {ccx - 20} {ccy - 30})"/>')
    c.add(f'<g style="transform-box:fill-box;transform-origin:center;animation:flip 6s ease-in-out infinite">{coin}'
          if not STATIC else f"<g>{coin}")
    c.text(ccx, ccy + 20, D["rank"], "F800", 56 if len(D["rank"]) == 1 else 46, "#4A2E06", "middle")
    c.add("</g>")
    c.text(ccx, ccy + 98, "RANK", "FM", 12, MUTED, "middle")
    c.text(ccx, ccy + 118, f"top {max(D['rank_pct'], .1):.0f}%", "F700", 18, BUTTER, "middle")
    c.save()


# ───────────────────────── 4b languages donut ─────────────────────────
def card_langs(D):
    c = Card("04b-languages", 630, 440, "Most used languages as a tilted 3D donut")
    c.text(30, 50, "Most Used Languages", "F800", 28)
    c.text(30, 74, "by bytes across public repos", "FM", 12, MUTED)
    sample_chip(c, 600, 28, "stats")
    langs = D["langs"][:6]
    tot = sum(b for _, b, _ in langs) or 1
    pal = [TANG, BUTTER, SAGE, BLUSH, "#E8C8A0", "#9AA3AD"]
    CX, CY, RX, RY, IR, DEP = 175, 230, 130, 62, .52, 22
    P = lambda a, k=1, dy=0: (CX + RX * k * math.cos(a), CY + RY * k * math.sin(a) + dy)
    c.anim("@keyframes drop{0%{transform:translateY(-70px);opacity:0}14%,88%{transform:none;opacity:1}100%{transform:translateY(-70px);opacity:0}}"
           "@keyframes lift{0%,30%{transform:translateY(0)}42%,70%{transform:translateY(-12px)}82%,100%{transform:translateY(0)}}")
    a0 = -math.pi / 2
    for i, (name, b, col0) in enumerate(langs):
        col = pal[i]
        a1 = a0 + 2 * math.pi * b / tot
        if a1 - a0 > 2 * math.pi - .001:
            a1 = a0 + 2 * math.pi - .001
        big = 1 if a1 - a0 > math.pi else 0
        (x0, y0), (x1, y1), (u1, v1), (u0, v0) = P(a0), P(a1), P(a1, IR), P(a0, IR)
        top = (f'M{x0:.1f},{y0:.1f} A{RX},{RY} 0 {big} 1 {x1:.1f},{y1:.1f} L{u1:.1f},{v1:.1f} '
               f'A{RX * IR:.1f},{RY * IR:.1f} 0 {big} 0 {u0:.1f},{v0:.1f}Z')
        # front wall: only the part of the outer arc facing the viewer (angle 0..pi)
        s0, s1 = max(a0, 0), min(a1, math.pi)
        s0b, s1b = max(a0 + 2 * math.pi, 0), min(a1 + 2 * math.pi, math.pi)
        wall = ""
        for lo, hi in ((s0, s1), (s0b - 2 * math.pi, s1b - 2 * math.pi)):
            if hi > lo + .005:
                (p0x, p0y), (p1x, p1y) = P(lo), P(hi)
                wall += (f'<path d="M{p0x:.1f},{p0y:.1f} A{RX},{RY} 0 0 1 {p1x:.1f},{p1y:.1f} L{p1x:.1f},{p1y + DEP:.1f} '
                         f'A{RX},{RY} 0 0 0 {p0x:.1f},{p0y + DEP:.1f}Z" fill="{shade(col, .6)}"/>')
        g = f'{wall}<path d="{top}" fill="{col}" stroke="{BG}" stroke-width="1.5"/>'
        if i == 0 and not STATIC:
            g = f'<g style="animation:lift 8s ease-in-out infinite">{g}</g>'
        st = f' style="animation:drop 8s cubic-bezier(.2,.8,.2,1) {i * .18:.2f}s infinite"' if not STATIC else ""
        c.add(f"<g{st}>{g}</g>")
        # legend
        ly = 112 + i * 42 + 8
        c.add(f'<rect x="372" y="{ly - 14}" width="14" height="14" rx="4" fill="{col}"/>')
        c.text(398, ly - 1, name, "F700", 19)
        c.text(600, ly - 1, f"{100 * b / tot:.1f}%", "FM", 15, MUTED, "end")
        c.add(f'<rect x="398" y="{ly + 8}" width="202" height="4" rx="2" fill="#1C1E22"/><rect x="398" y="{ly + 8}" width="{202 * b / tot:.1f}" height="4" rx="2" fill="{col}"/>')
        a0 = a1
    c.save()


# ───────────────────────── 5 streak ─────────────────────────
def card_streak(D):
    c = Card("05-streak", 1280, 250, "Contribution streak")
    c.defs.append(f'<linearGradient id="fl" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{TANG}"/><stop offset="1" stop-color="{BUTTER}"/></linearGradient>')
    c.anim("@keyframes ring{from{stroke-dashoffset:var(--full)}}.rg{animation:ring 2s ease-out}"
           "@keyframes fk{0%,100%{transform:scale(1,1)}25%{transform:scale(.94,1.07)}60%{transform:scale(1.05,.95)}}"
           ".fk{transform-box:fill-box;transform-origin:50% 100%;animation:fk 1.3s ease-in-out infinite}")
    cols = [(213, "TOTAL CONTRIBUTIONS", f"{D['total']:,}", "last 12 months", BUTTER),
            (640, "CURRENT STREAK", f"{D['cur']}", fmt(D["cur_range"][0]) + " – " + fmt(D["cur_range"][1]) if D["cur_range"] else "no active streak", TANG),
            (1067, "LONGEST STREAK", f"{D['best']}", fmt(D["best_range"][0]) + " – " + fmt(D["best_range"][1]) if D["best_range"] else "—", SAGE)]
    for i, (x, lab, val, sub, col) in enumerate(cols):
        if i:
            c.add(f'<line x1="{x - 213}" y1="40" x2="{x - 213}" y2="210" stroke="{BORDER}"/>')
        if i == 1:
            R, full = 62, 2 * math.pi * 62
            frac = min(1, D["cur"] / max(D["best"], 1))
            c.add(f'<circle cx="{x}" cy="104" r="{R}" fill="none" stroke="#1C1E22" stroke-width="9"/>'
                  f'<circle class="rg" style="--full:{full:.1f}" cx="{x}" cy="104" r="{R}" fill="none" stroke="{TANG}" stroke-width="9" stroke-linecap="round" '
                  f'stroke-dasharray="{full:.1f}" stroke-dashoffset="{full * (1 - frac):.1f}" transform="rotate(-90 {x} 104)"/>')
            c.add(f'<g transform="translate({x - 16},{52}) scale(1.35)"><g class="fk"><path d="M12 2c1 3.5 4.5 5.5 4.5 10a4.5 4.5 0 0 1-9 0c0-2 1-3 1.8-4C9.6 9.5 11 8 11 6 11 4.5 11.5 3 12 2z" fill="url(#fl)"/>'
                  f'<path d="M12 21a2.6 2.6 0 0 1-2.6-2.6c0-1.6 1.4-2.2 2.6-4 1.2 1.8 2.6 2.4 2.6 4A2.6 2.6 0 0 1 12 21z" fill="{BUTTER}"/></g></g>')
            c.text(x, 130, val, "F800", 34, TEXT, "middle")
        else:
            c.text(x, 118, val, "F800", 64, col, "middle")
        c.text(x, 188, lab, "FM", 14, col, "middle")
        c.text(x, 212, sub, "F500", 15, MUTED, "middle")
    sample_chip(c, 1256, 14, "stats")
    c.save()


# ───────────────────────── 6 contribution tetris ─────────────────────────
def card_tetris(D):
    days = D["days"][-371:]
    w0 = days[0][0] - dt.timedelta(days=(days[0][0].weekday() + 1) % 7)
    cells = [((d - w0).days // 7, (d.weekday() + 1) % 7, d, n) for d, n in days]
    ncol = max(k[0] for k in cells) + 1
    X0, Y0, P, S = 80, 178, 21, 18
    c = Card("06-tetris", 1280, 392, "Contribution Tetris: the year of contributions as falling blocks")
    mx = max(n for *_, n in cells) or 1
    peak = max(cells, key=lambda k: k[3])
    c.text(40, 52, "Contribution Tetris", "F800", 28)
    c.text(1240, 50, f"{D['total']:,} contributions in the last year", "FM", 14, MUTED, "end")
    sample_chip(c, 1240, 62, "stats")
    shapes = "".join(f'<rect x="{X0 + col * P}" y="{Y0 + row * P}" width="{S}" height="{S}" rx="4"/>' for col, row, *_ in cells)
    c.defs += [f'<g id="gs">{shapes}</g>', '<mask id="gm"><use href="#gs" fill="#fff"/></mask>',
               '<linearGradient id="sw2" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>']
    # keyframes per column
    step = 54 / ncol
    for k in range(ncol):
        p = 2 + k * step
        c.anim(f".c{k}{{transform-box:fill-box;transform-origin:center;animation:c{k} 16s linear infinite}}"
               f"@keyframes c{k}{{0%,{p:.2f}%{{opacity:0;transform:translateY(-110px)}}{p + 3:.2f}%{{opacity:1;transform:translateY(0)}}"
               f"{p + 4.5:.2f}%{{transform:translateY(-6px)}}{p + 6:.2f}%,78%{{opacity:1;transform:translateY(0) scale(1)}}"
               f"83%{{opacity:1;transform:scale(1.35)}}87%,100%{{opacity:0;transform:scale(0)}}}}")
    # labels
    last = -9
    for col, row, d, n in cells:
        if d.day <= 7 and row == 0 or (col == 0 and row == 0):
            pass
    seen = None
    for col in range(ncol):
        d0 = next(k[2] for k in cells if k[0] == col)
        if d0.month != seen and col - last >= 3 and not (col == 0 and (w0 + dt.timedelta(days=0)).day > 24):
            c.text(X0 + col * P, Y0 - 14, f"{d0:%b}", "FM", 11, MUTED)
            last = col
        seen = d0.month
    for r, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        c.text(X0 - 10, Y0 + r * P + 13, lab, "FM", 11, MUTED, "end")
    for col, row, d, n in cells:
        c.add(f'<rect class="c{col}" x="{X0 + col * P}" y="{Y0 + row * P}" width="{S}" height="{S}" rx="4" fill="{HEAT[heat_level(n, mx)]}"/>')
    # sweep through squares
    if not STATIC:
        c.anim("@keyframes swp{0%,60%{transform:translateX(0)}78%,100%{transform:translateX(1340px)}}.swp{animation:swp 16s linear infinite}")
        c.add(f'<g mask="url(#gm)"><rect class="swp" x="{X0 - 170}" y="{Y0}" width="170" height="{7 * P}" fill="url(#sw2)"/></g>')
    # today pulse
    tc, tr, td, _ = cells[-1]
    c.anim("@keyframes pu{0%,100%{opacity:1}50%{opacity:.25}}.pu{animation:pu 1.6s ease-in-out infinite}")
    c.add(f'<rect class="pu" x="{X0 + tc * P - 2}" y="{Y0 + tr * P - 2}" width="{S + 4}" height="{S + 4}" rx="6" fill="none" stroke="{BUTTER}" stroke-width="2"/>')
    # tooltip on busiest day
    tt = f"{short(peak[2])} · {peak[3]} contributions"
    tw_ = tw(tt, "FM", 12) + 20
    tx = min(max(X0 + peak[0] * P + S / 2 - tw_ / 2, 30), 1250 - tw_)
    ty = Y0 + peak[1] * P - 40 if peak[1] > 1 else Y0 + peak[1] * P + 30
    c.anim("@keyframes tp{0%,58%{opacity:0;transform:translateY(6px)}64%,80%{opacity:1;transform:none}86%,100%{opacity:0}}.tp{animation:tp 16s linear infinite}")
    c.add(f'<g class="tp"><rect x="{tx:.1f}" y="{ty}" width="{tw_:.1f}" height="26" rx="8" fill="#F3EEE6"/>'
          f'<path d="M{X0 + peak[0] * P + S / 2 - 5:.1f},{ty + 26} h10 l-5 6z" fill="#F3EEE6"/></g>')
    c.text(tx + tw_ / 2, ty + 17.5, tt, "FM", 12, DARK, "middle", cls="tp")
    # crane
    rail = 92
    c.add(f'<rect x="{X0 - 14}" y="{rail - 3}" width="{ncol * P + 24}" height="6" rx="3" fill="#3A3E45"/>'
          f'<rect x="{X0 - 18}" y="{rail - 12}" width="8" height="24" rx="2" fill="#4A4F57"/><rect x="{X0 + ncol * P + 6}" y="{rail - 12}" width="8" height="24" rx="2" fill="#4A4F57"/>')
    cx0 = X0 + S / 2 if not STATIC else X0 + ncol * P / 2
    crane = (f'<g class="mo"><g class="tro" transform="translate({cx0:.1f},0)"><g>' if not STATIC else f'<g transform="translate({cx0:.1f},0)"><g>')
    crane = (f'<g transform="translate({cx0:.1f},0)">' if STATIC else "") + \
        f'<rect x="-17" y="{rail - 9}" width="34" height="16" rx="4" fill="{BUTTER}"/><circle cx="-9" cy="{rail + 9}" r="4" fill="#3A3E45"/><circle cx="9" cy="{rail + 9}" r="4" fill="#3A3E45"/>' \
        f'<line x1="0" y1="{rail + 7}" x2="0" y2="{rail + 28}" stroke="#8A8F98" stroke-width="2.5"/>' \
        f'<path d="M-11,{rail + 28} h22 l-3,8 h-16z" fill="#4A4F57"/><path d="M-9,{rail + 36} v6 M9,{rail + 36} v6" stroke="#8A8F98" stroke-width="3" stroke-linecap="round"/>' \
        f'<rect x="-8" y="{rail + 36}" width="16" height="16" rx="3" fill="{TANG}"/>' + ("</g>" if STATIC else "")
    if STATIC:
        c.add(crane)
    else:
        c.anim(f"@keyframes tro{{0%,2%{{transform:translateX(0)}}56%{{transform:translateX({(ncol - 1) * P}px)}}66%,100%{{transform:translateX(0)}}}}.tro{{animation:tro 16s linear infinite}}")
        c.add(f'<g class="mo"><g transform="translate({cx0:.1f},0)"><g class="tro">{crane}</g></g></g>')
    # legend
    ly = Y0 + 7 * P + 24
    lx = X0 + ncol * P - 6 * 18 - 74
    c.text(lx - 8, ly + 11, "Less", "FM", 11, MUTED, "end")
    for i, h in enumerate(HEAT):
        c.add(f'<rect x="{lx + i * 18}" y="{ly}" width="14" height="14" rx="3" fill="{h}"/>')
    c.text(lx + 6 * 18 + 4, ly + 11, "More", "FM", 11, MUTED)
    c.save()


# ───────────────────────── 7 activity ribbon ─────────────────────────
def card_activity(D):
    days = D["days"][-60:]
    vals = [n for _, n in days]
    mx = max(vals) or 1
    c = Card("07-activity", 1280, 440, "Contribution activity for the last 60 days as a 3D ribbon")
    c.text(40, 52, "Contribution Activity", "F800", 28)
    c.text(40, 78, "last 60 days", "FM", 13, MUTED)
    sample_chip(c, 1240, 30, "stats")
    f, X0, PX, DX, DY, HM = 360, 90, 17, 18, -10, 200
    T = [(X0 + i * PX, f - (14 + (HM - 14) * v / mx if v else 6)) for i, v in enumerate(vals)]
    c.defs.append(f'<linearGradient id="fr" gradientUnits="userSpaceOnUse" x1="0" y1="{f - HM}" x2="0" y2="{f}"><stop offset="0" stop-color="{TANG}"/><stop offset="1" stop-color="#2A2218"/></linearGradient>')
    for j in range(5):
        c.add(f'<line x1="{X0 + DX * j / 4:.1f}" y1="{f + DY * j / 4:.1f}" x2="{T[-1][0] + DX * j / 4:.1f}" y2="{f + DY * j / 4:.1f}" stroke="{BORDER}"/>')
    for i in range(0, 60, 5):
        c.add(f'<line x1="{T[i][0]}" y1="{f}" x2="{T[i][0] + DX}" y2="{f + DY}" stroke="{BORDER}"/>')
    roof = ""
    for i in range(59):
        (xa, ya), (xb, yb) = T[i], T[i + 1]
        col = mix(BUTTER, TANG, (vals[i] + vals[i + 1]) / 2 / mx)
        roof += f'<polygon points="{xa},{ya} {xb},{yb} {xb + DX},{yb + DY} {xa + DX},{ya + DY}" fill="{col}" stroke="{shade(col, .8)}" stroke-width=".5"/>'
    front = "M" + f"{T[0][0]},{f} " + " ".join(f"L{x},{y}" for x, y in T) + f" L{T[-1][0]},{f}Z"
    cap = f'<polygon points="{T[-1][0]},{T[-1][1]} {T[-1][0] + DX},{T[-1][1] + DY} {T[-1][0] + DX},{f + DY} {T[-1][0]},{f}" fill="#7a3f12"/>'
    g = f'{roof}{cap}<path d="{front}" fill="url(#fr)"/>'
    c.anim(f"@keyframes rise{{0%{{transform:scaleY(0)}}30%,92%{{transform:scaleY(1)}}100%{{transform:scaleY(0)}}}}.rise{{transform-origin:0 {f}px;animation:rise 8s cubic-bezier(.2,.8,.2,1) infinite}}")
    c.add(f'<g class="rise">{g}</g>' if not STATIC else f"<g>{g}</g>")
    pk = vals.index(mx)
    px_, py_ = T[pk]
    tag = f"Peak · {mx} on {short(days[pk][0])}"
    tgw = tw(tag, "FM", 13) + 22
    tgx = min(max(px_ - tgw / 2, 30), 1250 - tgw)
    c.anim("@keyframes tg{0%,32%{opacity:0;transform:translateY(8px)}40%,90%{opacity:1;transform:none}100%{opacity:0}}.tg{animation:tg 8s linear infinite}")
    c.add(f'<g class="tg"><rect x="{tgx:.1f}" y="{py_ - 52:.1f}" width="{tgw:.1f}" height="28" rx="9" fill="{BUTTER}"/><path d="M{px_ - 5:.1f},{py_ - 24:.1f} h10 l-5 7z" fill="{BUTTER}"/></g>')
    c.text(tgx + tgw / 2, py_ - 33, tag, "FM", 13, DARK, "middle", cls="tg")
    if not STATIC:
        path = "M" + " L".join(f"{x + DX / 2:.1f},{y + DY / 2:.1f}" for x, y in T)
        c.add(f'<g class="mo"><circle r="6" fill="#fff" stroke="{TANG}" stroke-width="3"><animateMotion dur="8s" repeatCount="indefinite" path="{path}" keyTimes="0;1" calcMode="linear"/>'
              f'<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;.3;.34;.95;1" dur="8s" repeatCount="indefinite"/></circle></g>')
    for i in (0, 30, 59):
        c.text(T[i][0] + (0 if i < 59 else DX), f + 28, short(days[i][0]), "FM", 12, MUTED, "start" if i == 0 else "middle" if i == 30 else "end")
    c.save()


# ───────────────────────── 8 trophies ─────────────────────────
def card_trophies(D):
    c = Card("08-trophies", 1280, 520, "Trophy cabinet with auto-ranked 3D trophies")
    c.text(40, 52, "Trophy Cabinet", "F800", 28)
    c.text(40, 78, "gold, silver or bronze, ranked by thresholds", "FM", 13, MUTED)
    sample_chip(c, 1240, 30, "stats")
    metrics = [("Commits", D["commits"], (100, 500, 1000)), ("Stars", D["stars"], (5, 25, 100)), ("Pull Requests", D["prs"], (5, 20, 50)),
               ("Repositories", D["repos"], (5, 15, 30)), ("Followers", D["followers"], (5, 25, 100)), ("Issues", D["issues"], (5, 20, 50)),
               ("Years on GitHub", D["years"], (1, 3, 5))]
    tiers = {"gold": ("#FFF3B0", "#E8A92A", "#9A6410"), "silver": ("#FFFFFF", "#B9BFC7", "#6B717A"), "bronze": ("#F6C9A0", "#C9803F", "#7A4318")}
    for nm, (l, m, d) in tiers.items():
        for kind, anim in (("A", True), ("S", False)):
            stops = f'<stop offset="0" stop-color="{d}"/><stop offset=".3" stop-color="{l}"/><stop offset=".55" stop-color="{m}"/><stop offset="1" stop-color="{d}"/>'
            if anim:
                c.defs.append(f'<linearGradient id="{nm}A" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="70" y2="0" spreadMethod="repeat">{stops}'
                              f'<animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="70 0" dur="4s" repeatCount="indefinite"/></linearGradient>')
            else:
                c.defs.append(f'<linearGradient id="{nm}S" gradientUnits="userSpaceOnUse" x1="-35" y1="0" x2="35" y2="0">{stops}</linearGradient>')
    c.defs.append('<linearGradient id="ped" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2F3338"/><stop offset="1" stop-color="#181A1D"/></linearGradient>'
                  '<linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFF3D6" stop-opacity=".22"/><stop offset="1" stop-color="#FFF3D6" stop-opacity="0"/></linearGradient>')
    c.anim("@keyframes fl{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}.fl{animation:fl 4s ease-in-out infinite}")

    def trophy(tier, letter, mode):
        g = f"url(#{tier}{mode})"
        return (f'<path d="M-34,-120 H34 C34,-82 18,-66 0,-66 C-18,-66 -34,-82 -34,-120Z" fill="{g}"/>'
                f'<path d="M-34,-112 C-60,-112 -60,-82 -30,-80 M34,-112 C60,-112 60,-82 30,-80" fill="none" stroke="{g}" stroke-width="6" stroke-linecap="round"/>'
                f'<rect x="-6" y="-67" width="12" height="24" fill="{g}"/><path d="M-24,-44 H24 L28,-30 H-28Z" fill="{g}"/><rect x="-32" y="-31" width="64" height="11" rx="3" fill="{g}"/>'
                f'<ellipse cx="-17" cy="-98" rx="5" ry="17" fill="#fff" opacity=".35"/>')
    for i, (nm, v, (b, s, gd)) in enumerate(metrics):
        x = 125 + i * 172
        tier = "gold" if v >= gd else "silver" if v >= s else "bronze"
        nxt = None if v >= gd else (s if v >= b and v < s else gd if v >= s else b)
        frac = 1 if nxt is None else min(1, v / nxt)
        letter = {"gold": "G", "silver": "S", "bronze": "B"}[tier]
        c.add(f'<polygon points="{x - 10},96 {x + 10},96 {x + 62},318 {x - 62},318" fill="url(#beam)"/>')
        c.add(f'<g transform="translate({x},330)"><polygon points="-55,0 55,0 70,-12 -40,-12" fill="#3A3F45"/><polygon points="55,0 70,-12 70,56 55,68" fill="#1B1D20"/>'
              f'<rect x="-55" y="0" width="110" height="68" fill="url(#ped)"/><rect x="-55" y="0" width="110" height="2" fill="#4A4F57"/></g>')
        c.add(f'<ellipse cx="{x + 7}" cy="322" rx="34" ry="7" fill="#000" opacity=".5"/>')
        c.chars.setdefault("F800", set()).update(letter)
        eng = f'<text x="0" y="-92" font-family="F800,sans-serif" font-size="24" fill="#000" opacity=".4" text-anchor="middle">{letter}</text>'
        if STATIC:
            c.add(f'<g transform="translate({x + 7},344)">{trophy(tier, letter, "S")}{eng}</g>')
        else:
            c.add(f'<g class="mo" transform="translate({x + 7},344)"><g class="fl" style="animation-delay:{i * .3}s">{trophy(tier, letter, "A")}{eng}</g></g>'
                  f'<g class="rm" transform="translate({x + 7},344)">{trophy(tier, letter, "S")}{eng}</g>')
        c.text(x, 432, nm, "F700", 18, TEXT, "middle")
        vs = f"{v:.1f}" if nm.startswith("Years") else f"{int(v):,}"
        c.text(x, 456, (f"{vs} / {nxt:g}" if nxt else f"{vs}  ·  max") + f"  ·  {tier.upper()}", "FM", 11, MUTED, "middle")
        col = {"gold": BUTTER, "silver": "#C9CED6", "bronze": TANG}[tier]
        c.add(f'<rect x="{x - 60}" y="472" width="120" height="6" rx="3" fill="#1C1E22"/><rect x="{x - 60}" y="472" width="{120 * frac:.1f}" height="6" rx="3" fill="{col}"/>')
    c.save()


# ───────────────────────── 9 achievements ─────────────────────────
GLYPH = {"star": "M12 2l2.9 6.3 6.9.8-5.1 4.7 1.4 6.8L12 17.3 5.9 20.6l1.4-6.8L2.2 9.1l6.9-.8z",
         "bolt": "M13 2 4 14h6l-1 8 9-12h-6z",
         "shark": "M2 19c5 0 9-3 10-11 3 4 8 4 10 7-4 0-7 2-8 6-3-3-7-2-12-2z",
         "ring": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 4.5a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9z",
         "pair": "M8 5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zm9 1a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM2 20c0-4 3-6 6-6s6 2 6 6zm13 0c0-2 .8-3.8 2.2-4.8 3 0 5.3 1.8 5.3 4.8z",
         "bang": "M10 2h4l-1 12h-2zM12 17.5a2.2 2.2 0 1 1 0 4.4 2.2 2.2 0 0 1 0-4.4z"}
GMAP = {"Pull Shark": "shark", "Quickdraw": "bolt", "Starstruck": "star", "Galaxy Brain": "ring", "Pair Extraordinaire": "pair", "YOLO": "bang"}


def card_ach(D):
    items = D["ach"][:6]
    c = Card("09-achievements", 1280, 330, "GitHub achievements")
    c.text(40, 52, "GitHub Achievements", "F800", 28)
    c.text(40, 78, "earned badges and tiers", "FM", 13, MUTED)
    sample_chip(c, 1240, 30, "achievements")
    cols = [TANG, BUTTER, SAGE, BLUSH, TANG, BUTTER]
    c.anim("@keyframes sp{0%{transform:rotate(-200deg) scale(0);opacity:0}9%{transform:rotate(0) scale(1);opacity:1}60%{transform:scaleX(1)}66%{transform:scaleX(.04)}72%,92%{transform:scaleX(1);opacity:1}100%{transform:scaleX(1);opacity:0}}"
           ".sp{transform-box:fill-box;transform-origin:center;animation:sp 10s ease-out infinite backwards}")
    gap = 1280 / (len(items) + 0)
    for i, (name, tier) in enumerate(items):
        x, y, col = gap * (i + .5), 178, cols[i]
        hexp = lambda r: " ".join(f"{x + r * math.cos(math.pi / 6 + k * math.pi / 3):.1f},{y + r * math.sin(math.pi / 6 + k * math.pi / 3):.1f}" for k in range(6))
        g = (f'<polygon points="{hexp(62)}" fill="{col}"/><polygon points="{hexp(52)}" fill="{shade(col, .55)}"/><polygon points="{hexp(52)}" fill="none" stroke="{shade(col, 1.15)}" stroke-width="2"/>'
             f'<path transform="translate({x - 26:.1f},{y - 26:.1f}) scale(2.17)" d="{GLYPH[GMAP.get(name, "star")]}" fill="{shade(col, 1.25)}"/>')
        if tier > 1:
            g += f'<circle cx="{x + 46:.1f}" cy="{y - 46:.1f}" r="17" fill="{DARK}" stroke="{col}" stroke-width="2.5"/>'
            c.chars.setdefault("FM", set()).update(f"x{tier}")
            g += f'<text x="{x + 46:.1f}" y="{y - 41:.1f}" font-family="FM,monospace" font-size="13" fill="{col}" text-anchor="middle">x{tier}</text>'
        c.add(f'<g class="sp" style="animation-delay:{i * .25}s">{g}</g>' if not STATIC else f"<g>{g}</g>")
        c.text(x, y + 100, name, "F700", 17, TEXT, "middle")
    c.save()


# ───────────────────────── 10 leetcode ─────────────────────────
def card_leetcode(D):
    lc = ME["leetcode"]
    c = Card("10-leetcode", 1280, 230, "LeetCode progress", bg=TANG, stroke=TANG)
    c.defs.append('<clipPath id="lcc"><rect width="1280" height="230" rx="18"/></clipPath>'
                  '<linearGradient id="shn" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".4"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.anim("@keyframes shn{0%,55%{transform:translateX(-300px) skewX(-20deg)}100%{transform:translateX(1500px) skewX(-20deg)}}.shn{animation:shn 6s ease-in-out infinite}"
           "@keyframes flt{0%,100%{transform:translateY(0)}50%{transform:translateY(-5px)}}.flt{animation:flt 5s ease-in-out infinite}"
           "@keyframes bar{from{transform:scaleX(0)}}.bar{transform-box:fill-box;transform-origin:left;animation:bar 1.6s cubic-bezier(.2,.8,.2,1)}")
    c.add(logo("leetcode", 1010, -14, 250, "#1A1208").replace('fill="#1A1208"', 'fill="#1A1208" opacity=".13"'))
    frac = lc["solved"] / lc["target"]
    g = ""
    c.add('<g class="flt">')
    c.text(48, 70, "LeetCode", "F800", 40, DARK)
    c.text(48, 98, f"@{lc['user']}  ·  Competitive Programming", "FM", 14, DARK, extra=' opacity=".75"')
    c.text(48, 178, str(lc["solved"]), "F800", 74, DARK)
    c.text(48 + tw(str(lc["solved"]), "F800", 74) + 14, 178, "problems solved", "F700", 22, DARK)
    c.text(48 + tw(str(lc["solved"]), "F800", 74) + 14, 154, "still in progress", "FM", 14, DARK, extra=' opacity=".75"')
    c.add(f'<rect x="560" y="150" width="400" height="14" rx="7" fill="{DARK}" opacity=".18"/>'
          f'<rect class="bar" x="560" y="150" width="{400 * frac:.1f}" height="14" rx="7" fill="{DARK}"/>')
    c.text(560, 186, f"{lc['solved']} / {lc['target']}  ·  {frac * 100:.0f}% of the target", "FM", 14, DARK)
    c.add("</g>")
    if not STATIC:
        c.add('<g clip-path="url(#lcc)"><rect class="shn" x="0" y="-20" width="180" height="270" fill="url(#shn)"/></g>')
    c.save()


# ───────────────────────── 11 projects ─────────────────────────
def card_project(i, D):
    name, col, pill, desc, chips = ME["projects"][i]
    c = Card(f"11-project-{i + 1}", 630, 214, f"Project: {name}", bg=col, stroke=col)
    c.anim("@keyframes flt{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}.flt{animation:flt 5s ease-in-out infinite}"
           "@keyframes shn{0%,60%{transform:translateX(-200px) skewX(-20deg)}100%{transform:translateX(800px) skewX(-20deg)}}.shn{animation:shn 7s ease-in-out infinite}")
    c.defs.append('<clipPath id="pc"><rect width="630" height="214" rx="18"/></clipPath><linearGradient id="shn" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".4"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.add('<g class="flt">')
    # repo-style icon + name
    c.add(f'<path transform="translate(28,30) scale(1.1)" d="M2 2.5A2.5 2.5 0 0 1 4.5 0h8.8v13H3.5a1.5 1.5 0 0 0 0 3h9.8v1.5H4.5A3.5 3.5 0 0 1 1 14V2.5z" fill="{DARK}" opacity=".85"/>')
    size = fit(name, "F800", 25, 440)
    c.text(56, 49, name, "F800", size, DARK)
    c.add(f'<rect x="{630 - 28 - 66}" y="28" width="66" height="26" rx="13" fill="none" stroke="{DARK}" stroke-width="1.6" opacity=".8"/>')
    c.text(630 - 28 - 33, 46, "Public", "FM", 12, DARK, "middle")
    lines = wrap(desc, "F500", 16, 574)
    if len(lines) > 2:
        l2 = lines[1]
        while tw(l2 + "…", "F500", 16) > 574:
            l2 = l2[:-1]
        lines = [lines[0], l2.rstrip() + "…"]
    for k, l in enumerate(lines):
        c.text(28, 88 + k * 24, l, "F500", 16, DARK)
    y, x = 150, 28
    pw = tw(pill, "FM", 12) + 24
    c.add(f'<rect x="{x}" y="{y}" width="{pw:.1f}" height="30" rx="15" fill="{DARK}"/>')
    c.text(x + pw / 2, y + 19.5, pill, "FM", 12, col, "middle")
    x += pw + 10
    for kind, label in chips:
        iw = 22 if kind != "t" else 0
        w = tw(label, "FM", 12) + 24 + iw
        c.add(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="30" rx="15" fill="{DARK}" opacity=".13"/>')
        if kind != "t":
            c.add(logo(kind, x + 12, y + 8, 14, DARK))
        c.text(x + 12 + iw, y + 19.5, label, "FM", 12, DARK)
        x += w + 8
    if x > 610:
        print(f"  ! project {i + 1} chip row overflows ({x:.0f}px)")
    c.add("</g>")
    if not STATIC:
        c.add('<g clip-path="url(#pc)"><rect class="shn" x="0" y="-10" width="120" height="240" fill="url(#shn)"/></g>')
    c.save()


# ───────────────────────── 12 buttons + footer ─────────────────────────
def card_button(key, label, k):
    c = Card(f"12-btn-{label.lower()}", 300, 68, f"{label} link")
    c.defs.append(f'<linearGradient id="ul" x1="0" x2="1"><stop offset="0" stop-color="{TANG}"/><stop offset="1" stop-color="{BUTTER}"/></linearGradient>'
                  '<filter id="gl" x="-20%" y="-300%" width="140%" height="700%"><feGaussianBlur stdDeviation="4"/></filter>')
    c.anim("@keyframes gl{0%,100%{opacity:.35}50%{opacity:.9}}.gl{animation:gl 2.6s ease-in-out infinite}")
    w = 30 + 14 + tw(label, "F700", 21)
    x = (300 - w) / 2
    c.add(f'<path transform="translate({x:.1f},{34 - 15}) scale(1.25)" d="{ICONS[key]["path"]}" fill="{TEXT}"/>')
    c.text(x + 44, 41, label, "F700", 21, TEXT)
    c.add(f'<rect class="gl" x="40" y="58" width="220" height="3" rx="1.5" fill="url(#ul)" filter="url(#gl)"/><rect x="40" y="58" width="220" height="3" rx="1.5" fill="url(#ul)"/>')
    c.save()


def card_footer(D):
    c = Card("13-footer", 1280, 96, "Footer message")
    size = 22
    W = tw(FOOTER, "FM", size)
    x0 = (1280 - W) / 2
    n = len(FOOTER)
    c.chars.setdefault("FM", set()).update(FOOTER)
    t = f'<text x="{x0:.1f}" y="58" font-family="FM,monospace" font-size="{size}" fill="{TEXT}" xml:space="preserve">{esc(FOOTER)}</text>'
    if STATIC:
        c.add(t + f'<rect x="{x0 + W + 4:.1f}" y="36" width="13" height="26" fill="{TANG}"/>')
    else:
        c.anim(f"@keyframes ft{{0%{{transform:translateX(0);animation-timing-function:steps({n},end)}}50%,92%{{transform:translateX({W:.1f}px)}}100%{{transform:translateX(0)}}}}.ft{{animation:ft 9s infinite}}"
               "@keyframes bl{50%{opacity:0}}.bl{animation:bl 1s steps(1) infinite}")
        c.add(f'{t}<g class="ft"><rect x="{x0 + 14:.1f}" y="30" width="{W + 40:.1f}" height="40" fill="{BG}"/><rect class="bl" x="{x0:.1f}" y="36" width="13" height="26" fill="{TANG}"/></g>')
    c.save()


def main():
    print(f"render: user={USER} static={STATIC} token={'yes' if TOKEN else 'no'}")
    FONTS.update(load_fonts())
    D = load_data()
    for fn in (card_header, card_about, card_tech, card_stats, card_langs, card_streak, card_tetris, card_activity,
               card_trophies, card_ach, card_leetcode, card_footer):
        fn(D)
    for i in range(4):
        card_project(i, D)
    for i, (k, l, _) in enumerate(LINKS):
        card_button(k, l, i)
    if FALLBACKS:
        print("NOTE: sample data used for:", ", ".join(sorted(set(FALLBACKS))))


if __name__ == "__main__":
    main()
