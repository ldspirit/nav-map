"""Run inside a network namespace with no way out: python m02_offline.py <pack>"""

import json
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from m02_tools import LANDMARKS, ROUTES, ask_route, check_connected, check_landmark, find, page

for address in (("1.1.1.1", 443), ("8.8.8.8", 53)):
    try:
        socket.create_connection(address, 3)
    except OSError as error:
        print(f"blocked: {address[0]} ({error.strerror})")
    else:
        sys.exit("the network is not blocked")
with page(Path(sys.argv[1])) as url:
    for landmark in LANDMARKS:
        check_landmark(find(url, landmark["query"]), landmark)
    milliseconds = []
    for a, b in ROUTES:
        started = time.perf_counter()
        route = ask_route(url, a, b)
        milliseconds.append(round((time.perf_counter() - started) * 1000))
        check_connected(route["line"], route["distance_m"], a["at"], b["at"])
print(json.dumps({"landmarks": len(LANDMARKS), "routes": len(ROUTES), "slowest_route_ms": max(milliseconds)}))
