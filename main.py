import random
from math import cos, sin
from itertools import combinations

import pygame

import vectors
from models import Ship, Asteroid
from collision import (compute_aabb, find_colliding_pairs_aabb,
                       find_colliding_pairs_sat, find_colliding_pairs_two_phase,
                       find_separating_axis, project, laser_hits)

WIDTH, HEIGHT = 800, 800
FPS = 60
NUM_ASTEROIDS = 12
SEED = 7
ACCELERATION = 3
ROTATION_SPEED = 3

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GREEN = (80, 220, 120)
RED = (255, 70, 70)
GRAY = (110, 110, 130)
YELLOW = (255, 210, 80)

MODES = {pygame.K_1: "AABB", pygame.K_2: "SAT", pygame.K_3: "HULL+SAT"}
ORANGE = (255, 160, 60)
CYAN = (80, 200, 255)
DIM = (60, 60, 80)
RADIUS_PRESETS = [0.5, 0.3]

def to_pixels(x, y):
    return (WIDTH / 2 + WIDTH * x / 20, HEIGHT / 2 - HEIGHT * y / 20)


def draw_poly(screen, points, color, width=2):
    pixel_points = [to_pixels(x, y) for x, y in points]
    pygame.draw.lines(screen, color, True, pixel_points, width)


def draw_aabb(screen, box, color):
    left, top = to_pixels(box.min_pt[0], box.max_pt[1])
    right, bottom = to_pixels(box.max_pt[0], box.min_pt[1])
    pygame.draw.rect(screen, color, pygame.Rect(left, top, right - left, bottom - top), 1)


def draw_segment(screen, segment, color, width=1):
    pygame.draw.line(screen, color, to_pixels(*segment[0]), to_pixels(*segment[1]), width)


def draw_text_block(screen, font, lines, x, y, colors=None):
    if not lines:
        return
    surfaces = [font.render(line, True, (colors or {}).get(k, WHITE))
                for k, line in enumerate(lines)]
    w = max(s.get_width() for s in surfaces) + 12
    h = 20 * len(lines) + 6
    panel = pygame.Surface((w, h), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 170))
    screen.blit(panel, (x - 6, y - 3))
    for k, s in enumerate(surfaces):
        screen.blit(s, (x, y + 20 * k))


def draw_dashed_poly(screen, points, color, dash=6, gap=4):
    pixel_points = [to_pixels(x, y) for x, y in points]
    n = len(pixel_points)
    for i in range(n):
        start = pygame.math.Vector2(pixel_points[i])
        end = pygame.math.Vector2(pixel_points[(i + 1) % n])
        edge_length = start.distance_to(end)
        if edge_length == 0:
            continue
        direction = (end - start) / edge_length
        pos = 0.0
        while pos < edge_length:
            seg_end = min(pos + dash, edge_length)
            pygame.draw.line(screen, color, start + direction * pos, start + direction * seg_end, 1)
            pos += dash + gap

