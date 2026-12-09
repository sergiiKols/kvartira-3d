#!/usr/bin/env python3
"""Расстановка мебели по комнатам-прямоугольникам с проверкой проходов.

Вход: JSON комнат (метры). Выход: layout.json для просмотра в браузере.
Принцип из bazis-mebel: если не помещается — отказ с причиной, а не догадка.
Не решено: комнаты несвязны (двери между ними не стыкуются), только прямоугольники.
"""
import argparse, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STEP = 0.1  # шаг сетки проходимости, м


def load_rules(path=None):
    path = path or os.path.join(HERE, "..", "pravila", "mebel.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rect_hit(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def inside(r, room):
    e = 1e-9
    return (r[0] >= room["x"] - e and r[1] >= room["y"] - e and
            r[2] <= room["x"] + room["w"] + e and r[3] <= room["y"] + room["d"] + e)


def wall_len(room, wall):
    return room["w"] if wall in "NS" else room["d"]


def footprint(room, wall, off, w, d):
    """(прямоугольник предмета, нормаль фронта, поворот°). Спиной к стене."""
    x0, y0, x1, y1 = room["x"], room["y"], room["x"] + room["w"], room["y"] + room["d"]
    if wall == "N":
        return (x0 + off, y0, x0 + off + w, y0 + d), (0, 1), 0
    if wall == "S":
        return (x0 + off, y1 - d, x0 + off + w, y1), (0, -1), 180
    if wall == "W":
        return (x0, y0 + off, x0 + d, y0 + off + w), (1, 0), 90
    return (x1 - d, y0 + off, x1, y0 + off + w), (-1, 0), 270


def zone_front(r, n, depth):
    if n == (0, 1):
        return (r[0], r[3], r[2], r[3] + depth)
    if n == (0, -1):
        return (r[0], r[1] - depth, r[2], r[1])
    if n == (1, 0):
        return (r[2], r[1], r[2] + depth, r[3])
    return (r[0] - depth, r[1], r[0], r[3])


def opening_span(room, op):
    """Отрезок проёма вдоль стены в абсолютных координатах (a, b)."""
    L = wall_len(room, op["wall"])
    c = op["pos"] * L
    a, b = max(0.0, c - op["width"] / 2), min(L, c + op["width"] / 2)
    base = room["x"] if op["wall"] in "NS" else room["y"]
    return base + a, base + b


def door_zone(room, door, depth):
    a, b = opening_span(room, door)
    w = door["wall"]
    x0, y0, x1, y1 = room["x"], room["y"], room["x"] + room["w"], room["y"] + room["d"]
    if w == "N": return (a, y0, b, y0 + depth)
    if w == "S": return (a, y1 - depth, b, y1)
    if w == "W": return (x0, a, x0 + depth, b)
    return (x1 - depth, a, x1, b)


def window_blocked(room, win, r, wall_of_item, h, rules):
    """Высокий предмет у стены с окном, перекрывающий проём."""
    if h <= rules["oknо_visota"][0] or win["wall"] != wall_of_item:
        return False
    a, b = opening_span(room, win)
    ra, rb = (r[0], r[2]) if win["wall"] in "NS" else (r[1], r[3])
    return ra < b and a < rb


def build_grid(room, rects, radius_cells):
    nx, ny = round(room["w"] / STEP), round(room["d"] / STEP)
    free = [[True] * nx for _ in range(ny)]
    for j in range(ny):
        for i in range(nx):
            cx, cy = room["x"] + (i + .5) * STEP, room["y"] + (j + .5) * STEP
            for r in rects:
                if r[0] <= cx <= r[2] and r[1] <= cy <= r[3]:
                    free[j][i] = False
                    break
    ok = [[False] * nx for _ in range(ny)]
    offs = [(di, dj) for di in range(-radius_cells, radius_cells + 1)
            for dj in range(-radius_cells, radius_cells + 1)
            if di * di + dj * dj <= radius_cells ** 2]
    for j in range(ny):
        for i in range(nx):
            ok[j][i] = all(0 <= i + di < nx and 0 <= j + dj < ny and free[j + dj][i + di]
                           for di, dj in offs)
    return ok, nx, ny


def cell_of(room, x, y, nx, ny):
    i, j = int((x - room["x"]) / STEP), int((y - room["y"]) / STEP)
    return min(max(i, 0), nx - 1), min(max(j, 0), ny - 1)


def reachable(ok, nx, ny, start):
    if not ok[start[1]][start[0]]:
        return set()
    seen, st = {start}, [start]
    while st:
        i, j = st.pop()
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = i + di, j + dj
            if 0 <= a < nx and 0 <= b < ny and ok[b][a] and (a, b) not in seen:
                seen.add((a, b)); st.append((a, b))
    return seen


def passages_ok(room, placed, rules):
    """Каждый предмет доступен спереди и достижим от двери при проходе ≥ min_prohod."""
    rc = int(round(rules["min_prohod"] / 2 / STEP))
    rects = [p["rect"] for p in placed]
    ok, nx, ny = build_grid(room, rects, rc)
    if not room.get("doors"):
        return True, ""
    starts = []
    for d in room["doors"]:
        z = door_zone(room, d, 0.8)
        starts.append(cell_of(room, (z[0] + z[2]) / 2, (z[1] + z[3]) / 2, nx, ny))
    reach = set()
    for s in starts:
        reach |= reachable(ok, nx, ny, s)
    if not reach:
        return False, "вход заблокирован: проход от двери уже %.2f м" % rules["min_prohod"]
    for p in placed:
        n = p["normal"]
        r = p["rect"]
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        px = cx + n[0] * (p["d_or_w_half"] + 0.35)
        py = cy + n[1] * (p["d_or_w_half"] + 0.35)
        if cell_of(room, px, py, nx, ny) not in reach:
            return False, "«%s» недоступен: нет прохода ≥ %.2f м" % (p["name"], rules["min_prohod"])
    return True, ""


def place_room(room, rules):
    kinds = rules["komnaty"].get(room["type"], [])
    placed, warns = [], []
    dz = rules["dver_zona"]
    zones = [door_zone(room, d, dz) for d in room.get("doors", [])]
    for kind in kinds:
        spec = rules["predmety"][kind]
        done = False
        for wall in ("N", "S", "W", "E"):
            L = wall_len(room, wall)
            if spec["w"] > L + 1e-9:
                continue
            steps = int(round((L - spec["w"]) / STEP))
            for k in range(steps + 1):
                off = k * STEP
                r, n, rot = footprint(room, wall, off, spec["w"], spec["d"])
                if not inside(r, room):
                    continue
                if any(rect_hit(r, p["rect"]) or rect_hit(r, p["front_zone"]) for p in placed):
                    continue
                fz = zone_front(r, n, spec["front"])
                if any(rect_hit(fz, p["rect"]) for p in placed):
                    continue
                if any(rect_hit(r, z) for z in zones):
                    continue
                if any(window_blocked(room, w, r, wall, spec["h"], rules) for w in room.get("windows", [])):
                    continue
                cand = {"kind": kind, "name": spec["name"], "rect": r, "front_zone": fz, "normal": n,
                        "d_or_w_half": (spec["d"] if n[0] == 0 else spec["d"]) / 2,
                        "rot": rot, "wall": wall, "h": spec["h"], "color": spec["color"]}
                ok, why = passages_ok(room, placed + [cand], rules)
                if not ok:
                    continue
                placed.append(cand); done = True
                break
            if done:
                break
        if not done:
            warns.append("не поместилось: «%s» в комнате %s (%s)" % (spec["name"], room["id"], room["type"]))
    return placed, warns


def run(plan, rules):
    out = {"name": plan.get("name", ""), "height": rules["vysota_sten"], "rooms": [], "warnings": []}
    for room in plan["rooms"]:
        placed, warns = place_room(room, rules)
        out["warnings"] += warns
        out["rooms"].append({
            "id": room["id"], "type": room["type"], "x": room["x"], "y": room["y"],
            "w": room["w"], "d": room["d"], "area_m2": round(room["w"] * room["d"], 2),
            "doors": room.get("doors", []), "windows": room.get("windows", []),
            "items": [{"kind": p["kind"], "name": p["name"],
                       "x": round(p["rect"][0], 3), "y": round(p["rect"][1], 3),
                       "w": round(p["rect"][2] - p["rect"][0], 3), "d": round(p["rect"][3] - p["rect"][1], 3),
                       "h": p["h"], "wall": p["wall"], "rot": p["rot"], "color": p["color"]} for p in placed]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("-o", "--out", default="viewer/layout.json")
    a = ap.parse_args()
    with open(a.plan, encoding="utf-8") as f:
        plan = json.load(f)
    res = run(plan, load_rules())
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    n = sum(len(r["items"]) for r in res["rooms"])
    print("предметов: %d, предупреждений: %d" % (n, len(res["warnings"])))
    for w in res["warnings"]:
        print(" !", w)


if __name__ == "__main__":
    main()
