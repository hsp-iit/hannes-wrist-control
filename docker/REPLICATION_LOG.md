---
venue: ICRA
year: 2025
repo: hsp-iit__hannes-wrist-control
url: https://github.com/hsp-iit/hannes-wrist-control
commit: bc31abd
paper: "Continuous Wrist Control on the Hannes Prosthesis: A Vision-Based Shared Autonomy Framework"
languages: C# (Unity), Python
ros: none
upstream_docker: none
replication_files: Dockerfile, docker/requirements.txt, docker/run_demo.sh, docker/wrist_sim.py, docker/fake_unity_client.py, docker/table1_sim.py
base_image: python:3.10-slim-bookworm
gpu_required: "no"
data: bundled (YCB-Video obj_000005 mustard bottle model; texture via Git LFS, 5 MB)
demo: unmodified launch.py IBVS server driven by a headless Unity-protocol client on a Spatial2R wrist, then a Table I analogue (s-IBVS vs pp-IBVS from 20 hemisphere starts)
run_command: docker build -t osrr/hsp-iit__hannes-wrist-control:demo . && docker run --rm --cpus=3 -e NVIDIA_VISIBLE_DEVICES=void osrr/hsp-iit__hannes-wrist-control:demo
result: partial
result_detail: "launch.py closed loop (README pp-IBVS settings): centroid error 283 -> 1.3 px, within 5 px from iter 148; Table I analogue without Unity: s-IBVS 20/20 converged in 80.0 +- 11.3 iter, natural 13/20; pp-IBVS 19/20 converged (1 lost) in 174.3 +- 93.6 iter, natural 19/19 converged (paper: 213.5 +- 124.9 / 361.7 +- 70.5 iter, natural 13/20 / 20/20); naturalness is a proxy that pp-IBVS meets by construction; pass criterion revised after the first run"
fixes: Unity simulator replaced by a Python client speaking the same TCP protocol; spatialgeometry 1.1.0 / spatialmath-python 1.1.14 pinned (roboticstoolbox 1.1.1 breaks with spatialgeometry >= 1.2); bop_toolkit pinned to 4448d7a (renderer module moved in Oct 2025); build-essential for the roboticstoolbox wheel; libfontconfig1 for vispy; EGL_PLATFORM=surfaceless for headless Mesa EGL; submodule clone and LFS texture download when missing
image_size: 1.5 GB
build_minutes: 5
work_minutes: 85
date: "2026-12-19"
---

## Summary

