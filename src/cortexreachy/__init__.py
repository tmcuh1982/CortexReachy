"""Household interaction simulator with optional Reachy Mini capture."""

from collections.abc import Callable, Mapping
from contextlib import ExitStack
from hashlib import sha256
from uuid import UUID, uuid4

from cortexidentity import Authority, Principal
from cortexmemory import Fact, Unavailable
from cortexmemory.service import Device, Request, Service
from cortexmemory.service import Policy as MemoryPolicy
from cortexpolicy import DomesticScope, Grant, Policy
from cortexpolicy.host import (
    checked_read,
    delivery_rights,
    memory_rights,
    revoke_person,
)

from .google_private import GooglePhone, Resource
from .humour import SOURCE, Learning, Reaction, Style
from .live import MiniSensors
from .perception import Cue, Observation, detect
from .personality import JARVIS, NEUTRAL, OWNER, Personality, Preferences

_CAPTURE_ERRORS = (
    ImportError,
    OSError,
    RuntimeError,
    LookupError,
    ValueError,
    TypeError,
    AttributeError,
    Unavailable,
)


def _marker(person: str) -> str:
    return f"{SOURCE} {sha256(person.encode()).hexdigest()} "


def configure_resident(
    grant: Grant,
    policy: Policy,
    memory: Service,
    *,
    recording: bool = False,
    inbox: bool = False,
) -> None:
    """Trusted host only. Replace both grants, invalidating memory sessions."""
    rights = MemoryPolicy(
        **memory_rights(grant),
        **delivery_rights(grant),
        recording=recording,
        inbox=inbox,
    )
    policy.revoke(grant.person)
    memory.configure(rights)
    policy.configure(grant)


