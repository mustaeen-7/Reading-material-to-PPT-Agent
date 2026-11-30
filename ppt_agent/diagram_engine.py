"""Deterministic geometry for native technical diagrams.

The language model only chooses scenario values; everything drawn is computed here, so diagrams
are technically consistent: occupancy-grid cell states come from ray casting, beam end points from
the frame transform, drift from distance * sin(heading error).

Conventions (REP 103, as in the reading): x forward, y left, angles counter-clockwise positive,
heading 0 = facing +x. Grid row 0 is the bottom row.
"""
from __future__ import annotations

from math import cos, floor, radians, sin

UNKNOWN, FREE, OCCUPIED = -1, 0, 100


def _wall_cells(walls) -> set[tuple[int, int]]:
    cells = set()
    for w in walls:
        for c in range(min(w.col0, w.col1), max(w.col0, w.col1) + 1):
            for r in range(min(w.row0, w.row1), max(w.row0, w.row1) + 1):
                cells.add((c, r))
    return cells


def raycast(spec) -> dict:
    cols, rows = spec.cols, spec.rows
    walls = _wall_cells(spec.walls)
    cells = [[UNKNOWN] * cols for _ in range(rows)]
    ox, oy = spec.robot_col + 0.5, spec.robot_row + 0.5
    cells[spec.robot_row][spec.robot_col] = FREE
    beams = []
    step = 0.02
    for a in spec.beam_angles_deg:
        th = radians(spec.heading_deg + a)
        dx, dy = cos(th), sin(th)
        t, hit, end = 0.0, False, None
        while t <= spec.max_range_cells:
            x, y = ox + dx * t, oy + dy * t
            c, r = floor(x), floor(y)
            if not (0 <= c < cols and 0 <= r < rows):
                end = (x, y)
                break
            if (c, r) in walls:
                cells[r][c] = OCCUPIED
                hit, end = True, (x, y)
                break
            if cells[r][c] != OCCUPIED:
                cells[r][c] = FREE
            t += step
        if end is None:
            end = (ox + dx * spec.max_range_cells, oy + dy * spec.max_range_cells)
        beams.append({"angle_deg": a, "x0": ox, "y0": oy, "x1": round(end[0], 3), "y1": round(end[1], 3), "hit": hit})
    # for the 'behind_wall' emphasis: the cell just beyond each hit stays unknown
    behind = []
    for b in beams:
        if b["hit"]:
            th = radians(spec.heading_deg + b["angle_deg"])
            x, y = b["x1"] + cos(th) * 1.0, b["y1"] + sin(th) * 1.0
            c, r = floor(x), floor(y)
            if 0 <= c < cols and 0 <= r < rows and cells[r][c] == UNKNOWN:
                behind.append([c, r])
    counts = {"unknown": sum(row.count(UNKNOWN) for row in cells), "free": sum(row.count(FREE) for row in cells),
              "occupied": sum(row.count(OCCUPIED) for row in cells)}
    return {"cols": cols, "rows": rows, "cells": cells, "walls": sorted([list(w) for w in walls]),
            "robot": {"x": ox, "y": oy, "heading_deg": spec.heading_deg}, "beams": beams,
            "behind": behind, "counts": counts}


def compute_grid(spec) -> dict:
    after = raycast(spec)
    out = {"kind": "occupancy_grid", "mode": spec.mode, "emphasis": spec.emphasis, "after": after,
           "obstacle_label": getattr(spec, "obstacle_label", None),
           "illustrative": True}
    if spec.mode == "before_after":
        before = {**after, "cells": [[UNKNOWN] * spec.cols for _ in range(spec.rows)], "beams": [], "behind": []}
        before["cells"][spec.robot_row][spec.robot_col] = FREE
        out["before"] = before
    return out


def compute_beam(spec) -> dict:
    a, h = radians(spec.angle_deg), radians(spec.heading_deg)
    sx, sy = spec.distance_m * cos(a), spec.distance_m * sin(a)        # sensor frame
    bx, by = sx + spec.sensor_offset_x, sy                              # robot (base) frame
    mx = spec.robot_x + bx * cos(h) - by * sin(h)                       # map frame
    my = spec.robot_y + bx * sin(h) + by * cos(h)
    simple = abs(spec.heading_deg) < 1e-9 and abs(spec.sensor_offset_x) < 1e-9
    return {"kind": "beam_geometry", "distance_m": spec.distance_m, "angle_deg": spec.angle_deg,
            "robot": [spec.robot_x, spec.robot_y], "heading_deg": spec.heading_deg, "sensor_offset_x": spec.sensor_offset_x,
            "sensor_point": [round(sx, 2), round(sy, 2)], "robot_point": [round(bx, 2), round(by, 2)],
            "map_point": [round(mx, 2), round(my, 2)], "simple_addition_valid": simple,
            "assumptions": _beam_assumptions(spec, simple)}


def _beam_assumptions(spec, simple: bool) -> str:
    """The conditions the on-slide calculation relies on, stated from the computed values (never model text)."""
    conv = "x forward, y left, angles counter-clockwise (metres)"
    if simple:
        return f"Assumes: sensor at robot centre · heading {spec.heading_deg:g}° · sensor axes aligned with map axes · {conv}"
    return (f"Assumes: sensor {spec.sensor_offset_x:g} m ahead of robot centre · heading {spec.heading_deg:g}° "
            f"(rotate before adding) · {conv}")


def compute_drift(spec) -> dict:
    lateral = spec.distance_m * sin(radians(spec.heading_error_deg))
    return {"kind": "drift", "distance_m": spec.distance_m, "heading_error_deg": spec.heading_error_deg,
            "lateral_error_m": round(lateral, 2), "show_loop_closure": spec.show_loop_closure,
            "visual_angle_deg": max(spec.heading_error_deg, 9.0)}


def compute_pose_effect(spec) -> dict:
    """The same straight-ahead reading placed from different poses: hit = position + d * (cos θ, sin θ)."""
    cases = []
    for p in spec.poses:
        th = radians(p.theta_deg)
        hx, hy = p.x + spec.distance_m * cos(th), p.y + spec.distance_m * sin(th)
        cases.append({"label": p.label, "x": p.x, "y": p.y, "theta_deg": p.theta_deg,
                      "theta_rad": round(th, 2), "hit": [round(hx, 2), round(hy, 2)]})
    return {"kind": "pose_effect", "distance_m": spec.distance_m, "cases": cases}


def compute_chain(spec) -> dict:
    return {"kind": "frame_chain", "links": [l.model_dump() for l in spec.links]}


def compute(content) -> dict | None:
    kind = getattr(content, "diagram_kind", None)
    if kind == "occupancy_grid" and content.grid:
        return compute_grid(content.grid)
    if kind == "beam_geometry" and content.beam:
        return compute_beam(content.beam)
    if kind == "drift" and content.drift:
        return compute_drift(content.drift)
    if kind == "frame_chain" and content.chain:
        return compute_chain(content.chain)
    if kind == "loop_closure":
        return {"kind": "loop_closure"}
    if kind == "pose_effect" and content.pose_effect:
        return compute_pose_effect(content.pose_effect)
    return None
