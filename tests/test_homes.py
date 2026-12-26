from uuid import uuid4

import pytest
from cortexidentity import Authority
from cortexmemory import Fact, Store
from cortexmemory.service import Device, Service
from cortexmemory.service import Policy as Rights
from cortexpolicy import Grant, Policy

from cortexreachy import Robot, configure_resident
from cortexreachy.personality import Preferences


def test_two_homes(tmp_path):
    with Store(tmp_path / "test.db") as db:
        service = Service(db)
        auth = Authority()
        rules = Policy()
        sites = {"PL", "BE"}
        configure_resident(
            Grant(
                person="demo",
                homes=sites,
                read=sites,
                common_read=True,
                write=sites,
                common=True,
                common_write=True,
            ),
            rules,
            service,
            recording=True,
        )

        def make(site):
            d = Device(name=site, site=site, room="test")
            return Robot(d, service.provision(d), auth, rules, service, owner_id="demo")

        pl, be = make("PL"), make("BE")
        assert "Pologne" in pl.greet() and "Belgique" in be.greet()
        assert pl.personality is be.personality
        assert pl.personality.name == "Jarvis"
        assert pl.introduce() == be.introduce()
        assert "Jarvis" in pl.greet() and "Jarvis" in be.greet()
        assert "capitaine" not in pl.greet()
        refusal = be.agenda()
        assert "confidentiels" in refusal
        with pytest.raises(PermissionError):
            be.recall("", "shared")
        pl.simulate_phone("demo")
        be.simulate_phone("demo")
        assert "capitaine" in pl.greet() and "capitaine" in be.greet()
        for robot in (pl, be):
            assert "Tu veux" in robot.greet()
            assert "sans jambes" in robot.introduce()
            for line in (robot.introduce(), robot.greet(), robot.agenda()):
                assert "Monsieur" not in line and "vous" not in line
        assert refusal == pl.agenda()
        note = Fact(text="Café", source="test")
        with pytest.raises(PermissionError):
            pl.remember(note, uuid4(), "shared")
        pl.remember(note, uuid4(), "shared", confirmed=True)
        pl.remember(note, uuid4(), "home", confirmed=True)
        assert be.recall("", "shared") == ["Café (PL, test)"]
        assert not be.recall("", "home")
        pl.reset()
        assert "capitaine" not in pl.greet()
        assert "capitaine" in be.greet()
        auth.revoke("demo")
        assert "capitaine" not in be.greet()
        be.simulate_phone("demo")
        with pytest.raises(PermissionError):
            pl.recall("", "shared")
        rules.revoke("demo")
        with pytest.raises(PermissionError):
            be.recall("", "shared")


def test_resident_and_unconfigured_owner(tmp_path):
    with Store(tmp_path / "resident.db") as db:
        service = Service(db)
        service.configure(Rights(person="guest"))
        for name, owner in (("be", "owner"), ("pl", None)):
            device = Device(name=name, site=name.upper(), room="test")
            robot = Robot(
                device,
                service.provision(device),
                Authority(),
                Policy(),
                service,
                owner_id=owner,
            )
            public = robot.greet()
            robot.simulate_phone("guest")
            assert robot.greet() == public
            assert "capitaine" not in public


def test_speaker_preferences(tmp_path):
    with Store(tmp_path / "test.db") as db:
        service = Service(db)
        clock = [0]
        auth = Authority(lambda: clock[0])
        device = Device(name="be", site="BE", room="test")
        for who in ("demo", "guest"):
            service.configure(Rights(person=who))
        profiles = {"guest": Preferences(address="vous", humour="british")}
        robot = Robot(
            device,
            service.provision(device),
            auth,
            Policy(),
            service,
            owner_id="demo",
            preferences=profiles,
        )
        neutral = robot.introduce()
        robot.simulate_phone("demo")
        assert "capitaine" in robot.greet()
        robot.simulate_phone("guest")
        assert "capitaine" not in robot.greet() and "vous" in robot.greet()
        assert "ponctuel" in robot.introduce()
        profiles["guest"] = Preferences(address="tu")
        assert robot.introduce() == neutral and "Tu veux" in robot.greet()
        profiles["guest"] = Preferences(humour="belgian")
        assert "navette" in robot.introduce()
        auth.revoke("guest")
        assert robot.introduce() == neutral
        robot.simulate_phone("demo")
        clock[0] = 301
        assert robot.introduce() == neutral and "capitaine" not in robot.greet()


