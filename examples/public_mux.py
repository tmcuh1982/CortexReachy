"""Opt-in loopback CortexMux v2 adapter. The browser never supplies a prompt."""

import os
import re
import stat
import tomllib
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field

PROMPT = "En français, invente une salutation amusante pour deux robots fictifs, en une phrase."
ROOT = Path(__file__).resolve().parents[1]


class MuxConfig(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, hide_input_in_errors=True, frozen=True
    )
    port: int = Field(ge=1024, le=65535)
    alias: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,80}$")
    physical_model: str = Field(min_length=1, max_length=256)
    binding_id: str = Field(pattern="^[0-9a-f]{64}$")
    token_file: str = Field(min_length=1, repr=False)

    def token(self):
        path = Path(self.token_file).expanduser()
        if not path.is_absolute() or path.resolve().is_relative_to(ROOT):
            raise ValueError
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
            ):
                raise PermissionError
            value = stream.read(4097).strip()
            if not re.fullmatch(rb"[!-~]{1,4095}", value):
                raise ValueError
            return value.decode("ascii")


def load_config(path, web_port):
    if path.resolve().is_relative_to(ROOT):
        raise ValueError
    config = MuxConfig.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    if config.port == web_port:
        raise ValueError
    config.token()
    return config


async def greeting(config, transport=None):
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{config.port}/v1/",
        headers={"Authorization": "Bearer " + config.token()},
        trust_env=False,
        follow_redirects=False,
        timeout=15,
        transport=transport,
    ) as client:
        catalog = (await client.get("models")).raise_for_status().json()
        (item,) = [m for m in catalog["data"] if m["id"] == config.alias]
        if (
            item["binding_id"] != config.binding_id
            or item["physical_model"] != config.physical_model
            or "structured" not in item["operations"]
            or item["capture_private"] is not False
        ):
            raise ValueError
        body = {
            "model": config.alias,
            "binding_id": config.binding_id,
            "prompt": PROMPT,
            "json_schema": {
                "type": "object",
                "properties": {"answer": {"type": "string"}},
                "required": ["answer"],
                "additionalProperties": False,
            },
            "max_tokens": min(128, item["max_tokens"]),
            "strict_json_schema": item["strict_json_schema"],
        }
        profile = item["structured_profile"]
        if profile:
            body["behavior_profile"] = f"{profile['id']}@{profile['revision']}"
        if False in item["structured_think"]:
            body["think"] = False
        result = (await client.post("structured", json=body)).raise_for_status().json()
        audit = result["audit"]
        if (
            result["model"] != config.alias
            or audit["binding_id"] != config.binding_id
            or audit["identity_verified"] is not True
            or audit["reported_model"] != config.physical_model
            or audit["terminal"] != "success"
            or audit["finish_reason"] != "stop"
        ):
            raise ValueError
        parsed = result["parsed"]
        answer = parsed["answer"]
        if (
            set(parsed) != {"answer"}
            or not isinstance(answer, str)
            or not 1 <= len(answer.strip()) <= 400
            or "<" in answer
            or not answer.isprintable()
        ):
            raise ValueError
        return answer.strip()
