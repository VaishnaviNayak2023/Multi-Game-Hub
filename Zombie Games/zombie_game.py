import pygame
import math
import random
import sys
import time

# ── Init ──────────────────────────────────────────────────────────────────────
pygame.init()
pygame.mixer.init()

W, H = 900, 650
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("🧟 DEAD ZONE — Survive the Horde")
clock = pygame.time.Clock()

# ── Palette ───────────────────────────────────────────────────────────────────
BG          = (10, 14, 10)
GRASS_DARK  = (15, 28, 15)
GRASS_MID   = (18, 35, 18)
GREEN_DIM   = (30, 60, 30)
RED         = (220, 40, 40)
RED_BRIGHT  = (255, 80, 80)
ZOMBIE_GRN  = (80, 140, 60)
ZOMBIE_DRK  = (50, 100, 40)
BLOOD       = (140, 10, 10)
BULLET_CLR  = (255, 230, 100)
WHITE       = (240, 240, 240)
GRAY        = (120, 120, 120)
DARK_GRAY   = (40, 40, 40)
UI_GREEN    = (60, 200, 80)
UI_RED      = (220, 50, 50)
UI_YELLOW   = (240, 200, 40)
FLASH_CLR   = (255, 255, 200)
AMMO_CLR    = (200, 160, 60)

# ── Fonts ─────────────────────────────────────────────────────────────────────
try:
    font_big   = pygame.font.SysFont("couriernew", 48, bold=True)
    font_med   = pygame.font.SysFont("couriernew", 26, bold=True)
    font_small = pygame.font.SysFont("couriernew", 18)
    font_tiny  = pygame.font.SysFont("couriernew", 14)
except:
    font_big   = pygame.font.SysFont(None, 48)
    font_med   = pygame.font.SysFont(None, 26)
    font_small = pygame.font.SysFont(None, 18)
    font_tiny  = pygame.font.SysFont(None, 14)

# ── Helpers ───────────────────────────────────────────────────────────────────
def dist(a, b):
    return math.hypot(a[0]-b[0], a[1]-b[1])

def norm(dx, dy):
    d = math.hypot(dx, dy)
    return (dx/d, dy/d) if d else (0, 0)

def lerp_color(c1, c2, t):
    return tuple(int(c1[i] + (c2[i]-c1[i])*t) for i in range(3))

