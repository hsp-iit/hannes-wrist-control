# Hannes wrist control (Vasile et al., ICRA 2025): headless replication of the
# Python side of the Unity simulation (visual-servoing server + IBVS controllers).
#
# Unity 2021.3 (the simulator in Assets/) needs a Unity account/licence and a GPU
# display, so it is replaced by docker/fake_unity_client.py, which speaks the same
# TCP protocol as Assets/Scripts/Socket/Client/SocketClient.cs and integrates the
# returned wrist velocities on the Spatial2R kinematic chain (offscreen EGL/Mesa
# rendering of the YCB 006 mustard bottle model, CPU only).
#
# Build:  docker build -t osrr/hsp-iit__hannes-wrist-control:demo .
# Run:    docker run --rm --cpus=3 -e NVIDIA_VISIBLE_DEVICES=void \
#           osrr/hsp-iit__hannes-wrist-control:demo
#         (runs docker/run_demo.sh: closed loop through Python/src/socket/server/launch.py,
#          then the s-IBVS vs pp-IBVS comparison of Table I on 20 hemisphere poses;
#          prints "[demo] RESULT: PASS|FAIL")
FROM python:3.10-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    MAKEFLAGS=-j3
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential git curl ca-certificates libegl1 libegl-mesa0 libgl1 libgles2 libglib2.0-0 libfontconfig1 \
    && rm -rf /var/lib/apt/lists/*

COPY docker/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

COPY . /hannes
WORKDIR /hannes/Python
# Submodule Python/libs/visual-servoing (pinned commit) and the Git LFS texture of the
# object model, in case the build context was cloned without --recursive / git-lfs.
ARG VSERVO_COMMIT=0195dc51ee43db126238b47cc32acd2b780f06b2
RUN if [ ! -f libs/visual-servoing/vservo/vservo.py ]; then \
        rm -rf libs/visual-servoing && \
        git clone https://github.com/hsp-iit/visual-servoing libs/visual-servoing && \
        git -C libs/visual-servoing checkout "$VSERVO_COMMIT"; \
    fi && \
    if ! head -c 4 assets/obj_000005.png | grep -q PNG; then \
        curl -fsSL -o assets/obj_000005.png \
          https://media.githubusercontent.com/media/hsp-iit/hannes-wrist-control/main/Python/assets/obj_000005.png; \
    fi && \
    head -c 4 assets/obj_000005.png | grep -q PNG

RUN useradd -m -u 1000 hannes
USER hannes
ENV PYTHONPATH=/hannes/Python:/hannes/docker \
    EGL_PLATFORM=surfaceless
CMD ["bash", "/hannes/docker/run_demo.sh"]