class Game:
    def __init__(self, num_asteroids=NUM_ASTEROIDS, seed=SEED):
        self.seed = seed
        self.ship = Ship()
        self.asteroids = []
        self.show_boxes = True
        self.paused = False
        self.laser = None
        self.mode = "AABB"
        self.show_circles = False
        self.debug = False
        self.min_radius = RADIUS_PRESETS[0]
        self.sat_runs = 0
        self.stats = {}
        self.reset(num_asteroids)

        self.world_points = []
        self.aabbs = []
        self.aabb_pairs = []
        self.sat_pairs = []
        self.hull_points = []
        self.hull_pairs = []
        self.aabb_colliding = set()
        self.colliding_pairs = []
        self.colliding = set()

    def reset(self, num_asteroids):
        if self.seed is not None:
            random.seed(self.seed)
        self.asteroids = [self.spawn_asteroid() for _ in range(num_asteroids)]
        self.reset_stats()

    def reset_stats(self):
        self.stats = {"frames": 0, "pairs": 0, "sat_runs": 0,
                      "aabb": 0, "sat": 0, "hull": 0,
                      "aabb_extra": 0, "sat_extra": 0}

    def spawn_asteroid(self):
        ast = Asteroid(min_radius=self.min_radius)
        while True:
            ast.x, ast.y = random.uniform(-9, 9), random.uniform(-9, 9)
            if vectors.length((ast.x - self.ship.x, ast.y - self.ship.y)) > 3:
                return ast

    def handle_keys(self, keys, milliseconds):
        dt = milliseconds / 1000.0
        if keys[pygame.K_LEFT]:
            self.ship.rotation_angle += ROTATION_SPEED * dt
        if keys[pygame.K_RIGHT]:
            self.ship.rotation_angle -= ROTATION_SPEED * dt

        direction = 0
        if keys[pygame.K_UP]:
            direction = 1
        elif keys[pygame.K_DOWN]:
            direction = -1
        if direction:
            ax = direction * ACCELERATION * cos(self.ship.rotation_angle)
            ay = direction * ACCELERATION * sin(self.ship.rotation_angle)
            self.ship.vx += ax * dt
            self.ship.vy += ay * dt

        self.laser = self.ship.laser_segment() if keys[pygame.K_SPACE] else None

    def update(self, milliseconds):
        if not self.paused:
            self.ship.move(milliseconds)
            for ast in self.asteroids:
                ast.move(milliseconds)

        if self.laser:
            self.asteroids = [a for a in self.asteroids if not laser_hits(a, self.laser)]

        self.detect_collisions()
        if not self.paused:
            self.accumulate_stats()

    def accumulate_stats(self):
        n = len(self.asteroids)
        hull_set = set(self.hull_pairs)
        s = self.stats
        s["frames"] += 1
        s["pairs"] += n * (n - 1) // 2
        s["sat_runs"] += self.sat_runs
        s["aabb"] += len(self.aabb_pairs)
        s["sat"] += len(self.sat_pairs)
        s["hull"] += len(self.hull_pairs)
        s["aabb_extra"] += len(set(self.aabb_pairs) - hull_set)
        s["sat_extra"] += len(set(self.sat_pairs) - hull_set)

    def detect_collisions(self):
        """소행성끼리 충돌 판정
        비교를 위해 AABB와 SAT를 매 프레임 둘 다 계산하고,
        화면 색은 현재 모드의 결과를 따른다."""
        self.world_points = [a.transformed() for a in self.asteroids]
        self.aabbs = [compute_aabb(pts) for pts in self.world_points]

        self.aabb_pairs = find_colliding_pairs_aabb(self.aabbs)
        self.sat_pairs = find_colliding_pairs_sat(self.world_points)
        self.hull_points = [a.transformed(a.hull) for a in self.asteroids]
        centers = [(a.x, a.y) for a in self.asteroids]
        radii = [a.bound_radius for a in self.asteroids]
        self.hull_pairs, self.sat_runs = find_colliding_pairs_two_phase(
            centers, radii, self.hull_points)
        self.aabb_colliding = {i for pair in self.aabb_pairs for i in pair}

        self.colliding_pairs = {"AABB": self.aabb_pairs,
                                "SAT": self.sat_pairs,
                                "HULL+SAT": self.hull_pairs}[self.mode]
        self.colliding = {i for pair in self.colliding_pairs for i in pair}

    def render(self, screen, font, fps=0.0):
        screen.fill(BLACK)

        for i, pts in enumerate(self.world_points):
            color = RED if i in self.colliding else GREEN
            draw_poly(screen, pts, color)
            if self.mode == "HULL+SAT":
                draw_dashed_poly(screen, self.hull_points[i], color)
                ast = self.asteroids[i]
                for p in ast.transformed(ast.concave_points):
                    pygame.draw.circle(screen, ORANGE, to_pixels(*p), 4)
            if self.show_boxes:
                draw_aabb(screen, self.aabbs[i], RED if i in self.aabb_colliding else GRAY)
            if self.show_circles:
                ast = self.asteroids[i]
                pygame.draw.circle(screen, DIM, to_pixels(ast.x, ast.y),
                                   ast.bound_radius * WIDTH / 20, 1)

        draw_poly(screen, self.ship.transformed(), WHITE)
        if self.laser:
            draw_segment(screen, self.laser, YELLOW, 2)

        debug_text = self.draw_debug(screen) if self.debug else None

        n = len(self.asteroids)
        hull_set = set(self.hull_pairs)
        aabb_extra = len(set(self.aabb_pairs) - hull_set)
        sat_extra = len(set(self.sat_pairs) - hull_set)
        concave_count = sum(a.is_concave for a in self.asteroids)
        total_pairs = n * (n - 1) // 2
        hud = [
            f"Mode: {self.mode}   (1: AABB  2: SAT  3: HULL+SAT)",
            f"Asteroids: {n} (concave: {concave_count}, min r = {self.min_radius})   Pairs: {total_pairs}",
            f"Colliding pairs  AABB: {len(self.aabb_pairs)}  SAT: {len(self.sat_pairs)}"
            f"  HULL+SAT: {len(self.hull_pairs)}",
            f"Extra vs HULL+SAT  AABB: {aabb_extra}  SAT(raw): {sat_extra}",
            f"SAT runs (after circle filter): {self.sat_runs} / {total_pairs}",
            f"FPS: {fps:.0f}" + ("   [PAUSED]" if self.paused else ""),
            "B: boxes  C: circles  D: debug  K: concavity  S: reset stats",
            "P: pause  R: reset  +/-: count",
        ]
        draw_text_block(screen, font, hud, 10, 10)

        s = self.stats
        def pct(a, b):
            return f"{100 * a / b:.1f}%" if b else "-"
        bottom = [
            f"[Cumulative over {s['frames']} frames]",
            f"AABB positives: {s['aabb']}  -> false vs HULL+SAT: {s['aabb_extra']} ({pct(s['aabb_extra'], s['aabb'])})",
            f"Raw SAT positives: {s['sat']}  -> false vs HULL+SAT: {s['sat_extra']} ({pct(s['sat_extra'], s['sat'])})",
            f"SAT skipped by circle early out: {pct(s['pairs'] - s['sat_runs'], s['pairs'])}"
            f"  ({s['sat_runs']} runs / {s['pairs']} pair checks)",
        ]
        if debug_text:
            bottom.insert(0, debug_text)
        draw_text_block(screen, font, bottom, 10, HEIGHT - 20 * len(bottom) - 6,
                        {0: YELLOW} if debug_text else None)

    def draw_debug(self, screen):
        n = len(self.asteroids)
        if n < 2:
            return None
        centers = [(a.x, a.y) for a in self.asteroids]
        hull_set = set(self.hull_pairs)
        candidates = [p for p in combinations(range(n), 2) if p not in hull_set]
        i, j = min(candidates or combinations(range(n), 2),
                   key=lambda p: vectors.distance(centers[p[0]], centers[p[1]]))

        for k in (i, j):
            ast = self.asteroids[k]
            pygame.draw.circle(screen, YELLOW, to_pixels(ast.x, ast.y),
                               ast.bound_radius * WIDTH / 20, 1)

        hull_i, hull_j = self.hull_points[i], self.hull_points[j]
        axis = find_separating_axis(hull_i, hull_j)
        if axis is None:
            return f"Debug #{i}-#{j}: no separating axis -> COLLIDING"

        u = vectors.normalize(axis)
        mid = vectors.scale(0.5, vectors.add(centers[i], centers[j]))
        side = max(self.asteroids[i].bound_radius, self.asteroids[j].bound_radius) + 0.6
        base = min((vectors.add(mid, vectors.scale(sign * side, vectors.perpendicular(u)))
                    for sign in (1, -1)), key=vectors.length)
        draw_segment(screen, (vectors.add(base, vectors.scale(-4, u)),
                              vectors.add(base, vectors.scale(4, u))), WHITE, 1)

        for pts, color in ((hull_i, ORANGE), (hull_j, CYAN)):
            rel = [vectors.subtract(p, mid) for p in pts]
            lo, hi = project(rel, u)
            start = vectors.add(base, vectors.scale(lo, u))
            end = vectors.add(base, vectors.scale(hi, u))
            draw_segment(screen, (start, end), color, 5)
            for p, value in ((min(pts, key=lambda q: vectors.dot(vectors.subtract(q, mid), u)), lo),
                             (max(pts, key=lambda q: vectors.dot(vectors.subtract(q, mid), u)), hi)):
                draw_segment(screen, (p, vectors.add(base, vectors.scale(value, u))), color, 1)

        return f"Debug #{i}-#{j}: separating axis found -> NOT colliding"

