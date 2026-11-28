from math import pi
from random import randint, uniform

import vectors
from collision import convex_hull

WORLD_MIN, WORLD_MAX = -10, 10
WORLD_SIZE = WORLD_MAX - WORLD_MIN


class PolygonModel:

    def __init__(self, points):
        self.points = points
        self.rotation_angle = 0
        self.x = 0
        self.y = 0
        self.vx = 0
        self.vy = 0
        self.angular_velocity = 0

    def transformed(self, points=None):
        if points is None:
            points = self.points
        rotated = [vectors.rotate2d(self.rotation_angle, v) for v in points]
        return [vectors.add((self.x, self.y), v) for v in rotated]

    def move(self, milliseconds):
        dt = milliseconds / 1000.0
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.rotation_angle += self.angular_velocity * dt

        if self.x < WORLD_MIN:
            self.x += WORLD_SIZE
        elif self.x > WORLD_MAX:
            self.x -= WORLD_SIZE
        if self.y < WORLD_MIN:
            self.y += WORLD_SIZE
        elif self.y > WORLD_MAX:
            self.y -= WORLD_SIZE

    def segments(self):
        pts = self.transformed()
        n = len(pts)
        return [(pts[i], pts[(i + 1) % n]) for i in range(n)]


class Ship(PolygonModel):
    def __init__(self):
        super().__init__([(0.5, 0), (-0.25, 0.25), (-0.25, -0.25)])

    def laser_segment(self, laser_length=20):
        nose = self.transformed()[0]
        direction = vectors.to_cartesian((laser_length, self.rotation_angle))
        return nose, vectors.add(nose, direction)


class Asteroid(PolygonModel):
    def __init__(self, min_radius=0.5, max_radius=1.0):
        sides = randint(5, 9)
        vs = [vectors.to_cartesian((uniform(min_radius, max_radius), 2 * pi * i / sides))
              for i in range(sides)]
        super().__init__(vs)
        self.vx = uniform(-1, 1)
        self.vy = uniform(-1, 1)
        self.angular_velocity = uniform(-pi / 2, pi / 2)

        self.hull = convex_hull(self.points)
        self.concave_points = [p for p in self.points if p not in self.hull]
        self.is_concave = len(self.concave_points) > 0

        self.bound_radius = max(vectors.length(p) for p in self.points)
