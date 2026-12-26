"""One disposable, synthetic household per simulation. Never use for real devices."""

from cortexidentity import Authority
from cortexmemory.service import Device, Service
from cortexpolicy import Grant, Policy

from cortexreachy import Robot, configure_resident


def demo_pair(db):
    memory, auth, policy = Service(db), Authority(), Policy()
    configure_resident(
        Grant(
            person="demo",
            homes={"BE", "PL"},
            read=set(),
            common=True,
            common_read=True,
            common_write=True,
        ),
        policy,
        memory,
        recording=True,
    )
    pair = []
    for site in ("BE", "PL"):
        device = Device(name=site, site=site, room="test")
        robot = Robot(device, memory.provision(device), auth, policy, memory)
        robot.simulate_phone("demo")
        pair.append(robot)
    pair[0].set_humour("mixed", confirmed_shared=True)
    return pair
