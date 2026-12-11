import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
import main as M

app = QApplication([])

def obs_of(kind, x, alt=0):
    s = M.SPRITES[kind]
    return {"kind": kind, "x": float(x), "alt": int(alt), "w": len(s[0]), "h": len(s)}

def survive(kind, alt, action, d, score, jump_v):
    g = M.GameWidget(); g.resize(1000, 560); g.sync_grid()
    g.state = M.STATE_RUNNING; g.score = score
    g.obstacles = [obs_of(kind, M.DINO_COL + d, alt)]
    g.spawn_wait = 10 ** 9
    if action in ("tap", "hold"):
        g.vy = -jump_v * M.PHYS_SCALE
        g._jump_held = (action == "hold")
    elif action == "duck":
        g.ducking = True
    for _ in range(600):
        g._step()
        if g.state != M.STATE_RUNNING:
            g.deleteLater(); return False
        if not g.obstacles or all(float(o["x"]) + int(o["w"]) < M.DINO_COL - 3 for o in g.obstacles):
            g.deleteLater(); return True
    g.deleteLater(); return True

def window(kind, alt, action, score, jump_v):
    alive, d = [], 0.5
    while d <= 40.0:
        if survive(kind, alt, action, d, score, jump_v): alive.append(d)
        d += 0.5
    if not alive: return None
    return (alive[0], alive[-1])

def speed(score):
    return min(M.MAX_SPEED, M.BASE_SPEED + score * M.SPEED_PER_POINT)

def report(tag, cactus_heights, jump_v):
    saved = {k: M.SPRITES[k] for k in ("cactus_small", "cactus_med", "cactus_group")}
    for k, rows in cactus_heights.items():
        M.SPRITES[k] = rows
    print(f"\n=== {tag}  (JUMP={jump_v}, 峰值 {jump_v**2*M.PHYS_SCALE/(2*M.GRAVITY):.2f} 格) ===")
    for kind in ("cactus_small", "cactus_med", "cactus_group"):
        s = M.SPRITES[kind]
        for action in ("tap", "hold"):
            w = window(kind, 0, action, 0.0, jump_v)
            sp = speed(0.0)
            if w:
                frames = (w[1] - w[0]) / sp
                print(f"  {kind:13s} h={len(s):2d} w={len(s[0]):2d} {action:4s} 可过区间 {w[0]:4.1f}~{w[1]:4.1f} 格  窗口≈{frames:5.1f} 帧")
            else:
                print(f"  {kind:13s} h={len(s):2d} w={len(s[0]):2d} {action:4s} 【无解】")
    for k, v in saved.items(): M.SPRITES[k] = v

base = {k: M.SPRITES[k] for k in ("cactus_small", "cactus_med", "cactus_group")}
g7 = list(base["cactus_group"])[1:]          # 去掉最上面一行 → 7 行
g6 = list(base["cactus_group"])[2:]          # 6 行
m6 = list(base["cactus_med"])[1:]

report("A 现状", base, M.JUMP_VELOCITY)
report("B 只提高跳跃 14.5", base, 14.5)
report("C 只把高仙人掌降到 7 行", {**base, "cactus_group": g7}, M.JUMP_VELOCITY)
report("D 高降到7行 + 跳跃14.5", {**base, "cactus_group": g7}, 14.5)
report("E 高6/中6 + 跳跃14.0", {**base, "cactus_group": g6, "cactus_med": m6}, 14.0)
