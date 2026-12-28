"""Shape recognition for strokes drawn and held, ported from ProCraft's engine.

The rules are plain maths: a stroke is checked for a straight line; an open
stroke for a polyline, an arc or an ellipse; a closed stroke for an ellipse,
a triangle, a quadrilateral, a rectangle or a square. The returned Shape has
the outline the brush redraws along and the nodes that define it.
"""

import math

STRAIGHT = 0.06
CLOSED = 0.18
ROUND_COVERS = 0.5
CORNER_TOLERANCE = 0.08
OUTLINE_STEPS = 128
ROUND_ENOUGH = 0.5
SQUARE_ENOUGH = 0.25
TURN_STEP = math.pi / 12.0

LINE = "line"
POLYLINE = "polyline"
ARC = "arc"
ELLIPSE = "ellipse"
CIRCLE = "circle"
TRIANGLE = "triangle"
EQUILATERAL = "equilateral"
QUADRILATERAL = "quadrilateral"
RECTANGLE = "rectangle"
SQUARE = "square"


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def mul(a, k):
    return (a[0] * k, a[1] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def length(a):
    return math.hypot(a[0], a[1])


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def norm(a):
    n = length(a)
    return (a[0] / n, a[1] / n) if n > 1e-6 else (0.0, 0.0)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def finite(p):
    return math.isfinite(p[0]) and math.isfinite(p[1])


class Shape:
    def __init__(self, kind, nodes):
        self.kind = kind
        self.nodes = [tuple(p) for p in nodes]

    def __repr__(self):
        return "Shape(%s, %d nodes)" % (self.kind, len(self.nodes))

    def outline(self):
        if self.kind in (LINE, POLYLINE):
            return list(self.nodes)
        if self.kind == ARC:
            return arc_points(self.nodes)
        if self.kind in (ELLIPSE, CIRCLE):
            return ellipse_points(self.nodes)
        pts = list(self.nodes)
        if pts:
            pts.append(pts[0])
        return pts

    def ellipse_frame(self):
        get = lambda i: self.nodes[i] if i < len(self.nodes) else (0.0, 0.0)
        c = get(0)
        return (c, sub(get(1), c), sub(get(2), c))

    def pivot(self):
        if self.kind in (LINE, POLYLINE, ARC):
            return self.nodes[0] if self.nodes else (0.0, 0.0)
        if self.kind in (ELLIPSE, CIRCLE):
            return self.ellipse_frame()[0]
        return centroid(self.nodes)

    def moved_with(self, pivot, frm, to):
        f = sub(frm, pivot)
        t = sub(to, pivot)
        len2 = dot(f, f)
        if not finite(t) or len2 < 1.0:
            return Shape(self.kind, self.nodes)
        re = dot(t, f) / len2
        im = cross(f, t) / len2
        nodes = []
        for p in self.nodes:
            d = sub(p, pivot)
            nodes.append((pivot[0] + d[0] * re - d[1] * im,
                          pivot[1] + d[0] * im + d[1] * re))
        return Shape(self.kind, nodes)

    def as_kind(self, kind, stroke):
        if kind == self.kind:
            return self
        if kind == CIRCLE:
            rnd = self if self.kind == ELLIPSE else fit_round(stroke)
            c, a, b = rnd.ellipse_frame()
            r = (length(a) + length(b)) * 0.5
            u = norm(a) if length(a) > 1e-6 else (1.0, 0.0)
            v = norm(b) if length(b) > 1e-6 else (0.0, 1.0)
            return axes_shape(CIRCLE, c, mul(u, r), mul(v, r))
        if kind == ELLIPSE:
            return fit_round(stroke)
        if kind in (SQUARE, RECTANGLE):
            rect = fit_rect(stroke)
            return squared(rect) if kind == SQUARE else rect
        if kind == QUADRILATERAL:
            return polygon(stroke, 4) or fit_rect(stroke)
        if kind == TRIANGLE:
            return polygon(stroke, 3) or self
        if kind == EQUILATERAL:
            return equilateral(polygon(stroke, 3) or self)
        if kind == LINE:
            return line_of(stroke)
        if kind == ARC:
            arc = fit_arc(stroke)
            return arc if arc is not None else self
        if kind == POLYLINE:
            return Shape(POLYLINE, simplify(stroke, CORNER_TOLERANCE * size(stroke)))
        return self


def centroid(pts):
    if not pts:
        return (0.0, 0.0)
    sx = sum(p[0] for p in pts)
    sy = sum(p[1] for p in pts)
    return (sx / len(pts), sy / len(pts))


def bounds(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return ((min(xs), min(ys)), (max(xs), max(ys)))


def size(pts):
    lo, hi = bounds(pts)
    return max(1.0, dist(hi, lo))


def distance_to_segment(p, a, b):
    ab = sub(b, a)
    len2 = dot(ab, ab)
    if len2 <= 1e-9:
        return dist(p, a)
    t = max(0.0, min(1.0, dot(sub(p, a), ab) / len2))
    return dist(p, add(a, mul(ab, t)))


def path_length(pts):
    return sum(dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def line_of(pts):
    if not pts:
        return Shape(LINE, [(0.0, 0.0), (0.0, 0.0)])
    return Shape(LINE, [pts[0], pts[-1]])


def simplify(pts, tolerance):
    out = []

    def keep(part):
        if not part:
            return
        a, b = part[0], part[-1]
        far_i, far_d = 0, 0.0
        for i, p in enumerate(part):
            d = distance_to_segment(p, a, b)
            if d > far_d:
                far_i, far_d = i, d
        if far_d > tolerance and 0 < far_i < len(part) - 1:
            keep(part[:far_i + 1])
            if out:
                out.pop()
            keep(part[far_i:])
        else:
            out.append(a)
            out.append(b)

    keep(pts)
    result = []
    for p in out:
        if not result or result[-1] != p:
            result.append(p)
    return result


def closed_corners(pts):
    if not pts:
        return []
    tolerance = CORNER_TOLERANCE * size(pts)
    start = pts[0]
    far_i, far_d = 0, 0.0
    for i, p in enumerate(pts):
        d = dist(p, start)
        if d > far_d:
            far_i, far_d = i, d
    ring = list(pts[far_i:]) + list(pts[:far_i + 1])
    corners = simplify(ring, tolerance)
    if corners:
        corners.pop()
    n = len(corners)
    kept = []
    for i in range(n):
        prev = corners[(i + n - 1) % n]
        p = corners[i]
        nxt = corners[(i + 1) % n]
        if dot(norm(sub(p, prev)), norm(sub(nxt, p))) < 0.9:
            kept.append(p)
    if not kept:
        return []
    best_i, best_d = 0, float("inf")
    for i, p in enumerate(kept):
        d = dist(p, start)
        if d < best_d:
            best_i, best_d = i, d
    return kept[best_i:] + kept[:best_i]


def polygon(pts, n):
    corners = closed_corners(pts)
    if len(corners) != n:
        return None
    return Shape(TRIANGLE if n == 3 else QUADRILATERAL, corners)


def sharp_corner(pts, corners):
    reach = path_length(pts) * 0.05
    inner = corners[1:-1]
    for c in inner:
        try:
            at = pts.index(c)
        except ValueError:
            continue

        def walk(forward):
            gone = 0.0
            i = at
            while True:
                nxt = i + 1 if forward else i - 1
                if i < 0 or i >= len(pts) or nxt < 0 or nxt >= len(pts):
                    return pts[i] if 0 <= i < len(pts) else None
                gone += dist(pts[i], pts[nxt])
                i = nxt
                if gone >= reach:
                    return pts[nxt] if 0 <= nxt < len(pts) else pts[i]

        before, after = walk(False), walk(True)
        if before is None or after is None:
            continue
        if dot(norm(sub(c, before)), norm(sub(after, c))) < 0.77:
            return True
    return False


def outline_error(shape, pts):
    if not pts:
        return 0.0
    outline = shape.outline()
    total = 0.0
    for p in pts:
        best = float("inf")
        for i in range(len(outline) - 1):
            d = distance_to_segment(p, outline[i], outline[i + 1])
            if d < best:
                best = d
        total += best
    return total / len(pts) / size(pts)


def axes_shape(kind, c, a, b):
    return Shape(kind, [c, add(c, a), add(c, b), sub(c, a), sub(c, b)])


def ellipse_points(nodes):
    get = lambda i: nodes[i] if i < len(nodes) else (0.0, 0.0)
    c = get(0)
    a = sub(get(1), c)
    b = sub(get(2), c)
    out = []
    for i in range(OUTLINE_STEPS + 1):
        t = i / float(OUTLINE_STEPS) * math.tau
        out.append((c[0] + a[0] * math.cos(t) + b[0] * math.sin(t),
                    c[1] + a[1] * math.cos(t) + b[1] * math.sin(t)))
    return out


def oriented(c, u, a, b, start):
    v = (-u[1], u[0])
    s = sub(start, c)
    if abs(dot(s, u)) / max(1e-3, a) >= abs(dot(s, v)) / max(1e-3, b):
        sign = 1.0 if dot(s, u) >= 0 else -1.0
        ua = mul(u, a * sign)
        vb = mul(v, b)
    else:
        sign = 1.0 if dot(s, v) >= 0 else -1.0
        ua = mul(v, b * sign)
        vb = mul(u, -a)
    return axes_shape(ELLIPSE, c, ua, vb)


def oval_ellipse(oval, start):
    (centre, a, b) = oval
    xx = a[0] * a[0] + b[0] * b[0]
    xy = a[0] * a[1] + b[0] * b[1]
    yy = a[1] * a[1] + b[1] * b[1]
    mean = (xx + yy) * 0.5
    gap = math.sqrt(((xx - yy) * 0.5) ** 2 + xy * xy)
    angle = 0.5 * math.atan2(2.0 * xy, xx - yy)
    return oriented(centre, (math.cos(angle), math.sin(angle)),
                    math.sqrt(mean + gap), math.sqrt(max(0.0, mean - gap)), start)


# ---------------------------------------------------------------- ellipse fit
def _dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross3(a, b):
    return [a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0]]


def _transposed(m):
    return [[m[j][i] for j in range(3)] for i in range(3)]


def _product(m, n):
    cols = _transposed(n)
    return [[sum(m[r][k] * cols[c][k] for k in range(3)) for c in range(3)]
            for r in range(3)]


def _inverse(m):
    r, s, t = m
    det = _dot3(r, _cross3(s, t))
    if abs(det) < 1e-12:
        return None
    cofs = [_cross3(s, t), _cross3(t, r), _cross3(r, s)]
    inv = _transposed([list(c) for c in cofs])
    return [[x / det for x in row] for row in inv]


def _eigenvalues(m):
    a, b, c = m[0]
    d, e, f = m[1]
    g, h, i = m[2]
    trace = a + e + i
    minors = a * e - b * d + a * i - c * g + e * i - f * h
    det = _dot3([a, b, c], _cross3([d, e, f], [g, h, i]))
    p = minors - trace * trace / 3.0
    q = -2.0 * trace ** 3 / 27.0 + trace * minors / 3.0 - det
    if p >= 0.0:
        return [trace / 3.0] * 3
    r = 2.0 * math.sqrt(-p / 3.0)
    turn = math.acos(max(-1.0, min(1.0, 3.0 * q / (p * r)))) / 3.0
    return [trace / 3.0 + r * math.cos(turn - k * math.tau / 3.0)
            for k in range(3)]


def _eigenvector(m, value):
    a, b, c = m[0]
    d, e, f = m[1]
    g, h, i = m[2]
    vectors = [[a - value, b, c], [d, e - value, f], [g, h, i - value]]
    cands = [_cross3(vectors[0], vectors[1]),
             _cross3(vectors[1], vectors[2]),
             _cross3(vectors[2], vectors[0])]
    best = [0.0, 0.0, 0.0]
    for v in cands:
        if _dot3(v, v) > _dot3(best, best):
            best = v
    return best


def fit_oval(pts):
    if len(pts) < 5:
        return None
    lo, hi = bounds(pts)
    hx = (hi[0] - lo[0]) / 2.0
    hy = (hi[1] - lo[1]) / 2.0
    if min(hx, hy) < 0.001:
        return None
    count = float(len(pts))
    mx = sum(p[0] for p in pts) / count
    my = sum(p[1] for p in pts) / count
    high = [[0.0] * 3 for _ in range(3)]
    both = [[0.0] * 3 for _ in range(3)]
    low = [[0.0] * 3 for _ in range(3)]

    def add(sum_m, u, v):
        for r in range(3):
            for c in range(3):
                sum_m[r][c] += u[r] * v[c]

    for p in pts:
        x = (p[0] - mx) / hx
        y = (p[1] - my) / hy
        second = [x * x, x * y, y * y]
        first = [x, y, 1.0]
        add(high, second, second)
        add(both, second, first)
        add(low, first, first)
    inv_low = _inverse(low)
    if inv_low is None:
        return None
    to_low = [[-x for x in row] for row in _product(inv_low, _transposed(both))]
    left = [list(row) for row in high]
    for r, row in enumerate(_product(both, to_low)):
        for c in range(3):
            left[r][c] += row[c]
    r, s, t = left
    m = [[x / 2.0 for x in t], [-x for x in s], [x / 2.0 for x in r]]

    def roundness(v):
        a, b, c = v
        denom = a * a + b * b + c * c
        return (4.0 * a * c - b * b) / denom if denom > 1e-18 else float("nan")

    cands = [_eigenvector(m, value) for value in _eigenvalues(m)]
    cands = [v for v in cands if math.isfinite(roundness(v))]
    if not cands:
        return None
    conic = max(cands, key=roundness)
    if roundness(conic) <= 0.0:
        return None
    a, b, c = conic
    d, e, f = [_dot3(row, conic) for row in to_low]
    det = 4.0 * a * c - b * b
    if abs(det) < 1e-18:
        return None
    cx = (b * e - 2.0 * c * d) / det
    cy = (b * d - 2.0 * a * e) / det
    level = -(f + (d * cx + e * cy) / 2.0)
    angle = 0.5 * math.atan2(b, a - c)
    sin_a, cos_a = math.sin(angle), math.cos(angle)
    along = a * cos_a * cos_a + b * sin_a * cos_a + c * sin_a * sin_a
    across = a * sin_a * sin_a - b * sin_a * cos_a + c * cos_a * cos_a
    if abs(along) < 1e-18 or abs(across) < 1e-18:
        return None
    ra = math.sqrt(level / along)
    rb = math.sqrt(level / across)
    centre = (mx + hx * cx, my + hy * cy)
    av = (hx * cos_a * ra, hy * sin_a * ra)
    bv = (hx * -sin_a * rb, hy * cos_a * rb)
    if not (finite(centre) and finite(av) and finite(bv)):
        return None
    return (centre, av, bv)


def fit_ellipse(pts):
    if not pts:
        return Shape(ELLIPSE, [])
    sum_c = (0.0, 0.0)
    weight = 0.0
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        l = dist(a, b)
        mid = lerp(a, b, 0.5)
        sum_c = (sum_c[0] + mid[0] * l, sum_c[1] + mid[1] * l)
        weight += l
    c = (sum_c[0] / weight, sum_c[1] / weight) if weight > 0 else pts[0]
    xx = xy = yy = 0.0
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        l = dist(a, b)
        mid = lerp(a, b, 0.5)
        dx, dy = mid[0] - c[0], mid[1] - c[1]
        xx += dx * dx * l
        xy += dx * dy * l
        yy += dy * dy * l
    w = max(weight, 1e-6)
    xx, xy, yy = xx / w, xy / w, yy / w
    mean = (xx + yy) * 0.5
    gap = math.sqrt(((xx - yy) * 0.5) ** 2 + xy * xy)
    l1, l2 = mean + gap, max(0.0, mean - gap)
    angle = 0.5 * math.atan2(2.0 * xy, xx - yy)
    start = pts[0]
    return oriented(c, (math.cos(angle), math.sin(angle)),
                    math.sqrt(2.0 * l1), math.sqrt(2.0 * l2), start)


def fit_round(stroke):
    pts = [p for p in stroke if finite(p)]
    if not pts:
        return Shape(ELLIPSE, [])
    oval = fit_oval(pts)
    if oval is None:
        return fit_ellipse(pts)
    return oval_ellipse(oval, pts[0])


def fit_arc(pts):
    oval = fit_oval(pts)
    if oval is None:
        return None
    arc = arc_of(oval, pts)
    return arc[0] if arc else None


def arc_of(oval, pts):
    centre = oval[0]

    def angle(p):
        return math.atan2(p[1] - centre[1], p[0] - centre[0])

    if not pts:
        return None
    first = angle(pts[0])
    was, gone, least, most = first, 0.0, 0.0, 0.0
    for p in pts:
        now = angle(p)
        gone += (now - was + math.pi) % math.tau - math.pi
        least = min(least, gone)
        most = max(most, gone)
        was = now
    if most - least < 1e-4:
        return None
    if gone < 0.0:
        frm, to = first + most, first + least
    else:
        frm, to = first + least, first + most

    def at_angle(a):
        way = (math.cos(a), math.sin(a))
        whole = cross(oval[1], oval[2])
        if abs(whole) < 1e-12:
            return centre
        s = cross(way, oval[2]) / whole
        t = cross(oval[1], way) / whole
        scale = 1.0 / max(1e-9, math.hypot(s, t))
        return add(centre, mul(way, scale))

    nodes = [at_angle(frm), at_angle((frm + to) * 0.5), at_angle(to),
             centre, add(centre, oval[1]), add(centre, oval[2])]
    if not all(finite(p) for p in nodes):
        return None
    return Shape(ARC, nodes), (most - least) / math.tau


def arc_points(nodes):
    get = lambda i: nodes[i] if i < len(nodes) else (0.0, 0.0)
    start, middle, end, centre = get(0), get(1), get(2), get(3)
    a = sub(get(4), centre)
    b = sub(get(5), centre)
    whole = cross(a, b)
    if abs(whole) < 1e-6:
        return [start, end]

    def place(p):
        d = sub(p, centre)
        s = cross(d, b) / whole
        t = cross(a, d) / whole
        return math.atan2(t, s)

    frm, by, to = place(start), place(middle), place(end)
    norm_t = lambda t: t % math.tau
    ccw = norm_t(by - frm) <= norm_t(to - frm)
    sweep = norm_t(to - frm) if ccw else -norm_t(frm - to)
    out = []
    for i in range(OUTLINE_STEPS + 1):
        ang = frm + sweep * i / float(OUTLINE_STEPS)
        out.append(add(centre, add(mul(a, math.cos(ang)), mul(b, math.sin(ang)))))
    return out


def fit_rect(pts):
    corners = closed_corners(pts)
    if len(corners) >= 3:
        n = len(corners)
        s = c = 0.0
        for i in range(n):
            a, b = corners[i], corners[(i + 1) % n]
            d = sub(b, a)
            t = math.atan2(d[1], d[0]) * 4.0
            w = length(d)
            s += math.sin(t) * w
            c += math.cos(t) * w
        angle = math.atan2(s, c) / 4.0
    else:
        angle = 0.0
    u = (math.cos(angle), math.sin(angle))
    v = (-u[1], u[0])
    source = corners if len(corners) >= 3 else pts
    x0 = y0 = float("inf")
    x1 = y1 = float("-inf")
    for p in source:
        x, y = dot(p, u), dot(p, v)
        x0, x1 = min(x0, x), max(x1, x)
        y0, y1 = min(y0, y), max(y1, y)
    at = lambda x, y: add(mul(u, x), mul(v, y))
    nodes = [at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1)]
    start = pts[0] if pts else (0.0, 0.0)
    best = 0
    best_d = float("inf")
    for i, p in enumerate(nodes):
        d = dist(p, start)
        if d < best_d:
            best, best_d = i, d
    return Shape(RECTANGLE, nodes[best:] + nodes[:best])


def squared(quad):
    get = lambda i: quad.nodes[i] if i < len(quad.nodes) else (0.0, 0.0)
    p0, p1, p2, p3 = get(0), get(1), get(2), get(3)
    side = (dist(p0, p1) + dist(p1, p2) + dist(p2, p3) + dist(p3, p0)) * 0.25
    c = centroid([p0, p1, p2, p3])
    turn = 1.0 if cross(sub(p1, p0), sub(p2, p1)) >= 0.0 else -1.0
    u = mul(norm(sub(p1, p0)) if dist(p1, p0) > 1e-6 else (1.0, 0.0), side * 0.5)
    v = mul((-u[1], u[0]), turn)
    return Shape(SQUARE, [sub(sub(c, u), v), sub(add(c, u), v),
                          add(add(c, u), v), add(sub(c, u), v)])


def equilateral(t):
    c = centroid(t.nodes)
    first = sub(t.nodes[0], c) if t.nodes else (0.0, 0.0)
    r = sum(dist(p, c) for p in t.nodes) / max(1, len(t.nodes))
    a0 = math.atan2(first[1], first[0])
    if len(t.nodes) >= 3:
        a, b, d = t.nodes[0], t.nodes[1], t.nodes[2]
        turn = 1.0 if cross(sub(b, a), sub(d, a)) >= 0.0 else -1.0
    else:
        turn = 1.0
    nodes = []
    for k in range(3):
        ang = a0 + turn * k * math.tau / 3.0
        nodes.append(add(c, mul((math.cos(ang), math.sin(ang)), r)))
    return Shape(EQUILATERAL, nodes)


def with_circle(ellipse):
    c, a, b = ellipse.ellipse_frame()
    round_ratio = min(length(a), length(b)) / max(1e-3, max(length(a), length(b)))
    out = [ellipse]
    if round_ratio > 0.75:
        r = (length(a) + length(b)) * 0.5
        out.append(axes_shape(CIRCLE, c, (r, 0.0), (0.0, r)))
    return out


def recognise(stroke):
    pts = [tuple(p) for p in stroke if finite(p)]
    total = path_length(pts)
    if len(pts) < 2 or total < 4.0:
        return []
    first, last = pts[0], pts[-1]
    chord = dist(first, last)
    widest = 0.0
    for p in pts:
        widest = max(widest, distance_to_segment(p, first, last))
    if widest <= STRAIGHT * max(1.0, chord):
        return [line_of(pts)]
    if chord > CLOSED * total:
        polyline = Shape(POLYLINE, simplify(pts, CORNER_TOLERANCE * size(pts)))
        oval = fit_oval(pts)
        arc = arc_of(oval, pts) if oval is not None else None
        ellipse = None
        if oval is not None and arc is not None and arc[1] >= ROUND_COVERS:
            ellipse = oval_ellipse(oval, first)
        if arc is not None:
            outline = ellipse if (arc[1] >= 1.0 and ellipse is not None) else arc[0]
            arc_error = outline_error(outline, pts)
        else:
            arc_error = float("inf")
        cornered = (len(polyline.nodes) >= 3
                    and sharp_corner(pts, polyline.nodes)
                    and arc_error > 2.0 * outline_error(polyline, pts))
        if len(polyline.nodes) >= 3 and (arc_error > 0.04 or cornered):
            return [polyline, line_of(pts)]
        if ellipse is not None:
            return with_circle(ellipse)
        if arc is not None:
            return [arc[0], line_of(pts)]
        return [polyline]
    ellipse = fit_round(pts)
    ellipse_error = outline_error(ellipse, pts)
    corners = closed_corners(pts)
    polygon_shape = None
    if len(corners) == 3:
        polygon_shape = Shape(TRIANGLE, corners)
    elif len(corners) == 4:
        polygon_shape = Shape(QUADRILATERAL, corners)
    out = []
    if polygon_shape is not None and outline_error(polygon_shape, pts) < ellipse_error * 0.8:
        if polygon_shape.kind == TRIANGLE:
            out.extend([polygon_shape, equilateral(polygon_shape)])
        else:
            out.extend([polygon_shape, fit_rect(pts), ellipse])
    elif polygon_shape is not None:
        out.append(ellipse)
        if polygon_shape.kind == QUADRILATERAL:
            out.extend([polygon_shape, fit_rect(pts)])
        else:
            out.append(polygon_shape)
    else:
        out = with_circle(ellipse)
    return out


def best_shape(stroke):
    """The single shape a held stroke should snap to, or None."""
    found = recognise(stroke)
    if not found:
        return None
    shape = found[0]
    if shape.kind == QUADRILATERAL:
        rect = fit_rect(stroke)
        p0, p1, p2, p3 = rect.nodes[0], rect.nodes[1], rect.nodes[2], rect.nodes[3]
        w, h = dist(p0, p1), dist(p0, p3)
        if h > 0 and abs(1.0 - w / h) < 0.2:
            return squared(rect)
        return rect
    if shape.kind == TRIANGLE:
        return equilateral(shape)
    if shape.kind == ELLIPSE:
        c, a, b = shape.ellipse_frame()
        ratio = min(length(a), length(b)) / max(1e-3, max(length(a), length(b)))
        if ratio > 0.82:
            return shape.as_kind(CIRCLE, stroke)
    return shape
