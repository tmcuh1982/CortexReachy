"""Private, sequential Google reads. Only the authenticated phone host calls this module."""

from base64 import urlsafe_b64encode
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from secrets import token_urlsafe
from time import monotonic
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
from cortexidentity import Authority
from pydantic import BaseModel, ConfigDict, Field, SecretStr

Resource = Literal["gmail", "calendar"]
SCOPES = {
    "gmail": "https://www.googleapis.com/auth/gmail.metadata",
    "calendar": "https://www.googleapis.com/auth/calendar.events.owned.readonly",
}


class GoogleConfig(BaseModel):
    """Web client credentials supplied by the trusted host only."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    client_id: str = Field(min_length=1)
    secret: SecretStr = Field(min_length=1)
    redirect_uri: str


class PrivateResult(BaseModel):
    """Untrusted phone-only data. Never forward to voice, memory or models."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    unread: int | None = Field(default=None, ge=0, repr=False)
    event_start: str | None = Field(default=None, max_length=64, repr=False)
    title: str | None = Field(default=None, max_length=256, repr=False)


@dataclass(frozen=True, repr=False)
class _Attempt:
    person: str
    device: str
    token: str
    resource: Resource
    verifier: str
    expires: float


class GooglePhone:
    """Shared in-process broker. Caller authenticates phone users independently."""

    def __init__(
        self,
        auth: Authority,
        config: GoogleConfig,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        uri = urlsplit(config.redirect_uri)
        if (
            uri.scheme != "https"
            or not uri.hostname
            or uri.username
            or uri.fragment
            or uri.query
        ):
            raise ValueError("Dedicated HTTPS callback required")
        self._auth = auth
        self._config = config
        self._clock = clock
        self._transport = transport
        self._pending: dict[str, _Attempt] = {}
        self._links: dict[tuple[str, Resource], str] = {}

    def _check(self, a: _Attempt, phone_user: str) -> None:
        if (
            self._clock() >= a.expires
            or a.person != phone_user
            or self._auth.resolve(a.device, a.token).person != phone_user
        ):
            raise PermissionError

    def begin(
        self,
        device: str,
        token: str,
        resource: Resource,
        *,
        phone_user: str,
        confirmed: bool = False,
    ) -> str:
        """After explicit phone approval, issue a single-use PKCE authorization URL."""
        if confirmed is not True or not phone_user or resource not in SCOPES:
            raise PermissionError
        verifier = token_urlsafe(48)
        a = _Attempt(phone_user, device, token, resource, verifier, self._clock() + 60)
        self._check(a, phone_user)
        self._pending = {
            k: v
            for k, v in self._pending.items()
            if v.expires > self._clock()
            and (v.person, v.resource) != (phone_user, resource)
        }
        state = token_urlsafe(32)
        self._pending[state] = a
        challenge = (
            urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
        )
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
            {
                "client_id": self._config.client_id,
                "redirect_uri": self._config.redirect_uri,
                "response_type": "code",
                "access_type": "online",
                "prompt": "select_account",
                "scope": "openid " + SCOPES[resource],
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )

    def unlink(self, phone_user: str, resource: Resource) -> None:
        """Remove this authenticated user's local link and pending approvals."""
        self._links.pop((phone_user, resource), None)
        self._pending = {
            k: v
            for k, v in self._pending.items()
            if (v.person, v.resource) != (phone_user, resource)
        }

    def finish(self, state: str, code: str, *, phone_user: str) -> PrivateResult:
        """Consume callback once. Return only to the independently verified phone."""
        a = self._pending.get(state)
        if not a or not code or a.person != phone_user:
            raise PermissionError
        del self._pending[state]
        self._check(a, phone_user)
        try:
            with httpx.Client(
                transport=self._transport,
                follow_redirects=False,
                trust_env=False,
                timeout=5,
            ) as client:
                data = (
                    client.post(
                        "https://oauth2.googleapis.com/token",
                        data={
                            "grant_type": "authorization_code",
                            "code": code,
                            "code_verifier": a.verifier,
                            "client_id": self._config.client_id,
                            "client_secret": self._config.secret.get_secret_value(),
                            "redirect_uri": self._config.redirect_uri,
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                scopes = set(data["scope"].split())
                if scopes != {"openid", SCOPES[a.resource]} or not data["access_token"]:
                    raise PermissionError
                client.headers["Authorization"] = "Bearer " + data["access_token"]
                sub = (
                    client.get("https://openidconnect.googleapis.com/v1/userinfo")
                    .raise_for_status()
                    .json()["sub"]
                )
                key = (phone_user, a.resource)
                if (
                    not isinstance(sub, str)
                    or not sub
                    or self._links.get(key, sub) != sub
                    or any(
                        owner != phone_user and linked == sub
                        for (owner, _), linked in self._links.items()
                    )
                ):
                    raise PermissionError
                self._check(a, phone_user)
                result = self._read(client, a.resource)
                self._check(a, phone_user)
                self._links[key] = sub
                return result
        except (
            httpx.HTTPError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            IndexError,
        ):
            pass
        raise PermissionError

    @staticmethod
    def _read(client: httpx.Client, resource: Resource) -> PrivateResult:
        if resource == "gmail":
            inbox = (
                client.get(
                    "https://gmail.googleapis.com/gmail/v1/users/me/labels/INBOX",
                    params={"fields": "messagesUnread"},
                )
                .raise_for_status()
                .json()
            )
            return PrivateResult(unread=inbox["messagesUnread"])
        events = (
            client.get(
                "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                params={
                    "singleEvents": "true",
                    "orderBy": "startTime",
                    "maxResults": 1,
                    "timeMin": datetime.now(UTC).isoformat(),
                    "fields": "items(start,summary)",
                },
            )
            .raise_for_status()
            .json()
        )
        if not events.get("items"):
            return PrivateResult()
        event = events["items"][0]
        start = event["start"]
        return PrivateResult(
            event_start=start.get("dateTime") or start["date"],
            title=event.get("summary", "")[:256],
        )