def learning_pair(db):
    service, auth, rules = Service(db), Authority(), Policy()
    sites = {"BE", "PL"}
    for person in ("alice", "bob"):
        configure_resident(
            Grant(
                person=person,
                homes=sites,
                common_read=True,
                common=True,
                common_write=True,
                common_correct=True,
                common_delete=True,
            ),
            rules,
            service,
            recording=True,
        )

    def make(site):
        device = Device(name=site, site=site, room="test")
        robot = Robot(device, service.provision(device), auth, rules, service)
        robot.simulate_phone("alice")
        return robot

    return make("BE"), make("PL"), service, rules


def test_learning(tmp_path):
    path = tmp_path / "profiles.db"
    with Store(path) as db:
        be, pl, _, _ = learning_pair(db)
        neutral = be.introduce()
        with pytest.raises(PermissionError):
            be.set_humour("mixed")
        be.set_humour("mixed", confirmed_shared=True)
        assert "sans jambes" in be.introduce() == pl.introduce()
        with pytest.raises(PermissionError):
            be.react("dislike")
        be.react("dislike", confirmed_shared=True)
        with pytest.raises(PermissionError):
            pl.react("like", confirmed_shared=True)
        assert "navette" in pl.introduce()
        pl.react("like", confirmed_shared=True)
        with pytest.raises(PermissionError):
            pl.react("dislike", confirmed_shared=True)
        assert not be.recall("", "shared")
        be.introduce()
        be.simulate_phone("bob")
        with pytest.raises(PermissionError):
            be.react("stop", confirmed_shared=True)
        assert be.introduce() == neutral
        be.set_humour("british", confirmed_shared=True)
        assert "navette" in pl.introduce()
    with Store(path) as db:
        be, pl, _, _ = learning_pair(db)
        assert "navette" in be.introduce()
        be.react("dislike", confirmed_shared=True)
        assert "ponctuel" in pl.introduce()
        pl.react("dislike", confirmed_shared=True)
        assert be.introduce() == neutral
        pl.set_humour("mixed", confirmed_shared=True)
        pl.introduce()
        pl.react("stop", confirmed_shared=True)
        assert be.introduce() == neutral
        be.forget_humour(confirmed_shared=True)
        pl.simulate_phone("bob")
        assert "ponctuel" in pl.introduce()
        pl.forget_humour(confirmed_shared=True)
        assert pl.introduce() == neutral


def test_learning_requires_both_grants(tmp_path):
    from cortexmemory import Unavailable

    with Store(tmp_path / "rights.db") as db:
        be, pl, service, rules = learning_pair(db)
        neutral = be.introduce()
        pl.set_humour("mixed", confirmed_shared=True)
        service.configure(Rights(person="alice", homes={"BE", "PL"}, common=True))
        be.simulate_phone("alice")
        be.introduce()
        with pytest.raises(Unavailable):
            be.react("stop", confirmed_shared=True)
        rules.revoke("alice")
        assert be.introduce() == neutral
        with pytest.raises(PermissionError):
            be.forget_humour(confirmed_shared=True)
        be.reset()
        with pytest.raises(PermissionError):
            be.set_humour("mixed", confirmed_shared=True)