class Robot:
    """Trusted single-threaded adapter. One instance per provisioned device."""

    def __init__(
        self,
        device: Device,
        key: str,
        auth: Authority,
        policy: Policy,
        memory: Service,
        *,
        owner_id: str | None = None,
        preferences: Mapping[str, Preferences] | None = None,
    ) -> None:
        self.device = device
        self._owner_id = owner_id
        self._preferences = preferences if preferences is not None else {}
        self._key = key
        self._auth = auth
        self._rules = policy
        self._memory = memory
        self._request: Request
        self.reset()

    def revoke_person(self, person: str) -> None:
        """Trusted administrator only. Invalidate this resident across both sites."""
        revoke_person(person, self._rules, self._auth, self._memory)

    def reset(self) -> None:
        """Invalidate the previous speaker and return to public dialogue."""
        self._pending: tuple[str, Learning, tuple[UUID, int] | None] | None = None
        self._cue: Cue = "uncertain"
        d = self.device
        self._auth.end(d.name)
        self._request = self._memory.start(d.name, self._key, d.site)
        self._token = self._auth.start(d.name, d.site)

    def simulate_phone(self, person: str) -> None:
        """Simulate trusted phone validation. Never expose as a voice tool."""
        self.reset()
        request = self._memory.elevate(self._request, person)
        self._token = self._auth.verify(self.device.name, self._token, person)
        self._request = request

    def _principal(self) -> Principal:
        return self._auth.resolve(self.device.name, self._token)

    @property
    def personality(self) -> Personality:
        """Expose the same immutable identity on each site."""
        return JARVIS

    def _speaker(self) -> tuple[bool, Preferences]:
        try:
            person = self._principal().person
        except PermissionError:
            person = None
        if person is None:
            return False, NEUTRAL
        owner = person == self._owner_id
        return owner, self._preferences.get(person, OWNER if owner else NEUTRAL)

    def _learning(
        self, p: Principal
    ) -> tuple[Learning | None, tuple[UUID, int] | None]:
        if not p.person or not self._rules.allows(p, "read", "shared", origin=p.site):
            raise PermissionError
        marker = _marker(p.person)
        with checked_read(
            self._rules, self._auth, self.device.name, self._token, "shared"
        ):
            results = self._memory.search(
                self._request, marker, scope="shared", limit=100
            )
        if len(results) == 100:
            raise PermissionError
        matches = [
            m
            for m in results
            if m.scope == "shared" and m.owner == p.person and m.fact.source == SOURCE
        ]
        if not matches:
            return None, None
        if len(matches) != 1 or not self._rules.allows(
            self._principal(), "read", "shared", origin=matches[0].site
        ):
            raise PermissionError
        item = matches[0]
        if not item.fact.text.startswith(marker):
            raise PermissionError
        state = Learning.model_validate_json(item.fact.text.removeprefix(marker))
        return state, (item.id, item.version)

    def introduce(self) -> str:
        """Only the current session can rate this introduction."""
        previous, cue = self._pending, self._cue
        self._cue = "uncertain"
        self._pending = None
        token = self._token
        _, profile = self._speaker()
        try:
            p = self._principal()
            state, revision = self._learning(p)
            if p.person:
                state = state or Learning(style=profile.humour)
                self._pending = (p.person, state, revision)
                if previous == self._pending and state.style != "none":
                    if cue == "downturned":
                        self._pending = None
                        return self.personality.introduction()
                    if cue in ("smile", "laugh"):
                        return self.personality.encore(state.style)
                profile = profile.model_copy(update={"humour": state.style})
        except (PermissionError, Unavailable, ValueError):
            if token != self._token:
                return self.personality.introduction()
            _, profile = self._speaker()
        return self.personality.introduction(profile)

    def present_live(
        self,
        play: Callable[[str], None],
        sensors: MiniSensors,
        *,
        consent_and_presence: Callable[[Device, str], bool],
    ) -> Cue:
        """One turn. The trusted host checks ongoing consent and sole presence."""
        with ExitStack() as stack:
            sample: Callable[[], Observation] = Observation

            def prepare_and_play(line: str) -> None:
                nonlocal sample
                pending = self._pending
                if pending is None or pending[1].style == "none":
                    play(line)
                    return

                def allowed() -> bool:
                    if pending is None or self._pending is not pending:
                        return False
                    p = self._principal()
                    return (
                        p.person == pending[0]
                        and consent_and_presence(self.device, pending[0]) is True
                        and self._pending is pending
                        and self._learning(p)[1] == pending[2]
                    )

                try:
                    sample = sensors.prepare(stack, self.device, allowed)
                except _CAPTURE_ERRORS:
                    stack.close()
                try:
                    valid = (
                        self._pending is pending
                        and self._principal().person == pending[0]
                        and self._learning(self._principal())[1] == pending[2]
                    )
                except (PermissionError, Unavailable, ValueError):
                    valid = False
                if not valid:
                    stack.close()
                    sample = Observation
                    play(self.personality.introduction())
                    return
                play(line)

            def observe() -> Observation:
                try:
                    return sample()
                except _CAPTURE_ERRORS:
                    return Observation()

            return self.present_and_observe(prepare_and_play, observe, consent=True)

    def present_and_observe(
        self,
        play: Callable[[str], None],
        sample: Callable[[], Observation],
        *,
        consent: bool = False,
    ) -> Cue:
        """Trusted synchronous host. Play to completion before sampling."""
        line = self.introduce()
        pending = self._pending
        play(line)
        if consent is not True or not pending or pending[1].style == "none":
            return "uncertain"

        def current() -> bool:
            if pending is None or self._pending is not pending:
                return False
            try:
                p = self._principal()
                return p.person == pending[0] and self._learning(p)[1] == pending[2]
            except (PermissionError, Unavailable, ValueError):
                return False

        if not current():
            return "uncertain"
        observation = sample()
        if observation.attributed is not True or not current():
            return "uncertain"
        self._cue = detect(observation.samples, observation.baseline, observation.faces)
        return self._cue

    def _write_profile(
        self,
        confirmed_shared: bool,
        *,
        reaction: Reaction | None = None,
        state: Learning | None = None,
    ) -> None:
        p = self._principal()
        if (
            confirmed_shared is not True
            or not p.person
            or not self._rules.allows(p, "create", "shared", origin=p.site)
        ):
            raise PermissionError
        _, revision = self._learning(p)
        if reaction is not None:
            pending = self._pending
            if not pending or pending[0] != p.person or pending[2] != revision:
                raise PermissionError
            state = pending[1].react(reaction)
        if revision and not self._rules.allows(
            self._principal(),
            "delete" if state is None else "correct",
            "shared",
            owner=p.person,
        ):
            raise PermissionError
        if state is None:
            if revision:
                self._memory.forget(self._request, *revision, confirmed=True)
        else:
            fact = Fact(source=SOURCE, text=_marker(p.person) + state.model_dump_json())
            if revision:
                self._memory.correct(self._request, *revision, fact, confirmed=True)
            else:
                self._memory.create(
                    self._request, fact, uuid4(), scope="shared", confirmed=True
                )
        self._pending = None
        self._cue = "uncertain"

    def set_humour(self, style: Style, *, confirmed_shared: bool = False) -> None:
        self._write_profile(confirmed_shared, state=Learning(style=style))

    def react(self, reaction: Reaction, *, confirmed_shared: bool = False) -> None:
        if reaction not in ("like", "dislike", "stop"):
            raise ValueError("Invalid reaction")
        self._write_profile(confirmed_shared, reaction=reaction)

    def forget_humour(self, *, confirmed_shared: bool = False) -> None:
        self._write_profile(confirmed_shared)

    def greet(self) -> str:
        """Use the current speaker's preferred address at either site."""
        place = "Belgique" if self.device.site == "BE" else "Pologne"
        owner, profile = self._speaker()
        return self.personality.greeting(place, owner=owner, preferences=profile)

    def private_link(
        self,
        broker: GooglePhone,
        resource: Resource,
        *,
        phone_user: str,
        confirmed: bool = False,
    ) -> str:
        """Trusted phone host only. Never accept phone_user from a voice request."""
        return broker.begin(
            self.device.name,
            self._token,
            resource,
            phone_user=phone_user,
            confirmed=confirmed,
        )

    def agenda(self) -> str:
        """Decline private calendar queries regardless of owner presence."""
        return self.personality.refusal

    def remember(
        self,
        fact: Fact,
        operation: UUID,
        scope: DomesticScope,
        *,
        confirmed: bool = False,
    ) -> UUID:
        """Deposit an explicitly confirmed household note."""
        p = self._principal()
        if (
            fact.source == SOURCE
            or confirmed is not True
            or not self._rules.allows(p, "create", scope, origin=p.site)
        ):
            raise PermissionError
        return self._memory.create(
            self._request, fact, operation, scope=scope, confirmed=True
        ).id

    def check_share(self, key: UUID, expected: int, *, confirmed: bool = False) -> None:
        """Trusted check for one owned home revision. Never publish or speak."""
        with checked_read(
            self._rules,
            self._auth,
            self.device.name,
            self._token,
            "home",
            origin=self.device.site,
        ) as p:
            # Policy permits only self-owned items. Memory verifies the actual owner.
            if confirmed is not True or not self._rules.allows(
                p, "share", "home", origin=p.site, owner=p.person, destination="shared"
            ):
                raise PermissionError
            self._memory.check_share(self._request, key, expected, confirmed=True)

    def recall(self, query: str, scope: DomesticScope) -> list[str]:
        """Prepare scoped text and provenance for immediate simulated output."""
        with checked_read(
            self._rules,
            self._auth,
            self.device.name,
            self._token,
            scope,
            origin=self.device.site,
        ):
            notes = self._memory.search(self._request, query, scope=scope, limit=100)
            lines = [
                f"{m.fact.text} ({m.site}, {m.fact.source})"
                for m in notes
                if m.fact.source != SOURCE
                and m.scope == scope
                and self._rules.allows(
                    self._principal(), "read", m.scope, origin=m.site
                )
            ]
        return lines