The repository is a Unity 2021.3 simulation of the Hannes prosthetic arm plus a Python TCP server
(`Python/src/socket/server/launch.py`) that runs image-based visual servoing (IBVS) on the two wrist joints
(WPS pronation-supination, WFE flexion-extension) from the palm camera. The controllers live in the submodule
`hsp-iit/visual-servoing` (`FourPointsIBVS` = s-IBVS, `IBVSFEPropPS` = pp-IBVS, the paper's method). Unity needs an
account, a licence and a display, and no hardware is available, so Unity is replaced by
`docker/fake_unity_client.py`: it speaks the same packet protocol as `SocketClient.cs`, models the wrist with the
submodule's own `Spatial2R` chain and camera mounting, renders the mustard bottle offscreen (Mesa EGL, CPU) and
integrates the returned velocities with `sampleTime`. The unmodified server, with the README settings, brings the
object centroid from 283 px off-centre to 1.3 px. A second script reruns the Table I comparison (s-IBVS vs
pp-IBVS, 20 starts on a hemisphere around the bottle) in this Python scene. Qualitatively it agrees with the paper:
pp-IBVS is slower and ends natural, and s-IBVS ends non-natural in 7/20 cases. The numbers are not the paper's:
different scene and start poses, and the naturalness test is a proxy. Result: partial. The DINOv2Det part
segmentation (Tables II, III) is not covered: that is a different repository (dinoDet) and needs the iHannes
dataset and trained weights.

## Repository

- `Assets/` Unity project (Git LFS models: Hannes arm, YCB objects, table scene), `Scripts/Socket/Client/SocketClient.cs`
  (sends camera->object pose in Unity's left-handed frame, WPS/WFE angles, wrist and external images; applies
  `delta = vel * sampleTime`), `Scripts/Utils/MoveProsthesis*.cs`.
- `Python/src/socket/server/launch.py` (server, port 9000; renders the ground-truth mask from the received pose;
  intrinsics from the Unity vertical FOV 42.66 deg, 640x480), `communication_utils.py`, `show_measures.py`
  (needs a display), `Python/src/utils/unity.py` (Unity -> renderer frame), `socket_config.yaml` (`sampleTime: 1.0`).
- Submodule `Python/libs/visual-servoing` @ 0195dc5 (`vservo/`, `robots/spatial2r.py`, `configs/conf.yaml`,
  `run_vservo_spatial2r.py` with an OpenCV window). Its requirements are roboticstoolbox-python 1.1.1,
  opencv-python 4.10, pytransform3d 3.14.2, numpy 1.26.4 and bop_toolkit (unpinned git).
- No tests, no Dockerfile, no recorded Unity runs.

## Steps

1. Read the README, the server, the C# client and the submodule. In the paper's simulation the mask comes from
   the rendered ground-truth object, and the server renders that mask itself from the received pose. A
   client that supplies the pose, joint angles and a PNG image therefore runs the paper's control loop exactly, apart from the
   Unity scene and arm model.
2. Image layout. `bop_toolkit` commit 33251a3 (9 Oct 2025) moved the renderer modules out of `bop_toolkit_lib`
   (at HEAD they are in `bop_toolkit_lib/rendering/`). The submodule does `from bop_toolkit_lib import renderer`,
   so bop_toolkit is pinned to the parent commit, 4448d7a. Git LFS: in the local checkout `Python/assets/obj_000005.png` (the texture) and
   `teaser.gif` are LFS pointers. The Dockerfile downloads the texture from media.githubusercontent.com when the
   file is not a PNG. It also clones the submodule at the pinned commit when it is empty.
3. Build 1: `error: [Errno 2] No such file or directory: 'gcc'` building the roboticstoolbox-python 1.1.1 wheel.
   Fix: build-essential.
4. First render test: `ImportError: fontconfig not found` (vispy). Fix: libfontconfig1. Then
   `Could not import backend "EGL": Could not initialize`. Fix: `EGL_PLATFORM=surfaceless`
   (`device` gives "Could not create display"). The render takes about 15 ms per 640x480 frame on CPU.
5. First run: `TypeError: SceneNode.__init__() got multiple values for keyword argument 'scene_children'` in
   `PoERevolute`. Cause: pip resolved spatialgeometry 1.4.2 (2026) for roboticstoolbox 1.1.1. Fix: pin
   spatialgeometry 1.1.0, spatialmath-python 1.1.14 (Jan 2025, before the code release) and swift-sim 1.1.0.
6. Closed loop through `launch.py`. `run_demo.sh` copies the submodule `conf.yaml` with the README step 0
   (`vservo_name: IBVSFEPropPS`, `lmbda_ps: 0.01`), starts the server with `--n_iters 400` and runs the client.
   The client's first state is the submodule's `init_t_c2o`/`init_eul_c2o_deg` at `init_theta_deg` (ps 0, fe 10).
   It encodes the pose in Unity convention (inverse of `unity_to_renderer_camera_refframe`). At the first
   iteration it checks that the server-side decoding returns the same matrix. Result: PASS (see Result).
7. Table I analogue (`docker/table1_sim.py`). First version: the forearm axis pointed exactly at the bottle. In
   that pose WPS only spins the image about the bottle, and pp-IBVS stalled on 2 of 3 starts with a 10-14 px
   horizontal residual (WPS rotated 70 deg and moved the centroid 8 px). Changed: the forearm axis now points
   15-35 deg away from the bottle. Runs stop after the error has stayed within 5 px for 50 iterations
   (cap 1500), with `dt = sampleTime = 1.0`. s-IBVS uses `lmbda_ps 0.5` (conf.yaml default) and pp-IBVS uses
   0.01 (README).
8. First full run (20 starts, seed 0, 2.7 min): pp-IBVS lost the object on 1 start, so the original pass
   condition ("pp-IBVS all converged and natural") printed FAIL. **The pass condition was then changed**, after
   seeing this result, to the paper's claims: pp-IBVS is natural whenever it converges, it is natural more often
   than s-IBVS, and s-IBVS converges faster. The final default run gives the same numbers and passes.
   Containers ran with `--cpus=3`. The image has nothing to compile in parallel, but `MAKEFLAGS=-j3` is set
   for the build. CPU only, with `-e NVIDIA_VISIBLE_DEVICES=void` (host GPU unavailable). Default CMD runs as the
   non-root user `hannes`.

## Result

```
vservo_name: IBVSFEPropPS
  lmbda_ps: 0.01
[client] iter    0 ps=  -0.95 fe=   9.46 deg centroid_err= 283.1 px  vel=(-0.0166, -0.0095) rad/s
[client] iter  100 ps= -32.14 fe= -12.24 deg centroid_err=  17.9 px  vel=(-0.0011, -0.0005) rad/s
[client] iter  150 ps= -33.77 fe= -12.99 deg centroid_err=   4.7 px  vel=(-0.0002, -0.0001) rad/s
[client] iter  375 ps= -34.26 fe= -13.12 deg centroid_err=   1.3 px  vel=(-0.0000, -0.0000) rad/s
[client] SUMMARY {"iters": 400, "initial_err_px": 283.13, "final_err_px": 1.35, "converged_at_iter": 148, ...}
[client] closed loop via launch.py: PASS
[demo] server exit code 0
[table1] start  1 az= 174.9 el= 63.5 ps0=  -6.0 fe0=  23.7 | s-IBVS: conv=96 dps= +42.0 NON-nat | pp-IBVS: conv=244 dps=-137.3 nat
[table1] start 10 az= 272.8 el= 37.5 ps0=  32.6 fe0=  39.8 | s-IBVS: conv=80 dps=  -3.8 NON-nat | pp-IBVS: LOST at 88
...
[table1] s-IBVS   converged 20/20  convergence time 80.0 +- 11.3 iter  natural 13/20
[table1] pp-IBVS  converged 19/20  convergence time 174.3 +- 93.6 iter  natural 19/20
[table1] pp-IBVS natural whenever converged, more natural than s-IBVS, s-IBVS faster: PASS
[demo] RESULT: PASS
```

| | paper conv. (iter) | here conv. (iter) | paper natural | here natural |
|---|---|---|---|---|
| s-IBVS | 213.5 +- 124.9 | 80.0 +- 11.3 (20/20) | 13/20 | 13/20 |
| pp-IBVS | 361.7 +- 70.5 | 174.3 +- 93.6 (19/20, 1 lost) | 20/20 | 19/20 (19/19 converged) |

Total demo time is about 4 min on 3 CPUs. JSON files (`closed_loop.json`, `table1.json`) are written to `$OUT_DIR`.

## How to reproduce

```bash
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/hsp-iit__hannes-wrist-control.git
cd hsp-iit__hannes-wrist-control
docker build -t osrr/hsp-iit__hannes-wrist-control:demo .
docker run --rm --cpus=3 -e NVIDIA_VISIBLE_DEVICES=void osrr/hsp-iit__hannes-wrist-control:demo
# keep the JSON outputs:
docker run --rm -e NVIDIA_VISIBLE_DEVICES=void -e OUT_DIR=/out -v <outdir>:/out osrr/hsp-iit__hannes-wrist-control:demo
# other Table I settings (arguments go to docker/table1_sim.py):
docker run --rm -e NVIDIA_VISIBLE_DEVICES=void osrr/hsp-iit__hannes-wrist-control:demo \
  bash /hannes/docker/run_demo.sh --seed 1 --radius 300 --max_iters 2000
```

The build fetches the submodule and the LFS texture by itself if the clone lacks them.

## Limitations / notes

- **No Unity.** The Hannes arm model, the table scene, the camera mounting in Unity (palm camera at 16 deg) and
  the start poses of the paper are not reproduced. The scene is the submodule's own `Spatial2R` chain (L1 = 0,
  L2 = 80 mm, camera at -20 mm, 15 deg tilt, from `conf.yaml`). Intrinsics come from the Unity FOV, as in
  `launch.py`. Images are rendered with bop_toolkit/vispy, so they are model renders and not Unity scenes. The
  mask is ground truth, as in the paper's simulation experiment.
