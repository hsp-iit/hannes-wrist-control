"""Approximate re-run of Table I (s-IBVS vs pp-IBVS) without Unity.

20 wrist positions are sampled on an upper hemisphere centred on the 006 mustard
bottle (YCB-Video obj_000005, the model shipped in Python/assets), the forearm axis
pointing 15-35 deg away from the bottle, and random WPS/WFE angles with the bottle in view. Each start
is servoed with
  s-IBVS : FourPointsIBVS   (both joints through the IBVS law, Eq. 1)
  pp-IBVS: IBVSFEPropPS     (WFE through IBVS, WPS proportional to the horizontal offset)
from Python/libs/visual-servoing, on the Spatial2R chain, the mask coming from the
rendered ground-truth object (as in the paper's simulation).

Metrics
  convergence time: first iteration after which the centroid stays within tol_px
                    (run stopped once it stayed there for 50 iterations)
  natural: proxy for "normal to the palm points toward the object" - the net WPS
           rotation goes the inward way, i.e. the direction given by the side of the
           image centre where the object starts (|delta WPS| < 1 deg counts as natural).

Run from the Python/ folder:  python ../docker/table1_sim.py
"""
import argparse
import copy
import json
import os

import numpy as np
import yaml
from pytransform3d.transformations import transform_from

import wrist_sim as ws
from vservo.vservo import build_vservo


def sample_starts(robot, M_e2c, ren, n, radius, seed, min_err_px):
    rng = np.random.default_rng(seed)
    center = np.array([ws.IMG_W / 2.0, ws.IMG_H / 2.0])
    starts = []
    while len(starts) < n:
        az = rng.uniform(0, 2 * np.pi)
        el = np.arcsin(rng.uniform(np.sin(np.deg2rad(10)), np.sin(np.deg2rad(80))))
        p = radius * np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
        # forearm axis towards the bottle, tilted by 15-35 deg (if it pointed exactly at
        # the bottle, WPS would only spin the image about the bottle)
        d = -p / np.linalg.norm(p)
        a = np.cross(d, rng.normal(size=3))
        a /= np.linalg.norm(a)
        tilt = np.deg2rad(rng.uniform(15, 35))
        y_b = d * np.cos(tilt) + np.cross(a, d) * np.sin(tilt)
        x_b = np.cross(y_b, [0.0, 0.0, 1.0])
        x_b /= np.linalg.norm(x_b)
        z_b = np.cross(x_b, y_b)
        M_o2b = transform_from(np.column_stack([x_b, y_b, z_b]), p)
        M_b2o = np.linalg.inv(M_o2b)
        for _ in range(200):
            th = np.array([rng.uniform(-60, 60), rng.uniform(-40, 40)])
            scene = ws.WristScene(robot, M_e2c, M_b2o, th)
            _, mask = ws.mask_of(ren, scene.M_c2o())
            c = ws.centroid(mask)
            if c is None or mask.sum() < 500:
                continue
            vu = np.argwhere(mask)
            if vu[:, 0].min() == 0 or vu[:, 1].min() == 0 or vu[:, 0].max() == ws.IMG_H - 1 \
                    or vu[:, 1].max() == ws.IMG_W - 1:
                continue  # object must be fully in view
            if np.linalg.norm(c - center) < min_err_px:
                continue
            starts.append({"M_b2o": M_b2o, "theta0": th, "az_deg": float(np.rad2deg(az)),
                           "el_deg": float(np.rad2deg(el))})
            break
    return starts


def run(method_cfg, robot, M_e2c, ren, start, lmbdas, dt, max_iters, tol_px, hold=50):
    vs = build_vservo(method_cfg["name"], method_cfg["args"])
    scene = ws.WristScene(robot, M_e2c, start["M_b2o"], start["theta0"])
    center = np.array([ws.IMG_W / 2.0, ws.IMG_H / 2.0])
    errs, c0 = [], None
    for it in range(max_iters):
        rgb, mask = ws.mask_of(ren, scene.M_c2o())
        c = ws.centroid(mask)
        if c is None:
            return {"lost": True, "iters": len(errs)}
        if c0 is None:
            c0 = c
        errs.append(float(np.linalg.norm(c - center)))
        if it >= hold and max(errs[-hold:]) < tol_px:
            break  # stayed within tolerance for `hold` iterations
        theta_dot, _ = vs.step(mask, robot, M_e2c, scene.theta.copy(), lmbdas, rgb, False)
        scene.step(theta_dot, dt)
    conv = next((i for i in range(len(errs)) if max(errs[i:]) < tol_px), None)
    if conv is not None and len(errs) - conv < min(hold, max_iters - conv):
        conv = None  # not held long enough before max_iters
    d_ps = float(scene.theta[0] - start["theta0"][0])
    inward = 1.0 if c0[0] < ws.IMG_W // 2 else -1.0   # sign rule of IBVSFEPropPS.check_area
    natural = abs(d_ps) < 1.0 or np.sign(d_ps) == inward
    return {"lost": False, "converged_iter": conv, "final_err_px": errs[-1], "d_ps_deg": d_ps,
            "d_fe_deg": float(scene.theta[1] - start["theta0"][1]), "natural": bool(natural)}


