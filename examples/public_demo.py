"""Standalone loopback demonstration. No sensors, profiles or external services."""

import asyncio
import json
from argparse import ArgumentParser
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import mujoco as mj
import numpy as np
import uvicorn
from cortexmemory import Store
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from jarvis_3d import CUES, actors
from jarvis_sim import synthetic
from public_mux import PROMPT, greeting, load_config

web = Path(__file__).parent / "public_web"
three = web / "node_modules/three/build"
assets = {
    "/": web / "index.html",
    "/app.js": web / "app.js",
    "/style.css": web / "style.css",
    "/three.module.js": three / "three.module.js",
    "/three.core.js": three / "three.core.js",
}

model = mj.MjModel.from_xml_path(
    str(
        distribution("reachy-mini").locate_file(
            "reachy_mini/descriptions/reachy_mini/mjcf/scene.xml"
        )
    )
)
ids = np.where(model.geom_group == 2)[0]
meshes = {}
parts = []
for i in ids:
    k = int(model.geom_dataid[i])
    if k < 0:
        raise ValueError("Missing visual mesh")
    if k not in meshes:
        a, b = model.mesh_vertadr[k], model.mesh_faceadr[k]
        meshes[k] = [
            model.mesh_vert[a : a + model.mesh_vertnum[k]]
            .flatten()
            .astype(float)
            .round(7)
            .tolist(),
            model.mesh_face[b : b + model.mesh_facenum[k]].flatten().tolist(),
        ]
    mat = model.geom_matid[i]
    parts.append(
        [k, (model.mat_rgba[mat] if mat >= 0 else model.geom_rgba[i])[:3].tolist()]
    )
geometry = json.dumps([meshes, parts], separators=(",", ":")).encode()


def application(port, site, mux=None):
    host = f"127.0.0.1:{port}"
    origin = f"http://{host}"
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    if mux is not None:
        busy = asyncio.Lock()

        @app.post("/greeting")
        async def generate(request: Request):
            if (
                request.headers.get("host") != host
                or request.headers.get("origin") != origin
                or request.headers.get("x-demo-action") != "greeting"
                or request.url.query
                or request.headers.get("content-length") != "0"
                or "transfer-encoding" in request.headers
            ):
                return Response(status_code=403)
            if busy.locked():
                return Response(status_code=429)
            async with busy:
                try:
                    answer = await asyncio.wait_for(greeting(mux), 20)
                except Exception:  # noqa: BLE001 - never disclose upstream errors
                    # No upstream details, prompts or tokens in errors or logs.
                    return Response(status_code=503)
            return Response(
                answer, media_type="text/plain", headers={"Cache-Control": "no-store"}
            )

    @app.get("/{path:path}")
    async def get(request: Request, path: str):
        if (
            request.headers.get("host") != host
            or request.headers.get("origin", origin) != origin
        ):
            return Response(status_code=403)
        if path == "geometry":
            return Response(geometry, media_type="application/json")
        if path == "settings":
            return {"site": site, **({"prompt": PROMPT} if mux else {})}
        asset = assets.get("/" + path)
        if asset is None:
            return Response(status_code=404)
        return FileResponse(
            asset,
            headers={
                "Content-Security-Policy": f"default-src 'self'; connect-src 'self' ws://{host}; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )

    @app.websocket("/scene")
    async def scene(ws: WebSocket):
        if ws.headers.get("host") != host or ws.headers.get("origin") != origin:
            await ws.close()
            return
        await ws.accept()
        try:
            await simulate(ws)
        except (PermissionError, ValueError):
            await ws.close(code=1008)
        except WebSocketDisconnect:
            pass

    return app


async def simulate(ws):
    with TemporaryDirectory() as folder, Store(Path(folder) / "simulation.db") as db:
        pair = actors(model, db)
        last = monotonic()
        active_until = last + 0.6
        while True:
            try:
                event = await asyncio.wait_for(
                    ws.receive(), 0.04 if monotonic() < active_until else None
                )
                if event["type"] == "websocket.disconnect":
                    return
                msg = event.get("text")
                if msg is None or len(msg) > 32:
                    await ws.close(code=1008)
                    return
            except TimeoutError:
                msg = None
            if msg is not None:
                if msg not in {
                    f"{i}:{c}"
                    for i in (0, 1)
                    for c in (*CUES, "hello", "intro", "agenda")
                }:
                    await ws.close(code=1008)
                    return
                active_until = monotonic() + 2.45
                i = int(msg[0])
                actor = pair[i]
                robot = actor.robot
                cue = msg[2:]
                if cue in CUES:
                    actor.cue = robot.present_and_observe(
                        lambda _: None, lambda cue=cue: synthetic(cue), consent=True
                    )
                    actor.start = actor.data.time
                    line = robot.introduce()
                else:
                    line = {
                        "hello": robot.greet,
                        "intro": robot.introduce,
                        "agenda": robot.agenda,
                    }[cue]()
                await ws.send_json([i, cue, line])
                await asyncio.sleep(0.025)
            now = monotonic()
            for actor in pair:
                actor.advance(actor.data.time + min(0.1, now - last))
            last = now
            await ws.send_bytes(
                np.stack(
                    [
                        np.column_stack((a.data.geom_xpos[ids], a.data.geom_xmat[ids]))
                        for a in pair
                    ]
                )
                .astype("<f4")
                .tobytes()
            )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--site", choices=("BE", "PL"), default="BE")
    parser.add_argument("--port", type=int, default=8797)
    parser.add_argument(
        "--mux-config", type=Path, help="Fichier TOML local hors dépôt, facultatif"
    )
    args = parser.parse_args()
    try:
        mux = load_config(args.mux_config, args.port) if args.mux_config else None
    except (OSError, ValueError, RuntimeError):
        parser.error(
            "Configuration CortexMux ou fichier de jeton invalide. Vérifier les droits et le port."
        )
    if not 1024 <= args.port <= 65535:
        parser.error("Port attendu entre 1024 et 65535")
    if not all(path.is_file() for path in assets.values()):
        parser.error(
            "Installer les ressources avec npm ci --prefix examples/public_web --ignore-scripts"
        )
    print(f"Ouvrir http://127.0.0.1:{args.port}/", flush=True)
    uvicorn.run(
        application(args.port, args.site, mux),
        host="127.0.0.1",
        port=args.port,
        proxy_headers=False,
        access_log=False,
        ws_max_size=64,
        ws_max_queue=4,
        log_level="warning",
    )