# ── Background tile ───────────────────────────────────────────────────────────
def make_bg(seed=42):
    surf = pygame.Surface((W, H))
    surf.fill(BG)
    rng = random.Random(seed)
    for _ in range(1800):
        x, y = rng.randint(0, W), rng.randint(0, H)
        r = rng.randint(18, 60)
        c = rng.choice([GRASS_DARK, GRASS_MID, GREEN_DIM])
        pygame.draw.ellipse(surf, c, (x-r, y-r//2, r*2, r))
    # subtle grid lines
    for x in range(0, W, 60):
        pygame.draw.line(surf, (20, 35, 20), (x, 0), (x, H), 1)
    for y in range(0, H, 60):
        pygame.draw.line(surf, (20, 35, 20), (0, y), (W, y), 1)
    return surf

BG_SURF = make_bg()

# ── Particle system ───────────────────────────────────────────────────────────
class Particle:
    __slots__ = ("x","y","vx","vy","life","max_life","color","size")
    def __init__(self, x, y, vx, vy, life, color, size=3):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = self.max_life = life
        self.color = color
        self.size = size

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += 40 * dt  # gravity
        self.life -= dt
        return self.life > 0

    def draw(self, surf):
        t = self.life / self.max_life
        alpha = int(255 * t)
        s = max(1, int(self.size * t))
        c = lerp_color((20, 20, 20), self.color, t)
        pygame.draw.circle(surf, c, (int(self.x), int(self.y)), s)

particles = []

def spawn_blood(x, y, n=8):
    for _ in range(n):
        a = random.uniform(0, math.tau)
        sp = random.uniform(30, 120)
        particles.append(Particle(x, y, math.cos(a)*sp, math.sin(a)*sp,
                                  random.uniform(0.3, 0.8), BLOOD, random.randint(2,5)))

def spawn_muzzle(x, y, angle, n=5):
    for _ in range(n):
        a = angle + random.uniform(-0.3, 0.3)
        sp = random.uniform(80, 200)
        particles.append(Particle(x, y, math.cos(a)*sp, math.sin(a)*sp,
                                  random.uniform(0.1, 0.25), FLASH_CLR, random.randint(2,4)))

# ── Bullet ────────────────────────────────────────────────────────────────────
class Bullet:
    SPEED = 520
    DAMAGE = 34
    def __init__(self, x, y, angle):
        self.x, self.y = x, y
        self.vx = math.cos(angle) * self.SPEED
        self.vy = math.sin(angle) * self.SPEED
        self.alive = True
        self.trail = []

    def update(self, dt):
        self.trail.append((self.x, self.y))
        if len(self.trail) > 6:
            self.trail.pop(0)
        self.x += self.vx * dt
        self.y += self.vy * dt
        if not (0 < self.x < W and 0 < self.y < H):
            self.alive = False

    def draw(self, surf):
        for i, (tx, ty) in enumerate(self.trail):
            t = i / len(self.trail)
            r = max(1, int(3 * t))
            c = lerp_color(DARK_GRAY, BULLET_CLR, t)
            pygame.draw.circle(surf, c, (int(tx), int(ty)), r)
        pygame.draw.circle(surf, BULLET_CLR, (int(self.x), int(self.y)), 3)

# ── Zombie ────────────────────────────────────────────────────────────────────
class Zombie:
    BASE_SPEED = 55
    MAX_HP = 100
    RADIUS = 16
    ATTACK_RANGE = 24
    ATTACK_DMG = 12
    ATTACK_CD = 1.0

    def __init__(self, x, y, wave):
        self.x, self.y = float(x), float(y)
        bonus = 1 + (wave - 1) * 0.15
        self.speed = self.BASE_SPEED * bonus * random.uniform(0.8, 1.3)
        self.hp = self.MAX_HP * bonus
        self.max_hp = self.hp
        self.alive = True
        self.attack_timer = random.uniform(0, self.ATTACK_CD)
        self.wobble = random.uniform(0, math.tau)
        self.color = random.choice([ZOMBIE_GRN, ZOMBIE_DRK, (90, 130, 50)])
        self.flash_timer = 0

    def update(self, dt, player):
        self.wobble += dt * 3
        self.attack_timer -= dt
        self.flash_timer = max(0, self.flash_timer - dt)
        dx, dy = player.x - self.x, player.y - self.y
        d = math.hypot(dx, dy)
        if d > 1:
            nx, ny = dx/d, dy/d
            self.x += nx * self.speed * dt
            self.y += ny * self.speed * dt
        if d < self.ATTACK_RANGE + player.RADIUS:
            if self.attack_timer <= 0:
                player.take_damage(self.ATTACK_DMG)
                self.attack_timer = self.ATTACK_CD

    def take_damage(self, dmg):
        self.hp -= dmg
        self.flash_timer = 0.12
        spawn_blood(self.x, self.y, 5)
        if self.hp <= 0:
            self.alive = False
            spawn_blood(self.x, self.y, 16)
            return True
        return False

    def draw(self, surf):
        wobble_x = math.sin(self.wobble) * 2
        cx, cy = int(self.x + wobble_x), int(self.y)
        r = self.RADIUS
        col = WHITE if self.flash_timer > 0 else self.color
        # Body
        pygame.draw.ellipse(surf, col, (cx-r, cy-r+4, r*2, r*2-4))
        # Head
        hcol = lerp_color(col, (200, 180, 140), 0.5)
        pygame.draw.circle(surf, hcol, (cx, cy - r + 4), r - 4)
        # Eyes
        eo = 4
        pygame.draw.circle(surf, RED_BRIGHT, (cx - eo, cy - r + 2), 3)
        pygame.draw.circle(surf, RED_BRIGHT, (cx + eo, cy - r + 2), 3)
        pygame.draw.circle(surf, (10,0,0), (cx - eo, cy - r + 2), 1)
        pygame.draw.circle(surf, (10,0,0), (cx + eo, cy - r + 2), 1)
        # HP bar
        bw = 30
        bx, by = cx - bw//2, cy - r - 10
        pygame.draw.rect(surf, DARK_GRAY, (bx-1, by-1, bw+2, 7))
        ratio = max(0, self.hp / self.max_hp)
        bar_col = lerp_color(UI_RED, UI_GREEN, ratio)
        pygame.draw.rect(surf, bar_col, (bx, by, int(bw * ratio), 5))

# ── Ammo drop ─────────────────────────────────────────────────────────────────
class AmmoDrop:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.alive = True
        self.bob = random.uniform(0, math.tau)

    def update(self, dt, player):
        self.bob += dt * 4
        if dist((self.x, self.y), (player.x, player.y)) < 25:
            player.ammo = min(player.MAX_AMMO, player.ammo + 15)
            self.alive = False

    def draw(self, surf):
        cy = int(self.y + math.sin(self.bob) * 4)
        pygame.draw.rect(surf, AMMO_CLR, (int(self.x)-10, cy-6, 20, 12), border_radius=3)
        pygame.draw.rect(surf, WHITE, (int(self.x)-10, cy-6, 20, 12), 1, border_radius=3)
        t = font_tiny.render("AMMO", True, WHITE)
        surf.blit(t, (int(self.x) - t.get_width()//2, cy - 20))

# ── Health drop ────────────────────────────────────────────────────────────────
class HealthDrop:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.alive = True
        self.bob = random.uniform(0, math.tau)

    def update(self, dt, player):
        self.bob += dt * 3
        if dist((self.x, self.y), (player.x, player.y)) < 25:
            player.hp = min(player.MAX_HP, player.hp + 30)
            self.alive = False

    def draw(self, surf):
        cy = int(self.y + math.sin(self.bob) * 4)
        cx = int(self.x)
        pygame.draw.rect(surf, UI_RED, (cx-5, cy-12, 10, 24), border_radius=2)
        pygame.draw.rect(surf, UI_RED, (cx-12, cy-5, 24, 10), border_radius=2)
        t = font_tiny.render("+HP", True, WHITE)
        surf.blit(t, (cx - t.get_width()//2, cy - 24))

# ── Player ────────────────────────────────────────────────────────────────────
class Player:
    SPEED = 180
    MAX_HP = 100
    MAX_AMMO = 60
    FIRE_RATE = 0.22
    RELOAD_TIME = 1.6
    RADIUS = 14
    IFRAMES = 0.35

    def __init__(self):
        self.x = W / 2
        self.y = H / 2
        self.hp = self.MAX_HP
        self.ammo = self.MAX_AMMO
        self.fire_timer = 0
        self.reload_timer = 0
        self.reloading = False
        self.alive = True
        self.angle = 0
        self.inv_timer = 0
        self.score = 0
        self.kills = 0
        self.blink = 0

    def take_damage(self, dmg):
        if self.inv_timer > 0:
            return
        self.hp -= dmg
        self.inv_timer = self.IFRAMES
        self.blink = 0.3
        if self.hp <= 0:
            self.alive = False

    def reload(self):
        if not self.reloading and self.ammo < self.MAX_AMMO:
            self.reloading = True
            self.reload_timer = self.RELOAD_TIME

    def update(self, dt, keys, mx, my, bullets):
        self.inv_timer = max(0, self.inv_timer - dt)
        self.blink = max(0, self.blink - dt)
        self.fire_timer = max(0, self.fire_timer - dt)

        # Movement
        dx = dy = 0
        if keys[pygame.K_w] or keys[pygame.K_UP]:    dy -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:  dy += 1
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:  dx -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]: dx += 1
        if dx or dy:
            nx, ny = norm(dx, dy)
            self.x = max(self.RADIUS, min(W - self.RADIUS, self.x + nx * self.SPEED * dt))
            self.y = max(self.RADIUS, min(H - self.RADIUS, self.y + ny * self.SPEED * dt))

        # Aim
        self.angle = math.atan2(my - self.y, mx - self.x)

        # Reload
        if self.reloading:
            self.reload_timer -= dt
            if self.reload_timer <= 0:
                self.ammo = self.MAX_AMMO
                self.reloading = False

        if keys[pygame.K_r] and not self.reloading:
            self.reload()

    def shoot(self, mx, my, bullets):
        if self.reloading or self.fire_timer > 0:
            return False
        if self.ammo <= 0:
            self.reload()
            return False
        self.ammo -= 1
        angle = math.atan2(my - self.y, mx - self.x)
        angle += random.uniform(-0.04, 0.04)
        bullets.append(Bullet(self.x, self.y, angle))
        spawn_muzzle(self.x + math.cos(angle)*20, self.y + math.sin(angle)*20, angle)
        self.fire_timer = self.FIRE_RATE
        return True

    def draw(self, surf):
        visible = not (self.blink > 0 and int(self.blink * 12) % 2 == 0)
        if not visible:
            return
        cx, cy = int(self.x), int(self.y)
        r = self.RADIUS
        # Shadow
        pygame.draw.ellipse(surf, (0,0,0,80), (cx-r, cy+r-4, r*2, 8))
        # Body
        pygame.draw.circle(surf, (60, 100, 160), (cx, cy), r)
        pygame.draw.circle(surf, (80, 130, 200), (cx, cy), r-3)
        # Arm / gun direction
        gx = cx + int(math.cos(self.angle) * (r + 8))
        gy = cy + int(math.sin(self.angle) * (r + 8))
        pygame.draw.line(surf, (180, 180, 180), (cx, cy), (gx, gy), 4)
        pygame.draw.circle(surf, BULLET_CLR, (gx, gy), 4)
        # Face dot
        fx = cx + int(math.cos(self.angle) * 8)
        fy = cy + int(math.sin(self.angle) * 8)
        pygame.draw.circle(surf, WHITE, (fx, fy), 3)

# ── HUD ───────────────────────────────────────────────────────────────────────
def draw_hud(surf, player, wave, zombies_left, next_wave_t):
    # HP bar
    bar_w = 180
    pygame.draw.rect(surf, DARK_GRAY, (14, 14, bar_w+2, 18))
    hp_ratio = max(0, player.hp / player.MAX_HP)
    hcol = lerp_color(UI_RED, UI_GREEN, hp_ratio)
    pygame.draw.rect(surf, hcol, (15, 15, int(bar_w * hp_ratio), 16))
    pygame.draw.rect(surf, WHITE, (14, 14, bar_w+2, 18), 1)
    hp_t = font_small.render(f"HP  {int(player.hp)}/{player.MAX_HP}", True, WHITE)
    surf.blit(hp_t, (16, 13))

    # Ammo
    ammo_txt = "RELOADING..." if player.reloading else f"AMMO  {player.ammo}/{player.MAX_AMMO}"
    at = font_small.render(ammo_txt, True, AMMO_CLR if not player.reloading else UI_YELLOW)
    surf.blit(at, (15, 38))

    # Score / kills
    sc = font_small.render(f"SCORE  {player.score}   KILLS  {player.kills}", True, UI_GREEN)
    surf.blit(sc, (15, 58))

    # Wave badge
    wt = font_med.render(f"WAVE {wave}", True, UI_YELLOW)
    surf.blit(wt, (W//2 - wt.get_width()//2, 12))

    # Zombie counter
    if zombies_left > 0:
        zt = font_small.render(f"{zombies_left} ZOMBIES REMAIN", True, RED_BRIGHT)
        surf.blit(zt, (W//2 - zt.get_width()//2, 40))
    else:
        nt = font_small.render(f"NEXT WAVE IN  {next_wave_t:.1f}s", True, UI_GREEN)
        surf.blit(nt, (W//2 - nt.get_width()//2, 40))

    # Controls hint (top right)
    hints = ["WASD: move", "MOUSE: aim", "LMB: shoot", "R: reload"]
    for i, h in enumerate(hints):
        ht = font_tiny.render(h, True, GRAY)
        surf.blit(ht, (W - ht.get_width() - 12, 12 + i * 16))

# ── Screen overlays ────────────────────────────────────────────────────────────
def draw_menu(surf):
    surf.blit(BG_SURF, (0, 0))
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 160))
    surf.blit(overlay, (0, 0))

    # Title
    t1 = font_big.render("☣  DEAD ZONE", True, RED_BRIGHT)
    surf.blit(t1, (W//2 - t1.get_width()//2, 160))
    t2 = font_med.render("SURVIVE THE HORDE", True, ZOMBIE_GRN)
    surf.blit(t2, (W//2 - t2.get_width()//2, 220))

    lines = [
        "WASD / ARROWS — Move",
        "Mouse — Aim",
        "Left Click — Shoot",
        "R — Reload",
        "",
        "Press  SPACE  or  ENTER  to begin",
    ]
    for i, line in enumerate(lines):
        col = WHITE if line else WHITE
        t = font_small.render(line, True, col)
        surf.blit(t, (W//2 - t.get_width()//2, 300 + i * 32))

def draw_gameover(surf, score, kills, wave):
    surf.blit(BG_SURF, (0, 0))
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    overlay.fill((80, 0, 0, 180))
    surf.blit(overlay, (0, 0))

    t1 = font_big.render("YOU DIED", True, RED_BRIGHT)
    surf.blit(t1, (W//2 - t1.get_width()//2, 150))

    stats = [
        f"Wave Reached:  {wave}",
        f"Zombies Killed: {kills}",
        f"Final Score:    {score}",
    ]
    for i, s in enumerate(stats):
        t = font_med.render(s, True, WHITE)
        surf.blit(t, (W//2 - t.get_width()//2, 260 + i * 42))

    restart = font_med.render("Press  SPACE  to play again", True, UI_YELLOW)
    surf.blit(restart, (W//2 - restart.get_width()//2, 430))

# ── Wave manager ──────────────────────────────────────────────────────────────
def spawn_wave(wave, player):
    count = 6 + wave * 3
    zombies = []
    for _ in range(count):
        # Spawn at edges
        edge = random.randint(0, 3)
        if edge == 0:   x, y = random.randint(0, W), -30
        elif edge == 1: x, y = random.randint(0, W), H + 30
        elif edge == 2: x, y = -30, random.randint(0, H)
        else:           x, y = W + 30, random.randint(0, H)
        zombies.append(Zombie(x, y, wave))
    return zombies

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    state = "menu"   # menu | play | gameover
    player = None
    bullets, zombies, drops_ammo, drops_hp = [], [], [], []
    wave = 0
    between_wave_timer = 0
    BETWEEN_WAVE_DELAY = 4.0
    score = 0
    kills = 0

    while True:
        dt = min(clock.tick(60) / 1000, 0.05)
        mx, my = pygame.mouse.get_pos()
        keys = pygame.key.get_pressed()

        # ── Events ────────────────────────────────────────────────────────────
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if ev.type == pygame.KEYDOWN:
                if state == "menu" and ev.key in (pygame.K_SPACE, pygame.K_RETURN):
                    state = "play"
                    player = Player()
                    bullets, zombies, drops_ammo, drops_hp = [], [], [], []
                    wave = 0
                    between_wave_timer = 0
                    particles.clear()
                    score = 0; kills = 0
                if state == "gameover" and ev.key == pygame.K_SPACE:
                    state = "menu"

        # ── Menu ──────────────────────────────────────────────────────────────
        if state == "menu":
            draw_menu(screen)
            pygame.display.flip()
            continue

        # ── Game Over ─────────────────────────────────────────────────────────
        if state == "gameover":
            draw_gameover(screen, score, kills, wave)
            pygame.display.flip()
            continue

        # ── Play ──────────────────────────────────────────────────────────────
        # Wave spawning
        if not zombies:
            between_wave_timer -= dt
            if between_wave_timer <= 0:
                wave += 1
                zombies = spawn_wave(wave, player)
                between_wave_timer = BETWEEN_WAVE_DELAY

        # Player update
        player.update(dt, keys, mx, my, bullets)
        if pygame.mouse.get_pressed()[0]:
            player.shoot(mx, my, bullets)

        # Bullets
        for b in bullets: b.update(dt)
        bullets = [b for b in bullets if b.alive]

        # Zombies
        for z in zombies:
            z.update(dt, player)
        # Bullet vs zombie
        for b in bullets:
            for z in zombies:
                if b.alive and z.alive and dist((b.x, b.y), (z.x, z.y)) < z.RADIUS + 4:
                    died = z.take_damage(Bullet.DAMAGE)
                    b.alive = False
                    if died:
                        kills += 1
                        score += 10 * wave
                        # Random drops
                        if random.random() < 0.18:
                            drops_ammo.append(AmmoDrop(z.x, z.y))
                        if random.random() < 0.12:
                            drops_hp.append(HealthDrop(z.x, z.y))
        zombies = [z for z in zombies if z.alive]

        # Drops
        for d in drops_ammo: d.update(dt, player)
        for d in drops_hp:   d.update(dt, player)
        drops_ammo = [d for d in drops_ammo if d.alive]
        drops_hp   = [d for d in drops_hp   if d.alive]

        # Particles
        particles[:] = [p for p in particles if p.update(dt)]

        # Check death
        if not player.alive:
            state = "gameover"

        # ── Draw ──────────────────────────────────────────────────────────────
        screen.blit(BG_SURF, (0, 0))

        for d in drops_ammo: d.draw(screen)
        for d in drops_hp:   d.draw(screen)
        for p in particles:  p.draw(screen)
        for z in zombies:    z.draw(screen)
        for b in bullets:    b.draw(screen)
        player.draw(screen)

        draw_hud(screen, player, wave, len(zombies),
                 max(0, between_wave_timer))

        # Vignette
        vig = pygame.Surface((W, H), pygame.SRCALPHA)
        for radius in range(400, 0, -40):
            alpha = int(80 * (1 - radius / 400))
            pygame.draw.ellipse(vig, (0, 0, 0, alpha),
                                (W//2 - radius, H//2 - radius//2 - 40,
                                 radius*2, radius + 80))
        screen.blit(vig, (0, 0))

        pygame.display.flip()

if __name__ == "__main__":
    main()