def test_spontaneous_reactions(tmp_path):
    from math import pi, sin

    from cortexreachy.perception import Mouth, Observation, detect

    tone = tuple(int(3000 * sin(2 * pi * i / 80)) for i in range(32000))
    bursts = tuple(
        x if 10 <= i // 320 < 40 and i // 320 % 10 < 6 else 0
        for i, x in enumerate(tone)
    )
    base = Mouth(0.5, 0.5, 0.5, 0.7)
    smile = Mouth(0.44, 0.44, 0.5, 0.8)
    down = Mouth(0.56, 0.56, 0.5, 0.7)
    assert detect(tone, None, ()) == "uncertain"
    assert detect((0,) * 32000, None, ()) == "uncertain"
    assert detect(bursts, base, (down,) * 20) == "uncertain"
    assert detect((), base, (smile, base) * 10) == "uncertain"
    assert detect((), base, (down,) * 10 + (smile,) * 10) == "uncertain"
    with Store(tmp_path / "reaction.db") as db:
        be, pl, _, _ = learning_pair(db)
        lines = []
        be.set_humour("mixed", confirmed_shared=True)
        for robot, other in ((be, pl), (pl, be)):
            assert (
                robot.present_and_observe(
                    lines.append, lambda: Observation(True, bursts), consent=True
                )
                == "laugh"
            )
            assert "sans jambes" in lines[-1]
            assert "infuser" in robot.introduce()
            assert "sans jambes" in other.introduce()
            assert (
                robot.present_and_observe(
                    lines.append,
                    lambda: Observation(True, (), base, (smile,) * 20),
                    consent=True,
                )
                == "smile"
            )
            assert "infuser" in robot.introduce()
            assert (
                robot.present_and_observe(
                    lines.append,
                    lambda: Observation(True, (), base, (down,) * 20),
                    consent=True,
                )
                == "downturned"
            )
            assert "même assistant" in robot.introduce()
            assert "sans jambes" in robot.introduce()
        be.present_and_observe(lines.append, lambda: pytest.fail("no consent"))
        assert (
            be.present_and_observe(
                lines.append, lambda: Observation(False, bursts), consent=True
            )
            == "uncertain"
        )

        def switch():
            be.simulate_phone("bob")
            return Observation(True, bursts)

        assert be.present_and_observe(lines.append, switch, consent=True) == "uncertain"
        assert "même assistant" in be.introduce()
        pl.present_and_observe(
            lines.append, lambda: Observation(True, bursts), consent=True
        )
        be.simulate_phone("alice")
        be.set_humour("none", confirmed_shared=True)
        assert "même assistant" in pl.introduce()
        pl.present_and_observe(
            lines.append, lambda: pytest.fail("no joke"), consent=True
        )


@pytest.mark.parametrize("event", ["reconnect", "revoke"])
def test_no_release_after_session_change(tmp_path, monkeypatch, event):
    with Store(tmp_path / "output.db") as db:
        be, pl, service, _ = learning_pair(db)
        pl.remember(
            Fact(text="test", source="simulation"), uuid4(), "shared", confirmed=True
        )
        assert be.recall("", "shared")
        search = service.search

        def interrupted(*args, **kwargs):
            result = search(*args, **kwargs)
            if event == "reconnect":
                be.simulate_phone("alice")
            else:
                be.revoke_person("alice")
            return result

        monkeypatch.setattr(service, "search", interrupted)
        with pytest.raises(PermissionError):
            be.recall("", "shared")
        if event == "revoke":
            with pytest.raises(PermissionError):
                pl.recall("", "shared")


