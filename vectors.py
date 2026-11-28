from math import sqrt, sin, cos


def add(*vectors):
    return tuple(map(sum, zip(*vectors)))


def subtract(v1, v2):
    return tuple(a - b for a, b in zip(v1, v2))


def scale(s, v):
    return tuple(s * c for c in v)


def dot(u, v):
    return sum(a * b for a, b in zip(u, v))


def length(v):
    return sqrt(dot(v, v))


def distance(p1, p2):
    return length(subtract(p1, p2))


def to_cartesian(polar):
    r, theta = polar
    return (r * cos(theta), r * sin(theta))


def rotate2d(angle, v):
    x, y = v
    return (x * cos(angle) - y * sin(angle),
            x * sin(angle) + y * cos(angle))


def normalize(v):
    n = length(v)
    return (v[0] / n, v[1] / n) if n else (0.0, 0.0)


def perpendicular(v):
    return (-v[1], v[0])
