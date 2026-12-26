"""Interactive split-screen MuJoCo simulation. No hardware or network."""

from argparse import ArgumentParser
from importlib.resources import files
from math import exp, pi, sin
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import glfw
import mujoco as mj
import numpy as np
from cortexmemory import Store
from demo_pair import demo_pair
from jarvis_sim import ANGLES, synthetic

LABELS = {
    "laugh": "Rire",
    "smile": "Sourire",
    "downturned": "Retenue",
    "uncertain": "Neutre",
}
CUES = tuple(LABELS)


# Local linearization of the SDK model around neutral, roll and pitch in radians.
TILT = np.array(
    [
        [0.80, -0.32],
        [-0.66, 0.46],
        [-0.05, 0.80],
        [-0.05, -0.87],
        [-0.61, -0.49],
        [0.77, 0.34],
    ]
)
# Antenna spread, head roll, nod amplitude.
GESTURES = {
    "neutral": (0.16, 0.0, 0.04),
    "calm": (-0.08, 0.025, 0.024),
    "warm": (0.29, 0.06, 0.05),
    "lively": (0.48, -0.04, 0.082),
    "question": (0.32, 0.11, -0.05),
}


class Actor:
    def __init__(self, model, robot):
        self.model = model
        self.data = mj.MjData(model)
        self.robot = robot
        self.site = robot.device.site
        self.cue = "uncertain"
        self.start = -10.0
        self.speech_until = -1.0
        self.pose = np.zeros(4)
        self.target = np.zeros(4)
        self.ids = [
            model.actuator(name).id
            for name in (
                "yaw_body",
                "right_antenna",
                "left_antenna",
                *(f"stewart_{i}" for i in range(1, 7)),
            )
        ]

    def react(self, requested):
        self.cue = self.robot.present_and_observe(
            lambda line: print(self.site, line, flush=True),
            lambda: synthetic(requested),
            consent=True,
        )
        self.start = self.data.time
        print(self.site, LABELS[self.cue], self.robot.introduce(), flush=True)

    def speech(self, tone, energy=0, ending=False, motion=0):
        self.start = -10.0
        if tone == "stop":
            self.speech_until = -1.0
            return
        spread, roll, nod = GESTURES[tone]
        side = 1 if self.site == "BE" else -1
        self.target[:] = (
            spread * (0.55 + 0.45 * energy),
            side * roll * (1.2 if ending else 0.85),
            nod * (energy - 0.28) + (-0.048 if ending and tone == "question" else 0),
            side * (0.075 if tone == "question" else 0.025) * energy,
        )
        self.target *= 1 + 0.05 * max(-6, min(0 if tone == "calm" else 6, motion))
        self.speech_until = self.data.time + 0.32

    def advance(self, until):
        d = self.data
        while d.time < until:
            if d.time < self.speech_until or np.max(np.abs(self.pose)) > 0.0001:
                goal = self.target if d.time < self.speech_until else 0.0
                self.pose += (goal - self.pose) * (
                    1 - exp(-self.model.opt.timestep / 0.085)
                )
                spread, roll, pitch, asym = self.pose
                base = 0.12 if self.site == "BE" else -0.12
                d.ctrl[self.ids] = (
                    base + roll * 0.4,
                    -spread + asym,
                    spread + asym,
                    *(TILT @ (roll, pitch)),
                )
                mj.mj_step(self.model, d)
                continue
            t = d.time - self.start
            # Smooth two-second gesture, then relax back to the resting pose.
            weight = sin(pi * t / 2) ** 2 if 0 <= t < 2 else 0
            wave = sin(2 * pi * t * 2.5) if self.cue == "laugh" else 0
            amplitude = ANGLES[self.cue] * weight
            ear = amplitude * (1 + 0.35 * wave)
            turn = (0.12 if self.site == "BE" else -0.12) + amplitude * 0.28 * sin(
                pi * t
            )
            lift = amplitude * (0.14 + 0.16 * wave)
            d.ctrl[self.ids] = (turn, -ear, ear, lift, -lift, lift, -lift, lift, -lift)
            mj.mj_step(self.model, d)


def actors(model, db):
    return [Actor(model, robot) for robot in demo_pair(db)]