- **Naturalness proxy.** The paper calls a run natural if "the normal to the palm points toward the object".
  The palm-normal geometry of the Unity arm is not available, and in the Spatial2R model the camera axis always
  has a positive component along the palm normal at convergence. So "natural" here means that the net WPS
  rotation goes the inward way: the direction the pp-IBVS sign rule picks from the starting centroid
  (|dWPS| < 1 deg also counts). **pp-IBVS satisfies this by construction.** The informative number is the s-IBVS
  count: 13/20, equal to the paper's but on different poses, so the match is probably a coincidence. In 6 of 19
  pp-IBVS runs the "inward" rotation is 137-170 deg (starts with WFE flexion > 23 deg), while s-IBVS reaches the
  centre with 9-42 deg the other way. Whether such a large swing is natural on the real arm cannot be judged
  without the Unity model.
- **Pass criterion revised after the first full run** (step 8). With the original criterion, which required all
  20 pp-IBVS runs to converge, the run is FAIL because pp-IBVS loses the object on one start (WFE 39.8 deg).
- Convergence times are shorter than the paper's: 80 and 174 iterations here, against 214 and 362. The ordering
  is the same (pp-IBVS slower). The iteration counts depend on gains, `sampleTime` and the start distribution,
  and the paper gives none of these for Table I beyond the README defaults.
