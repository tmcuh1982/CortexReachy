"""No network or real account data."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cortexidentity import Authority
from cortexmemory import Store
from cortexmemory.service import Device, Service
from cortexmemory.service import Policy as Rights
from cortexpolicy import Policy

from cortexreachy import Robot
from cortexreachy.google_private import SCOPES, GoogleConfig, GooglePhone


@pytest.fixture
def env(tmp_path):
    now = [0]
    auth = Authority(lambda: now[0])
    calls = []
    control = {"sub": "a", "scope": "gmail"}

    def google(req):
        calls.append(req.url.host)
        if req.url.host == "oauth2.googleapis.com":
            assert "code_verifier" in parse_qs(req.content.decode())
            return httpx.Response(
                200,
                json={
                    "access_token": "fake",
                    "scope": "openid " + SCOPES[control["scope"]],
                },
            )
        assert req.method == "GET"
        if req.url.host == "openidconnect.googleapis.com":
            return httpx.Response(200, json={"sub": control["sub"]})
        if control.get("revoke"):
            auth.revoke("a")
        if req.url.host == "gmail.googleapis.com":
            assert req.url.path.endswith("/me/labels/INBOX")
            return httpx.Response(200, json={"messagesUnread": 3})
        assert req.url.path.endswith("/primary/events")
        return httpx.Response(
            200,
            json={"items": [{"summary": "fiction", "start": {"date": "2027-01-01"}}]},
        )

    broker = GooglePhone(
        auth,
        GoogleConfig(
            client_id="demo",
            secret="fake",
            redirect_uri="https://example.invalid/callback",
        ),
        transport=httpx.MockTransport(google),
        clock=lambda: now[0],
    )
    with Store(tmp_path / "test.db") as db:
        service = Service(db)
        for person in ("a", "b"):
            service.configure(Rights(person=person))

        def make(site):
            d = Device(name=site, site=site, room="test")
            return Robot(d, service.provision(d), auth, Policy(), service, owner_id="a")

        yield make("PL"), make("BE"), broker, calls, control, now


def begin(robot, broker, person="a", resource="gmail"):
    url = robot.private_link(broker, resource, phone_user=person, confirmed=True)
    params = parse_qs(urlsplit(url).query)
    assert params["code_challenge_method"] == ["S256"]
    return params["state"][0]


def test_person_isolation(env):
    pl, be, b, calls, c, _ = env
    with pytest.raises(PermissionError):
        begin(pl, b)
    pl.simulate_phone("a")
    be.simulate_phone("b")
    with pytest.raises(PermissionError):
        begin(pl, b, "b")
    with pytest.raises(PermissionError):
        pl.private_link(b, "gmail", phone_user="a")
    state = begin(pl, b)
    with pytest.raises(PermissionError):
        b.finish(state, "test", phone_user="b")
    assert not calls
    assert b.finish(state, "test", phone_user="a").unread == 3
    with pytest.raises(PermissionError):
        b.finish(state, "test", phone_user="a")
    with pytest.raises(PermissionError):
        b.finish(begin(be, b, "b"), "test", phone_user="b")
    assert calls.count("gmail.googleapis.com") == 1
    c["sub"] = "b"
    with pytest.raises(PermissionError):
        b.finish(begin(pl, b), "test", phone_user="a")
    c["scope"] = "calendar"
    result = b.finish(begin(be, b, "b", "calendar"), "test", phone_user="b")
    assert result.title == "fiction" and "fiction" not in repr(result)
    assert pl.agenda() == be.agenda() and "fiction" not in pl.agenda()


@pytest.mark.parametrize(
    "event", ["reset", "unlink", "expiry", "change", "scope", "revoke"]
)
def test_fail_closed(env, event):
    pl, _, b, calls, c, now = env
    pl.simulate_phone("a")
    state = begin(pl, b)
    if event == "reset":
        pl.reset()
    if event == "unlink":
        b.unlink("a", "gmail")
    if event == "expiry":
        now[0] = 60
    if event == "change":
        pl.simulate_phone("b")
    if event == "scope":
        c["scope"] = "calendar"
    if event == "revoke":
        c["revoke"] = True
    with pytest.raises(PermissionError):
        b.finish(state, "test", phone_user="a")
    if event not in ("scope", "revoke"):
        assert not calls
