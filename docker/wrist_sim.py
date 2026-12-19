"""Headless stand-in for the Unity scene: Spatial2R wrist with an eye-in-hand camera.

Shared by fake_unity_client.py and table1_sim.py. Run from the Python/ folder
(like launch.py) so that libs/visual-servoing is importable.
"""
import os
import sys

import numpy as np
from pytransform3d.rotations import (
    active_matrix_from_intrinsic_euler_zyx,
    euler_from_matrix,
)
from pytransform3d.transformations import transform_from

sys.path.append(os.path.join(os.getcwd(), "libs", "visual-servoing"))
from robots.spatial2r import Spatial2R  # noqa: E402
from utils.renderer import Renderer  # noqa: E402

IMG_H, IMG_W = 480, 640
# Vertical FOV of the Unity wrist camera (see Python/src/socket/server/launch.py)
UNITY_VERTICAL_FOV_DEGREES = 42.66058


def unity_intrinsics():
    fy = (IMG_H / 2.0) / np.tan(np.deg2rad(UNITY_VERTICAL_FOV_DEGREES) / 2.0)
    return np.array([[fy, 0.0, IMG_W / 2.0], [0.0, fy, IMG_H / 2.0], [0.0, 0.0, 1.0]])


def build_chain(cfg):
    s2r = cfg["spatial2r"]
    robot = Spatial2R(s2r["L1"], s2r["L2"])
    eul = s2r["eul_e2c_deg"]
    R_e2c = active_matrix_from_intrinsic_euler_zyx(np.deg2rad([eul["z"], eul["y"], eul["x"]]))
    t_e2c = np.array([s2r["t_e2c"]["x"], s2r["t_e2c"]["y"], s2r["t_e2c"]["z"]])
    return robot, transform_from(R_e2c, t_e2c)


def make_renderer(obj_model_path, intr=None):
    intr = unity_intrinsics() if intr is None else intr
    ren = Renderer(IMG_H, IMG_W, intr)
    ren.add_object(0, obj_model_path)
    return ren


class WristScene:
    """Object fixed w.r.t. the arm base b; joints theta = [ps, fe] in degrees."""

    def __init__(self, robot, M_e2c, M_b2o, theta_deg):
        self.robot = robot
        self.M_e2c = M_e2c
        self.M_b2o = M_b2o
        self.theta = np.array(theta_deg, dtype=np.float64)

    def M_b2c(self, theta=None):
        theta = self.theta if theta is None else theta
        return np.asarray(self.robot.forward_kinematics(theta)) @ self.M_e2c

    def M_c2o(self, theta=None):
        return np.linalg.inv(self.M_b2c(theta)) @ self.M_b2o

    def M_b2e(self, theta=None):
        theta = self.theta if theta is None else theta
        return np.asarray(self.robot.forward_kinematics(theta))

    def step(self, theta_dot_rads, dt):
        self.theta = self.theta + np.rad2deg(np.asarray(theta_dot_rads) * dt)


def scene_from_camera_pose(robot, M_e2c, M_c2o, theta_deg):
    """Place the object so that at theta_deg the camera sees it at M_c2o."""
    th = np.array(theta_deg, dtype=np.float64)
    M_b2c = np.asarray(robot.forward_kinematics(th)) @ M_e2c
    return WristScene(robot, M_e2c, M_b2c @ M_c2o, th)


def mask_of(ren, M_c2o):
    rgb = ren.render_obj_on_img(0, M_c2o)
    return rgb, rgb.sum(axis=-1) != 0


def centroid(mask):
    vu = np.argwhere(mask)
    if len(vu) == 0:
        return None
    v, u = vu.mean(0)
    return np.array([u, v])


def renderer_to_unity(M_c2o):
    """Inverse of Python/src/utils/unity.py:unity_to_renderer_camera_refframe.

    Returns (euler_xyz_deg_unity, t_unity_m) as Unity would send them
    (translation in metres, the server multiplies by 1000).
    """
    R_z180 = np.diag([-1.0, -1.0, 1.0])
    M_u = transform_from(R_z180, np.zeros(3)).T @ M_c2o  # R_z180 is its own inverse
    # extrinsic z-x-y Euler angles (alpha about z, beta about x, gamma about y)
    alpha, beta, gamma = np.rad2deg(euler_from_matrix(M_u[:3, :3], 2, 0, 1, extrinsic=True))
    r_z, r_x, r_y = -alpha, beta, -gamma
    t = M_u[:3, 3]
    t_unity_mm = np.array([-t[0], t[1], t[2]])
    return np.array([r_x, r_y, r_z]), t_unity_mm / 1000.0