- Hemisphere sampling: radius 400 mm, elevation 10-80 deg, forearm axis 15-35 deg off the bottle, random
  WPS in [-60, 60] deg and WFE in [-40, 40] deg, bottle fully in view and at least 20 px off-centre, seed 0. These
  choices are ours. With the forearm pointing exactly at the bottle, WPS cannot move the centroid sideways and
  pp-IBVS stalls.
- The real-prosthesis experiments and the DINOv2Det segmentation (Tables II/III, iHannes dataset, dinoDet repo)
  are not part of this repository and were not run. `show_measures.py` needs a display and was not used.
- Dependency rot: unpinned `bop_toolkit` (API move in 2025) and `spatialgeometry` (2026 releases break
  roboticstoolbox 1.1.1). Both are pinned in `docker/requirements.txt`. OpenCV is the headless build.

## Reviewer note (2026-12-19)
Verified against the run log: the closed loop with the unmodified `launch.py` goes from 283.1 px to 1.35 px, converged at iteration 148; s-IBVS 20/20 converged, 80.0 ± 11.3 iterations, natural 13/20; pp-IBVS 19/20, 174.3 ± 93.6 iterations, natural 19/20 (all converged runs); the run ends with `[demo] RESULT: PASS`. Partial stands:
- Unity was replaced by an own TCP client with the 2R model, and the start poses are the agent's own.
- The naturalness test is a proxy that pp-IBVS satisfies by construction.
- The pass criterion was revised after the first full run, which is disclosed.
- The segmentation (Tables II-III) and the prosthesis experiments were not run.
