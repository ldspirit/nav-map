"""The phone web page of one pack: served on this machine, or written as plain files."""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from . import pack as packs
from .area import MapDataError
from .routing import BIN, service_config

PAGE = Path(__file__).resolve().parents[2] / "map-page" / "src"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@contextmanager
def routing_service(pack: Path):
    """Runs the routing service of a verified pack. Gives the settings for a page program:
    they hold no database address and no secret."""
    with tempfile.TemporaryDirectory(prefix="nav-") as sockets:
        port = free_port()
        config = Path(sockets) / "routing.json"
        config.write_text(json.dumps(service_config(pack / packs.ROUTING, port, Path(sockets))))
        program = subprocess.Popen([BIN / "valhalla_service", config, "2"], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_for(port, program)
            yield program, {"PATH": os.environ["PATH"], "NAVMAP_PACK": str(pack),
                            "NAVMAP_ROUTING_URL": f"http://127.0.0.1:{port}"}
        finally:
            stop(program)


def wait_for(port: int, program: subprocess.Popen) -> None:
    for _ in range(100):
        if program.poll() is not None:
            break
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return
        except OSError:
            time.sleep(0.1)
    raise MapDataError("the routing service did not start")


def stop(program: subprocess.Popen) -> None:
    program.terminate()
    try:
        program.wait(10)
    except subprocess.TimeoutExpired:
        program.kill()


def checked(pack: Path) -> Path:
    # The real folder, so a refresh that switches versions does not change a running page.
    pack = pack.resolve(strict=True)
    packs.verify_pack(pack)
    return pack


def serve(pack: Path, port: int) -> int:
    """Runs until it is interrupted or one of the two programs stops."""
    def interrupt(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    try:
        with routing_service(checked(pack)) as (routing, settings):
            page = subprocess.Popen(["node", PAGE / "main.ts"], stdin=subprocess.DEVNULL,
                                    env={**settings, "NAVMAP_PORT": str(port)})
            try:
                while routing.poll() is None and page.poll() is None:
                    time.sleep(0.2)
                raise MapDataError("the routing service or the page stopped")
            finally:
                stop(page)
    except KeyboardInterrupt:
        return 0


def export_page(pack: Path, out: Path) -> None:
    """Writes the page as plain files with sample routes. It needs no server program.

    The files are written next to `out` and moved there when all of them exist, so that half
    a page is never taken for a page, whether the export failed or was interrupted.
    """
    if out.exists() and any(out.iterdir()):
        raise MapDataError(f"{out} is not empty")
    out = out.resolve()
    unfinished = out.with_name(f".{out.name}.unfinished")
    shutil.rmtree(unfinished, ignore_errors=True)
    try:
        with routing_service(checked(pack)) as (_, settings):
            result = subprocess.run(["node", PAGE / "export.ts"], stdin=subprocess.DEVNULL,
                                    env={**settings, "NAVMAP_OUT": str(unfinished)})
        if result.returncode != 0:
            raise MapDataError("the static page could not be written")
        if out.exists():
            out.rmdir()
        unfinished.rename(out)
    finally:
        shutil.rmtree(unfinished, ignore_errors=True)
