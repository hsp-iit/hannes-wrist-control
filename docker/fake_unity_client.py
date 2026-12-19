"""Headless replacement for the Unity client (Assets/Scripts/Socket/Client/SocketClient.cs).

Connects to the unmodified Python server (Python/src/socket/server/launch.py), and at
every iteration sends, in the same packet format as Unity:
  vector3 camera->object translation (Unity frame, metres)
  vector3 camera->object rotation (Unity Euler angles, degrees)
  float   current WPS angle (deg), float current WFE angle (deg)
  image   wrist camera RGB (PNG), image external camera RGB (PNG, here the same view)
then reads the two joint velocities (rad/s) and integrates them with socket_config's
sampleTime, as SocketClient.cs does. The wrist image is rendered offscreen from the
same object model; the centroid error is measured on it.

Run from the Python/ folder:  python ../docker/fake_unity_client.py --n_iters 400
"""
import argparse
import copy
import io
import json
import os
import socket
import struct
import time

import numpy as np
import yaml
from PIL import Image
from pytransform3d.rotations import active_matrix_from_intrinsic_euler_zyx
from pytransform3d.transformations import transform_from

import wrist_sim as ws
from src.utils.unity import unity_to_renderer_camera_refframe


def packet(header, payload, hdr_bytes, len_bytes):
    return header.ljust(hdr_bytes).encode() + len(payload).to_bytes(len_bytes, "big") + payload


def recv_exact(conn, n):
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("server closed the connection")
        buf += chunk
    return buf


def png_bytes(rgb):
    out = io.BytesIO()
    Image.fromarray(rgb.astype(np.uint8)).save(out, format="PNG")
    return out.getvalue()


def main(args):
    with open(args.socket_config) as f:
        sock_cfg = yaml.safe_load(f)
    with open(args.vservo_config) as f:
        vs_cfg = yaml.safe_load(f)
    hb = sock_cfg["SOCKET"]["header_num_bytes"]
    lb = sock_cfg["SOCKET"]["payloadLength_num_bytes"]
    dt = float(sock_cfg["sampleTime"]) if args.sample_time is None else args.sample_time

    robot, M_e2c = ws.build_chain(vs_cfg)
    eul = vs_cfg["init_eul_c2o_deg"]
    R0 = active_matrix_from_intrinsic_euler_zyx(np.deg2rad([eul["z"], eul["y"], eul["x"]]))
    t0 = np.array([vs_cfg["init_t_c2o"][k] for k in "xyz"], dtype=np.float64)
    th0 = [vs_cfg["spatial2r"]["init_theta_deg"]["ps"], vs_cfg["spatial2r"]["init_theta_deg"]["fe"]]
    scene = ws.scene_from_camera_pose(robot, M_e2c, transform_from(R0, t0), th0)
    ren = ws.make_renderer(args.obj_model_path)
    center = np.array([ws.IMG_W / 2.0, ws.IMG_H / 2.0])

    conn = None
    for _ in range(100):
        try:
            conn = socket.create_connection(
                (sock_cfg["SOCKET"]["ip_server"], sock_cfg["SOCKET"]["port_server"]), timeout=60)
            break
        except OSError:
            time.sleep(0.2)
    if conn is None:
        raise SystemExit("[client] could not connect to the server")

    errors, thetas = [], []
    for it in range(args.n_iters):
        M_c2o = scene.M_c2o()
        rgb, mask = ws.mask_of(ren, M_c2o)
        c = ws.centroid(mask)
        err_px = float(np.linalg.norm(c - center)) if c is not None else float("nan")
        errors.append(err_px)
        thetas.append(scene.theta.tolist())

        r_unity, t_unity = ws.renderer_to_unity(M_c2o)
        if it == 0:  # check the Unity encoding against the server's own decoding
            back = unity_to_renderer_camera_refframe(*r_unity, *(np.asarray(t_unity) * 1000.0))
            assert np.allclose(back, M_c2o, atol=1e-6), "Unity pose round trip failed"
        img = png_bytes(rgb)
        msg = (packet("vector3", struct.pack(">fff", *t_unity), hb, lb)
               + packet("vector3", struct.pack(">fff", *r_unity), hb, lb)
               + packet("float", struct.pack(">f", scene.theta[0]), hb, lb)
               + packet("float", struct.pack(">f", scene.theta[1]), hb, lb)
               + packet("image", img, hb, lb)
               + packet("image", copy.copy(img), hb, lb))
        conn.sendall(msg)
        vel = []
        for _ in range(2):
            header = recv_exact(conn, hb).decode().strip()
            n = int.from_bytes(recv_exact(conn, lb), "big")
            assert header == "float", header
            vel.append(struct.unpack(">f", recv_exact(conn, n))[0])
        scene.step(vel, dt)
        if it % args.print_every == 0:
            print(f"[client] iter {it:4d} ps={scene.theta[0]:7.2f} fe={scene.theta[1]:7.2f} deg "
                  f"centroid_err={err_px:6.1f} px  vel=({vel[0]:+.4f}, {vel[1]:+.4f}) rad/s", flush=True)
    conn.close()

    final = errors[-1]
    conv = next((i for i in range(len(errors)) if all(e < args.tol_px for e in errors[i:])), None)
    summary = {"iters": len(errors), "initial_err_px": errors[0], "final_err_px": final,
               "converged_at_iter": conv, "final_theta_deg": thetas[-1]}
    out_dir = os.environ.get("OUT_DIR")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "closed_loop.json"), "w") as f:
            json.dump({"summary": summary, "errors_px": errors, "theta_deg": thetas}, f)
    print("[client] SUMMARY " + json.dumps(summary), flush=True)
    ok = conv is not None and final < args.tol_px and errors[0] > 4 * args.tol_px
    print(f"[client] closed loop via launch.py: {'PASS' if ok else 'FAIL'}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--socket_config", default="src/socket/socket_config.yaml")
    p.add_argument("--vservo_config", default="libs/visual-servoing/configs/conf.yaml")
    p.add_argument("--obj_model_path", default="assets/obj_000005.ply")
    p.add_argument("--n_iters", type=int, default=400)
    p.add_argument("--sample_time", type=float, default=None,
                   help="override socket_config sampleTime (s)")
    p.add_argument("--tol_px", type=float, default=5.0)
    p.add_argument("--print_every", type=int, default=25)
    raise SystemExit(main(p.parse_args()))
