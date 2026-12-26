"""Optional Reachy Mini and MediaPipe integration for the trusted host."""

from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import dataclass
from importlib import import_module
from math import hypot, isfinite
from pathlib import Path
from time import monotonic, sleep
from typing import Any

from cortexmemory.service import Device

from .perception import Mouth, Observation


@dataclass(frozen=True)
class Endpoint:
    device: Device
    host: str
    port: int = 8000


def _mouth(points: list[Any], w: int, h: int) -> Mouth:
    def xy(i: int) -> tuple[float, float]:
        return points[i].x * w, points[i].y * h

    x, y = xy(33)
    u, v = xy(263)
    dx, dy = u - x, v - y
    span = hypot(dx, dy)
    if span < 20 or dx < 0.85 * span:
        raise ValueError

    def level(i: int) -> float:
        a, b = xy(i)
        return ((b - y) * dx - (a - x) * dy) / (span * span)

    a, b = xy(61)
    c, d = xy(291)
    result = Mouth(
        level(61), level(291), (level(13) + level(14)) / 2, hypot(c - a, d - b) / span
    )
    if not result.valid():
        raise ValueError
    return result


def _face(media: Any, model: Any, mp: Any) -> Mouth:
    frame = media.get_frame()
    if frame is None:
        raise BlockingIOError
    h, w, _ = frame.shape
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame[:, :, ::-1].copy())
    faces = model.detect(image).face_landmarks
    if len(faces) != 1:
        raise ValueError
    return _mouth(faces[0], w, h)


def _pcm(chunk: Any, channels: int) -> list[float]:
    if chunk is None or not chunk.size:
        return []
    if chunk.ndim == 2:
        if chunk.shape[1] != channels:
            if chunk.shape[0] != channels:
                raise ValueError
            chunk = chunk.T
        chunk = chunk.mean(axis=1)
    elif chunk.ndim != 1 or channels != 1:
        raise ValueError
    samples: list[float] = chunk.tolist()
    if any(not isfinite(x) or abs(x) > 1 for x in samples):
        raise ValueError
    return samples


def _capture(
    media: Any, face: Callable[[], Mouth], baseline: Mouth, allowed: Callable[[], bool]
) -> Observation:
    rate = media.get_input_audio_samplerate()
    channels = media.get_input_channels()
    if not 8000 <= rate <= 96000 or not 1 <= channels <= 16 or not allowed():
        return Observation()
    faces: list[Mouth] = []
    audio: list[float] = []
    try:
        media.start_recording()
        start = monotonic()
        while True:
            elapsed = monotonic() - start
            if elapsed >= 2.2:
                break
            if len(faces) < 20 and elapsed >= len(faces) / 10:
                if elapsed - len(faces) / 10 > 0.095 or not allowed():
                    return Observation()
                faces.append(face())
            if len(audio) < 2 * rate:
                audio.extend(_pcm(media.get_audio_sample(), channels))
            if elapsed >= 2 and len(audio) >= 2 * rate:
                break
            sleep(0.005)
    finally:
        media.stop_recording()
    if len(faces) != 20 or not allowed():
        return Observation()
    pcm = ()
    if len(audio) >= 2 * rate:
        pcm = tuple(round(audio[i * rate // 16000] * 32767) for i in range(32000))
    return Observation(True, pcm, baseline, tuple(faces))


class MiniSensors:
    def __init__(self, endpoints: Mapping[str, Endpoint], model: Path):
        self._sites = dict(endpoints)
        self._model = model
        if len({(e.host.strip().lower(), e.port) for e in endpoints.values()}) != len(
            endpoints
        ):
            raise ValueError("Duplicate endpoint")
        for site, e in endpoints.items():
            if site != e.device.site or not e.host.strip() or not 1 <= e.port <= 65535:
                raise ValueError("Invalid endpoint")

    def prepare(
        self, stack: ExitStack, device: Device, allowed: Callable[[], bool]
    ) -> Callable[[], Observation]:
        endpoint = self._sites[device.site]
        if endpoint.device != device or not allowed():
            raise PermissionError
        mp = import_module("mediapipe")
        vision = mp.tasks.vision
        options = vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(self._model)),
            num_faces=2,
        )
        model = stack.enter_context(vision.FaceLandmarker.create_from_options(options))
        sdk = import_module("reachy_mini")
        if not allowed():
            raise PermissionError
        mini = stack.enter_context(
            sdk.ReachyMini(
                connection_mode="network",
                host=endpoint.host,
                port=endpoint.port,
                spawn_daemon=False,
            )
        )

        def face() -> Mouth:
            return _face(mini.media, model, mp)

        deadline = monotonic() + 2
        while allowed():
            try:
                baseline = face()
                break
            except BlockingIOError:
                if monotonic() >= deadline:
                    raise
                sleep(0.05)
        else:
            raise PermissionError
        return lambda: _capture(mini.media, face, baseline, allowed)