def test_mini_live(tmp_path, monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace as NS

    from cortexreachy import live

    clock = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: clock[0])
    monkeypatch.setattr(
        live, "sleep", lambda delay: clock.__setitem__(0, clock[0] + delay)
    )
    events = []
    group = [False]
    active = [False]

    def recording(value):
        active[0] = value
        events.append(value)

    class Frame:
        shape = (100, 100, 3)

        def __getitem__(self, key):
            return self

        def copy(self):
            return self

    def detect(image):
        points = [NS(x=0.5, y=0.6)] * 478
        points[33], points[263] = NS(x=0.3, y=0.4), NS(x=0.7, y=0.4)
        width = 0.16 if active[0] else 0.12
        level = 0.57 if active[0] else 0.6
        points[61], points[291] = NS(x=0.5 - width, y=level), NS(x=0.5 + width, y=level)
        return NS(face_landmarks=[points] * (2 if group[0] else 1))

    @contextmanager
    def model(options):
        assert options.num_faces == 2
        yield NS(detect=detect)

    laughing = [False]
    offset = [0]

    def audio_block():
        start = offset[0]
        offset[0] += 480
        samples = [
            (0.1 if i % 240 < 120 else -0.1)
            if laughing[0] and 10 <= i // 960 < 40 and i // 960 % 10 < 6
            else 0.0
            for i in range(start, start + 480)
        ]
        return NS(size=480, ndim=1, tolist=lambda: samples)

    @contextmanager
    def mini(**kwargs):
        assert kwargs["connection_mode"] == "network"
        events.append(kwargs["host"])
        try:
            yield NS(
                media=NS(
                    get_frame=Frame,
                    get_input_audio_samplerate=lambda: 48000,
                    get_input_channels=lambda: 1,
                    start_recording=lambda: recording(True),
                    stop_recording=lambda: recording(False),
                    get_audio_sample=audio_block,
                )
            )
        finally:
            events.append("closed")

    mp = NS(
        tasks=NS(
            BaseOptions=NS,
            vision=NS(
                FaceLandmarkerOptions=NS, FaceLandmarker=NS(create_from_options=model)
            ),
        ),
        Image=NS,
        ImageFormat=NS(SRGB=1),
    )
    monkeypatch.setattr(
        live,
        "import_module",
        {"mediapipe": mp, "reachy_mini": NS(ReachyMini=mini)}.__getitem__,
    )
    with Store(tmp_path / "live.db") as db:
        be, pl, _, _ = learning_pair(db)
        sensors = live.MiniSensors(
            {
                r.device.site: live.Endpoint(r.device, r.device.site + ".invalid")
                for r in (be, pl)
            },
            tmp_path / "fake.task",
        )
        be.set_humour("mixed", confirmed_shared=True)
        lines = []

        def run(robot, check):
            return robot.present_live(lines.append, sensors, consent_and_presence=check)

        assert run(be, lambda *_: False) == "uncertain"
        assert not events
        for robot in (be, pl):
            assert (
                run(
                    robot,
                    lambda device, person, expected=robot.device: (
                        device == expected and person == "alice"
                    ),
                )
                == "smile"
            )
            assert events[-4:] == [
                robot.device.site + ".invalid",
                True,
                False,
                "closed",
            ]
            assert "infuser" in robot.introduce()
        offset[0] = 0
        laughing[0] = True
        assert run(be, lambda *_: True) == "laugh"
        group[0] = True
        assert run(pl, lambda *_: True) == "uncertain"
        assert events[-2:] == ["PL.invalid", "closed"]
        group[0] = False
        end = clock[0] + 0.3
        assert run(be, lambda *_: clock[0] < end) == "uncertain"
        assert events[-2:] == [False, "closed"]
        assert clock[0] < end + 0.2


def test_scoped_recall_and_reconfiguration(tmp_path):
    with Store(tmp_path / "scoped.db") as db:
        service, auth, policy = Service(db), Authority(), Policy()
        grant = Grant(
            person="alice",
            homes={"PL"},
            read={"PL"},
            common_read=True,
            write={"PL"},
            common=True,
            common_write=True,
        )
        configure_resident(grant, policy, service, recording=True)
        d = Device(name="pl", site="PL", room="lab")
        robot = Robot(d, service.provision(d), auth, policy, service)
        robot.simulate_phone("alice")
        robot.remember(
            Fact(text="local", source="test"), uuid4(), "home", confirmed=True
        )
        for _ in range(100):
            robot.remember(
                Fact(text="common", source="test"), uuid4(), "shared", confirmed=True
            )
        assert robot.recall("", "home") == ["local (PL, test)"]
        assert len(robot.recall("", "shared")) == 100
        configure_resident(
            Grant(person="alice", homes={"PL"}, read={"PL"}), policy, service
        )
        robot.simulate_phone("alice")
        assert robot.recall("", "home") == ["local (PL, test)"]
        with pytest.raises(PermissionError):
            robot.recall("", "shared")


