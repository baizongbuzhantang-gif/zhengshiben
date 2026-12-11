import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
import main as M
app = QApplication([])

def obs_of(kind, x, alt=0):
    s = M.SPRITES[kind]
    return {"kind": kind, "x": float(x), "alt": int(alt), "w": len(s[0]), "h": len(s)}

def survive(kind, alt, action, d, score, jv):
    g = M.GameWidget(); g.resize(1000, 560); g.sync_grid()
    g.state = M.STATE_RUNNING; g.score = score
    g.obstacles = [obs_of(kind, M.DINO_COL + d, alt)]; g.spawn_wait = 10**9
    if action in ("tap","hold"):
        g.vy = -jv * M.PHYS_SCALE; g._jump_held = (action=="hold")
    elif action == "duck": g.ducking = True
    for _ in range(600):
        g._step()
        if g.state != M.STATE_RUNNING: g.deleteLater(); return False
        if not g.obstacles or all(float(o["x"])+int(o["w"]) < M.DINO_COL-3 for o in g.obstacles):
            g.deleteLater(); return True
    g.deleteLater(); return True

def win(kind, action, jv, score=0.0):
    a, d = [], 0.5
    while d <= 40.0:
        if survive(kind, 0, action, d, score, jv): a.append(d)
        d += 0.5
    if not a: return None
    sp = min(M.MAX_SPEED, M.BASE_SPEED + score*M.SPEED_PER_POINT)
    return (a[0], a[-1], (a[-1]-a[0])/sp)

def trial(tag, heights, jv):
    saved = {k: M.SPRITES[k] for k in ("cactus_small","cactus_med","cactus_group")}
    M.SPRITES.update(heights)
    peak = jv**2*M.PHYS_SCALE/(2*M.GRAVITY)
    air = 2*jv*M.PHYS_SCALE/(M.GRAVITY*M.PHYS_SCALE)
    print(f"\n=== {tag}  JUMP={jv} 峰值{peak:.1f}格 滞空{air:.0f}帧 ===")
    for k in ("cactus_small","cactus_med","cactus_group"):
        s = M.SPRITES[k]; r = win(k, "tap", jv)
        print(f"  {k:13s} h={len(s)} w={len(s[0])} 轻点 " + (f"{r[0]:.1f}~{r[1]:.1f}格 窗口{r[2]:.0f}帧" if r else "【无解】"))
    for k,v in saved.items(): M.SPRITES[k] = v

base = {k: M.SPRITES[k] for k in ("cactus_small","cactus_med","cactus_group")}
g7 = base["cactus_group"][1:]
g7w7 = [r[:7] for r in base["cactus_group"][1:]]      # 7行7列
g6w7 = [r[:7] for r in base["cactus_group"][2:]]      # 6行7列
m6 = base["cactus_med"][1:]

trial("F 跳跃15.5 原精灵", base, 15.5)
trial("G 跳跃16.0 原精灵", base, 16.0)
trial("H 跳跃15.5 高降7行", {**base, "cactus_group": g7}, 15.5)
trial("I 跳跃15.5 高降7行7列", {**base, "cactus_group": g7w7}, 15.5)
trial("J 跳跃15.5 中6高7(7列)", {**base, "cactus_group": g7w7, "cactus_med": m6}, 15.5)
trial("K 跳跃16.0 中6高7(7列)", {**base, "cactus_group": g7w7, "cactus_med": m6}, 16.0)
