"""Two official SDK mockup backends. Synthetic reactions only."""

from argparse import ArgumentParser
from contextlib import contextmanager
from math import pi, sin
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep

import numpy as np
from cortexidentity import Authority
from cortexmemory import Store
from cortexmemory.service import Device, Service
from cortexpolicy import Grant, Policy
from reachy_mini.daemon.backend.mockup_sim import MockupSimBackend

from cortexreachy import Robot, configure_resident
from cortexreachy.perception import Mouth, Observation

ANGLES = {"laugh": 0.65, "smile": 0.3, "downturned": -0.25, "uncertain": 0.0}


@contextmanager
def simulation():
    backend = MockupSimBackend(use_audio=False)
    worker = Thread(target=backend.run, daemon=True)
    worker.start()
    try:
        if not backend.ready.wait(3):
            raise TimeoutError("Démarrage du simulateur")
        yield backend
    finally:
        backend.should_stop.set()
        worker.join(timeout=3)
        if worker.is_alive():
            raise TimeoutError("Arrêt du simulateur")


def synthetic(cue):
    base = Mouth(0.5, 0.5, 0.5, 0.7)
    face = {
        "smile": Mouth(0.44, 0.44, 0.5, 0.8),
        "downturned": Mouth(0.56, 0.56, 0.5, 0.7),
    }.get(cue, base)
    samples = tuple(
        int(3000 * sin(2 * pi * i / 80))
        if cue == "laugh" and 10 <= i // 320 < 40 and i // 320 % 10 < 6
        else 0
        for i in range(32000)
    )
    return Observation(True, samples, base, (face,) * 20)


def gesture(backend, cue):
    angle = ANGLES[cue]
    target = np.array([-angle, angle])
    backend.set_target_antenna_joint_positions(target)
    deadline = monotonic() + 1
    while monotonic() < deadline:
        actual = backend.get_present_antenna_joint_positions()
        if np.allclose(actual, target):
            return actual
        sleep(0.01)
    raise TimeoutError("Position des antennes non atteinte")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--be", choices=ANGLES, default="laugh")
    parser.add_argument("--pl", choices=ANGLES, default="downturned")
    args = parser.parse_args()
    with (
        TemporaryDirectory() as folder,
        Store(Path(folder) / "demo.db") as db,
        simulation() as be,
        simulation() as pl,
    ):
        memory, auth, policy = Service(db), Authority(), Policy()
        configure_resident(
            Grant(person="demo", homes={"BE", "PL"}, common=True, common_write=True),
            policy,
            memory,
            recording=True,
        )
        for site, backend, expected in (("BE", be, args.be), ("PL", pl, args.pl)):
            device = Device(name=site, site=site, room="test")
            robot = Robot(device, memory.provision(device), auth, policy, memory)
            robot.simulate_phone("demo")
            if site == "BE":
                robot.set_humour("mixed", confirmed_shared=True)
            print(robot.greet())
            cue = robot.present_and_observe(
                print, lambda expected=expected: synthetic(expected), consent=True
            )
            if cue != expected:
                raise RuntimeError("Réaction synthétique inattendue")
            print(f"{site} · {cue} · antennes en radians {gesture(backend, cue)}")
            print(robot.introduce())
            robot.reset()


if __name__ == "__main__":
    main()