def main(args):
    with open(args.vservo_config) as f:
        cfg = yaml.safe_load(f)
    robot, M_e2c = ws.build_chain(cfg)
    intr = ws.unity_intrinsics()
    ren = ws.make_renderer(args.obj_model_path, intr)
    base = copy.deepcopy(cfg["IBVSBase"])
    base["intr_matr"] = intr
    methods = {
        "s-IBVS": {"name": "FourPointsIBVS", "args": {**base, **cfg["FourPointsIBVS"]},
                   "lmbdas": np.array([args.lmbda_ps_sibvs, cfg["spatial2r"]["lmbda_fe"]])},
        "pp-IBVS": {"name": "IBVSFEPropPS", "args": {**base, **cfg["IBVSFEPropPS"]},
                    "lmbdas": np.array([args.lmbda_ps_ppibvs, cfg["spatial2r"]["lmbda_fe"]])},
    }
    starts = sample_starts(robot, M_e2c, ren, args.n, args.radius, args.seed, 4 * args.tol_px)
    results = {m: [] for m in methods}
    for k, s in enumerate(starts):
        line = f"[table1] start {k:2d} az={s['az_deg']:6.1f} el={s['el_deg']:5.1f} " \
               f"ps0={s['theta0'][0]:6.1f} fe0={s['theta0'][1]:6.1f}"
        for m, mc in methods.items():
            r = run(mc, robot, M_e2c, ren, s, mc["lmbdas"], args.dt, args.max_iters, args.tol_px)
            results[m].append(r)
            if r["lost"]:
                line += f" | {m}: LOST at {r['iters']}"
            else:
                line += f" | {m}: conv={r['converged_iter']} dps={r['d_ps_deg']:+6.1f}" \
                        f" {'nat' if r['natural'] else 'NON-nat'}"
        print(line, flush=True)

    summary = {}
    for m, rs in results.items():
        conv = [r["converged_iter"] for r in rs if not r["lost"] and r["converged_iter"] is not None]
        summary[m] = {
            "converged": len(conv), "n": len(rs),
            "conv_iter_mean": float(np.mean(conv)) if conv else None,
            "conv_iter_std": float(np.std(conv)) if conv else None,
            "natural": sum(1 for r in rs if not r["lost"] and r["natural"]
                           and r["converged_iter"] is not None),
        }
        s = summary[m]
        print(f"[table1] {m:8s} converged {s['converged']}/{s['n']}  convergence time "
              f"{s['conv_iter_mean']:.1f} +- {s['conv_iter_std']:.1f} iter  natural {s['natural']}/{s['n']}"
              if conv else f"[table1] {m}: nothing converged", flush=True)
    out_dir = os.environ.get("OUT_DIR")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "table1.json"), "w") as f:
            json.dump({"summary": summary, "args": vars(args),
                       "results": results}, f, indent=1, default=float)
    print("[table1] SUMMARY " + json.dumps(summary), flush=True)
    pp, sb = summary["pp-IBVS"], summary["s-IBVS"]
    # Paper claims (Table I): pp-IBVS ends natural whenever it converges and more often than
    # s-IBVS; s-IBVS converges faster.
    ok = (pp["natural"] == pp["converged"] > 0 and pp["natural"] > sb["natural"]
          and sb["conv_iter_mean"] is not None and sb["conv_iter_mean"] < pp["conv_iter_mean"])
    print("[table1] pp-IBVS natural whenever converged, more natural than s-IBVS, s-IBVS faster: "
          f"{'PASS' if ok else 'FAIL'}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--vservo_config", default="libs/visual-servoing/configs/conf.yaml")
    p.add_argument("--obj_model_path", default="assets/obj_000005.ply")
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--radius", type=float, default=400.0, help="wrist-to-bottle distance (mm)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--dt", type=float, default=1.0, help="sampleTime of socket_config.yaml (s)")
    p.add_argument("--lmbda_ps_sibvs", type=float, default=0.5, help="conf.yaml default")
    p.add_argument("--lmbda_ps_ppibvs", type=float, default=0.01, help="README setting for IBVSFEPropPS")
    p.add_argument("--max_iters", type=int, default=1500)
    p.add_argument("--tol_px", type=float, default=5.0)
    raise SystemExit(main(p.parse_args()))