def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Asteroids Collision Detection - AABB vs SAT vs Hull + SAT")
    font = pygame.font.SysFont("consolas", 16)
    clock = pygame.time.Clock()

    game = Game()
    done = False
    while not done:
        clock.tick(FPS)
        milliseconds = clock.get_time()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                done = True
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    done = True
                elif event.key in MODES:
                    game.mode = MODES[event.key]
                elif event.key == pygame.K_b:
                    game.show_boxes = not game.show_boxes
                elif event.key == pygame.K_c:
                    game.show_circles = not game.show_circles
                elif event.key == pygame.K_d:
                    game.debug = not game.debug
                elif event.key == pygame.K_k:
                    idx = RADIUS_PRESETS.index(game.min_radius)
                    game.min_radius = RADIUS_PRESETS[(idx + 1) % len(RADIUS_PRESETS)]
                    game.reset(NUM_ASTEROIDS)
                elif event.key == pygame.K_s:
                    game.reset_stats()
                elif event.key == pygame.K_p:
                    game.paused = not game.paused
                elif event.key == pygame.K_r:
                    game.seed = random.randrange(10**6)
                    game.reset(NUM_ASTEROIDS)
                elif event.key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                    game.asteroids.append(game.spawn_asteroid())
                elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS) and game.asteroids:
                    game.asteroids.pop()

        game.handle_keys(pygame.key.get_pressed(), milliseconds)
        game.update(milliseconds)
        game.render(screen, font, clock.get_fps())
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
