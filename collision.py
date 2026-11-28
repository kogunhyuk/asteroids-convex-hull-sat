from dataclasses import dataclass
from itertools import combinations

import vectors

@dataclass
class AABB:
    min_pt: tuple
    max_pt: tuple


def compute_aabb(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return AABB((min(xs), min(ys)), (max(xs), max(ys)))


def aabb_overlap(a, b):
    if a.max_pt[0] < b.min_pt[0] or b.max_pt[0] < a.min_pt[0]:
        return False
    if a.max_pt[1] < b.min_pt[1] or b.max_pt[1] < a.min_pt[1]:
        return False
    return True


def find_colliding_pairs_aabb(aabbs):
    pairs = []
    for i, j in combinations(range(len(aabbs)), 2):
        if aabb_overlap(aabbs[i], aabbs[j]):
            pairs.append((i, j))
    return pairs

def get_axes(points):
    axes = []
    n = len(points)
    for i in range(n):
        edge = vectors.subtract(points[(i + 1) % n], points[i])
        if edge == (0, 0):
            continue
        axes.append(vectors.perpendicular(edge))
    return axes


def project(points, axis):
    dots = [vectors.dot(p, axis) for p in points]
    return min(dots), max(dots)


def find_separating_axis(points_a, points_b):
    for axis in get_axes(points_a) + get_axes(points_b):
        min_a, max_a = project(points_a, axis)
        min_b, max_b = project(points_b, axis)
        if max_a < min_b or max_b < min_a:
            return axis
    return None


def sat_overlap(points_a, points_b):
    return find_separating_axis(points_a, points_b) is None


def find_colliding_pairs_sat(polygons):
    pairs = []
    for i, j in combinations(range(len(polygons)), 2):
        if sat_overlap(polygons[i], polygons[j]):
            pairs.append((i, j))
    return pairs

def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def convex_hull(points):
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)

    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)

    return lower[:-1] + upper[:-1]

def circles_overlap(c1, r1, c2, r2):
    dx = c1[0] - c2[0]
    dy = c1[1] - c2[1]
    return dx * dx + dy * dy < (r1 + r2) ** 2


def find_colliding_pairs_two_phase(centers, radii, polygons):
    pairs = []
    sat_runs = 0
    for i, j in combinations(range(len(polygons)), 2):
        if not circles_overlap(centers[i], radii[i], centers[j], radii[j]):
            continue
        sat_runs += 1
        if sat_overlap(polygons[i], polygons[j]):
            pairs.append((i, j))
    return pairs, sat_runs

def standard_form(p1, p2):
    x1, y1 = p1
    x2, y2 = p2
    a = y2 - y1
    b = x1 - x2
    c = x1 * y2 - x2 * y1
    return a, b, c


def line_intersection(s1, s2):
    a1, b1, c1 = standard_form(*s1)
    a2, b2, c2 = standard_form(*s2)
    det = a1 * b2 - a2 * b1
    if abs(det) < 1e-12:
        return None
    x = (c1 * b2 - c2 * b1) / det
    y = (a1 * c2 - a2 * c1) / det
    return (x, y)


def segments_intersect(s1, s2):
    p = line_intersection(s1, s2)
    if p is None:
        return False
    d1 = vectors.distance(*s1)
    d2 = vectors.distance(*s2)
    eps = 1e-9
    return (vectors.distance(s1[0], p) <= d1 + eps and
            vectors.distance(s1[1], p) <= d1 + eps and
            vectors.distance(s2[0], p) <= d2 + eps and
            vectors.distance(s2[1], p) <= d2 + eps)


def laser_hits(model, laser):
    return any(segments_intersect(seg, laser) for seg in model.segments())