def display(model, pair, frames, capture):
    if not glfw.init():
        raise RuntimeError("Session graphique GLFW indisponible")
    try:
        window = glfw.create_window(
            1280, 720, "Jarvis   /   Belgique + Pologne   /   MuJoCo", None, None
        )
        if not window:
            raise RuntimeError("Fenêtre OpenGL indisponible")
        glfw.make_context_current(window)
        glfw.swap_interval(1)
        ctx = mj.MjrContext(model, mj.mjtFontScale.mjFONTSCALE_150)
        scene = mj.MjvScene(model, maxgeom=1000)
        opt = mj.MjvOption()
        opt.geomgroup[3] = 0
        cam = mj.MjvCamera()
        cam.lookat[:] = (0, 0, 0.17)
        cam.distance = 0.70
        cam.azimuth = 180
        cam.elevation = -10
        auto = True
        paused = False
        cycle = 0
        next_event = 0.0
        elapsed = 0.0

        def key(_, k, scan, action, mods):
            nonlocal paused, auto, next_event
            if action not in (glfw.PRESS, glfw.REPEAT):
                return
            if k == glfw.KEY_ESCAPE:
                glfw.set_window_should_close(window, True)
            elif k in (glfw.KEY_LEFT, glfw.KEY_RIGHT):
                cam.azimuth += 5 if k == glfw.KEY_LEFT else -5
            elif action == glfw.PRESS:
                if k == glfw.KEY_SPACE:
                    paused = not paused
                elif k == glfw.KEY_A:
                    auto = not auto
                    next_event = elapsed
                elif glfw.KEY_1 <= k <= glfw.KEY_8:
                    auto = paused = False
                    site, index = divmod(k - glfw.KEY_1, 4)
                    pair[site].react(CUES[index])

        def zoom(_, x, y):
            cam.distance = min(1.4, max(0.32, cam.distance - y * 0.03))

        glfw.set_key_callback(window, key)
        glfw.set_scroll_callback(window, zoom)
        last = monotonic()
        count = 0
        while not glfw.window_should_close(window):
            glfw.poll_events()
            now = monotonic()
            if not paused:
                elapsed += min(now - last, 0.1)
                if auto and elapsed >= next_event:
                    for i, actor in enumerate(pair):
                        actor.react(CUES[(cycle + 2 * i) % 4])
                    cycle += 1
                    next_event = elapsed + 3.5
            last = now
            w, h = glfw.get_framebuffer_size(window)
            for i, actor in enumerate(pair):
                actor.advance(elapsed)
                view = mj.MjrRect(i * (w // 2), 0, w // 2, h)
                mj.mjv_updateScene(
                    model, actor.data, opt, None, cam, mj.mjtCatBit.mjCAT_ALL, scene
                )
                mj.mjr_render(view, scene, ctx)
                mode = "Pause" if paused else "Auto" if auto else "Manuel"
                name = ("BELGIQUE", "POLOGNE")[i]
                keys = (
                    "1 Rire   2 Sourire   3 Retenue   4 Neutre",
                    "5 Rire   6 Sourire   7 Retenue   8 Neutre",
                )[i]
                mj.mjr_overlay(
                    0,
                    0,
                    view,
                    f"{name}   /   {LABELS[actor.cue]}   /   {mode}",
                    "",
                    ctx,
                )
                mj.mjr_overlay(
                    0,
                    2,
                    view,
                    keys + "\nEspace Pause    A Auto    Esc Quitter",
                    "",
                    ctx,
                )
            if capture and count + 1 == frames:
                pixels = np.empty((h, w, 3), dtype=np.uint8)
                mj.mjr_readPixels(pixels, None, mj.MjrRect(0, 0, w, h), ctx)
                with capture.open("xb") as file:
                    file.write(f"P6\n{w} {h}\n255\n".encode())
                    file.write(pixels[::-1].tobytes())
            glfw.swap_buffers(window)
            count += 1
            if frames and count >= frames:
                break
        ctx.free()
    finally:
        glfw.terminate()


def verify(pair):
    for i in range(len(CUES)):
        for j, actor in enumerate(pair):
            expected = CUES[(i + j) % 4]
            actor.react(expected)
            actor.advance(actor.start + 1)
            angle = actor.data.actuator_length[actor.ids[2]]
            if actor.cue != expected or abs(angle - ANGLES[expected]) > 0.15:
                raise RuntimeError("Réaction ou position incorrecte")
            actor.advance(actor.start + 2.5)
            if (
                not np.isfinite(actor.data.qpos).all()
                or abs(actor.data.actuator_length[actor.ids[2]]) > 0.02
            ):
                raise RuntimeError("Retour au repos incorrect")

    for actor in pair:
        for tone in GESTURES:
            rest = actor.data.xquat[-3].copy()
            actor.speech(tone, 1, True)
            actor.advance(actor.data.time + 0.26)
            if (
                np.linalg.norm(actor.data.xquat[-3] - rest) < 0.002
                or abs(actor.data.actuator_length[actor.ids[2]]) < 0.025
            ):
                raise RuntimeError("Mouvement expressif absent")
            actor.speech("stop")
            actor.advance(actor.data.time + 1.0)
            if (
                not np.isfinite(actor.data.qpos).all()
                or abs(actor.data.actuator_length[actor.ids[2]]) > 0.02
            ):
                raise RuntimeError("Retour au repos incorrect")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--frames", type=int, default=0)
    parser.add_argument("--capture", type=Path, help="Image PPM de la dernière trame")
    args = parser.parse_args()
    if args.capture and (args.frames <= 0 or args.check):
        parser.error("--capture requiert --frames positif en mode graphique")
    path = files("reachy_mini") / "descriptions/reachy_mini/mjcf/scene.xml"
    model = mj.MjModel.from_xml_path(str(path))
    with TemporaryDirectory() as folder, Store(Path(folder) / "demo.db") as db:
        pair = actors(model, db)
        if args.check:
            verify(pair)
        else:
            display(model, pair, args.frames, args.capture)