@pytest.mark.parametrize("scope", ["home", "shared"])
def test_deposit_only(tmp_path, scope):
    with Store(tmp_path / "deposit.db") as db:
        service, auth, policy = Service(db), Authority(), Policy()
        device = Device(name="be", site="BE", room="lab")
        robot = Robot(device, service.provision(device), auth, policy, service)
        grant = Grant(
            person="writer",
            homes={"BE"},
            read=set(),
            write={"BE"},
            common=True,
            common_read=False,
            common_write=True,
        )
        configure_resident(grant, policy, service, recording=True)
        robot.simulate_phone("writer")
        fact = Fact(text="test", source="simulation")
        with pytest.raises(PermissionError):
            robot.remember(fact, uuid4(), scope)
        robot.remember(fact, uuid4(), scope, confirmed=True)
        with pytest.raises(PermissionError):
            robot.recall("", scope)
        configure_resident(
            Grant(
                person="reader",
                homes={"BE"},
                read={"BE"},
                common=True,
                common_read=True,
            ),
            policy,
            service,
        )
        robot.simulate_phone("reader")
        assert robot.recall("", scope) == ["test (BE, simulation)"]
        with pytest.raises(PermissionError):
            robot.remember(fact, uuid4(), scope, confirmed=True)


def test_share_check_never_publishes(tmp_path):
    from cortexmemory import Conflict, Unavailable

    with Store(tmp_path / "share.db") as db:
        memory, auth, policy = Service(db), Authority(), Policy()
        device = Device(name="pl", site="PL", room="lab")
        robot = Robot(device, memory.provision(device), auth, policy, memory)
        for person in ("alice", "bob"):
            grant = Grant(
                person=person,
                homes={"PL"},
                read={"PL"},
                common_read=True,
                write={"PL"},
                common=True,
                common_write=True,
                share={"PL"},
            )
            configure_resident(grant, policy, memory, recording=True)
        robot.simulate_phone("alice")
        key = robot.remember(
            Fact(text="test", source="simulation"), uuid4(), "home", confirmed=True
        )
        with pytest.raises(PermissionError):
            robot.check_share(key, 1)
        with pytest.raises(Conflict):
            robot.check_share(key, 2, confirmed=True)
        robot.check_share(key, 1, confirmed=True)
        assert not robot.recall("", "shared")
        robot.simulate_phone("bob")
        with pytest.raises(Unavailable):
            robot.check_share(key, 1, confirmed=True)
        robot.revoke_person("bob")
        with pytest.raises(PermissionError):
            robot.check_share(key, 1, confirmed=True)


def test_private_delivery_configuration(tmp_path):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from cortexmemory import Unavailable
    from cortexmemory.pilot import Pilot, Profile
    from cortexmemory.service import SimulatedPhone
    from cortexmemory.simulation import Deposit

    with Store(tmp_path / "delivery.db") as db:
        memory, policy = Service(db), Policy()
        pilot = Pilot(memory, Profile(name="demo", voice="v1", tone="test"))
        grant = Grant(
            person="alice",
            homes={"PL"},
            guest_deposit={"PL"},
            message_receive={"PL"},
            reminder_schedule={"PL"},
        )
        configure_resident(grant, policy, memory, recording=True, inbox=True)
        device = Device(name="pl", site="PL", room="lab")
        public = memory.start("pl", memory.provision(device), "PL")
        key = memory.send(
            public,
            Deposit(
                operation=uuid4(),
                recipient="alice",
                destination="PL",
                text="test",
                confirmed=True,
            ),
        )
        phone = SimulatedPhone(memory, "alice")
        phone.pair("pl", memory.pairing_code(public))
        session = memory.exchange(public)
        assert not memory.search(session)
        assert phone.receive("pl").id == key
        with pytest.raises(Unavailable):
            phone.acknowledged("pl", key)
        local = datetime(2026, 1, 1, 12, tzinfo=ZoneInfo(device.timezone))
        reminder = pilot.schedule(phone, "pl", local)
        with pytest.raises(Unavailable):
            pilot.claim(phone, "pl", reminder, local)
