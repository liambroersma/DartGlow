import asyncio
import json
import aiohttp
from aiohttp import web
from pathlib import Path

from awled.config import load, led_count, ROOT, color_label
from awled.pulse import dart_count, dart_landed, pulse_commands
from awled.engine import MatchTracker, build_effect, describe, log_line, structure
CFG = load(ready=True)
BOARD_ID = CFG["board_id"]
WLED_IP = CFG["wled_ip"]
TOKEN_FILE = Path.home() / ".config/darts-caller/tokens.json"
BASE = "https://api.autodarts.com"
PORT = 8088

COLORS = CFG["colors"]
BOOT_COLOR = CFG["boot_color"]

async def get_json(session, url, cloud=False):
    headers = {"Accept": "application/json"}
    if cloud:
        tokens = json.loads(TOKEN_FILE.read_text())
        headers["Authorization"] = "Bearer " + tokens["access_token"]

    async with session.get(url, headers=headers) as response:
        response.raise_for_status()
        return await response.json()

match_cache = None
match_cache_until = 0.0

WS_URL = "wss://api.autodarts.com/ms/v0/subscribe"
SYNC_INTERVAL = CFG["sync_interval"]
FALLBACK_INTERVAL = CFG["fallback_interval"]
RECONNECT_INTERVAL = CFG["reconnect_interval"]

cloud_result = (None, "Match status unknown")
match_hooks = []  # DartGlow effects read the same match states (only when enabled)
cloud_valid_until = 0.0

def publish_player(result, ttl=20):
    global cloud_result, cloud_valid_until
    cloud_result = result
    cloud_valid_until = (
        asyncio.get_running_loop().time() + ttl
    )

def publish_unknown():
    publish_player((None, "Match status unknown"))

def publish_match(data, ttl=20):
    for hook in match_hooks:
        hook(data)

    players = data["players"]
    position = int(data["player"])

    if not 0 <= position < len(players):
        publish_unknown()
        return

    player = players[position]

    publish_player((
        player.get("boardId") == BOARD_ID,
        player.get("name", "Unknown")
    ), ttl)

async def read_match_id(session):
    board = await get_json(
        session,
        f"{BASE}/bs/v0/boards/{BOARD_ID}",
        True
    )
    return board["matchId"] or None

async def read_match(session, match_id, ttl=20):
    if not match_id:
        publish_player((True, "No match"), ttl)
        return

    data = await get_json(
        session,
        f"{BASE}/gs/v0/matches/{match_id}/state",
        True
    )
    publish_match(data, ttl)

async def get_player(session, fresh=False):
    if asyncio.get_running_loop().time() >= cloud_valid_until:
        return None, "Match status unknown"

    return cloud_result

async def cloud_socket(session):
    tokens = json.loads(TOKEN_FILE.read_text())
    headers = {
        "Authorization": "Bearer " + tokens["access_token"]
    }

    async with session.ws_connect(
        WS_URL,
        headers=headers,
        heartbeat=20
    ) as ws:

        print("Cloud WebSocket: CONNECTED", flush=True)

        current_match = None
        loop = asyncio.get_running_loop()

        async def subscribe(channel, topic, action="subscribe"):
            await ws.send_json({
                "channel": channel,
                "topic": topic,
                "type": action
            })

        async def select_match(match_id):
            nonlocal current_match

            if match_id != current_match:
                publish_unknown()

                if current_match:
                    await subscribe(
                        "autodarts.matches",
                        current_match + ".state",
                        "unsubscribe"
                    )

                current_match = match_id

                if current_match:
                    await subscribe(
                        "autodarts.matches",
                        current_match + ".state"
                    )
                    print(
                        "Live match connected",
                        flush=True
                    )

            await read_match(session, current_match)

        await subscribe(
            "autodarts.boards",
            BOARD_ID + ".matches"
        )

        await select_match(await read_match_id(session))
        next_sync = loop.time() + SYNC_INTERVAL

        while not ws.closed:

            if loop.time() >= next_sync:
                await select_match(
                    await read_match_id(session)
                )
                next_sync = loop.time() + SYNC_INTERVAL

            try:
                remaining = max(
                    0.1, next_sync - loop.time()
                )

                msg = await asyncio.wait_for(
                    ws.receive(),
                    timeout=remaining
                )

            except asyncio.TimeoutError:
                continue

            if msg.type in (
                aiohttp.WSMsgType.CLOSED,
                aiohttp.WSMsgType.CLOSE,
                aiohttp.WSMsgType.ERROR
            ):
                break

            if msg.type != aiohttp.WSMsgType.TEXT:
                continue

            try:
                message = json.loads(msg.data)
            except ValueError:
                continue

            if not isinstance(message, dict):
                continue

            data = message.get("data")

            if not isinstance(data, dict):
                continue

            channel = message.get("channel")

            if channel == "autodarts.boards":
                event = data.get("event")
                match_id = data.get("id")

                if event == "start" and match_id:
                    await select_match(match_id)

                elif event in ("finish", "delete"):
                    if match_id == current_match:
                        await select_match(None)

            elif channel == "autodarts.matches":
                if current_match and data.get("id") == current_match:
                    if "players" in data and "player" in data:
                        publish_match(data)

async def cloud_worker(session):
    loop = asyncio.get_running_loop()

    while True:
        try:
            await cloud_socket(session)

        except asyncio.CancelledError:
            raise

        except Exception as e:
            print(
                "Cloud WebSocket:",
                type(e).__name__,
                getattr(e, "status", ""),
                flush=True
            )

        publish_unknown()

        print("HTTP fallback active", flush=True)

        retry_at = loop.time() + RECONNECT_INTERVAL

        while loop.time() < retry_at:
            try:
                match_id = await read_match_id(session)
                await read_match(session, match_id, ttl=5)

            except Exception as e:
                publish_unknown()
                print(
                    "Cloud API:",
                    type(e).__name__,
                    getattr(e, "status", ""),
                    flush=True
                )

            await asyncio.sleep(FALLBACK_INTERVAL)

latest_darts = None

async def get_mode(session, fresh=False):
    global latest_darts
    try:
        local = await get_json(
            session, "http://127.0.0.1:3180/api/state"
        )
    except Exception:
        latest_darts = None
        return "ORANJE", "Board unreachable"

    latest_darts = dart_count(local)
    status = local.get("status")

    if not local.get("connected"):
        return "ORANJE", "Board disconnected"

    if status == "calibrating":
        return "PAARS", "Calibration"

    if not local.get("running"):
        return "ORANJE", "Board stopped"

    # V3.1 takeout-fix
    is_local, name = await get_player(session, fresh)

    if status == "takeoutInProgress":
        if is_local is False:
            return "BLAUW", name
        return "GEEL", "Takeout detected"

    if is_local is None:
        return "GEEL", name

    if not is_local:
        return "BLAUW", name

    if status in ("throw", "takeout"):
        return "GROEN", name

    return "GEEL", name + " / " + str(status)


def color_command(color):
    return {
        "on": True,
        "bri": CFG["brightness"],
        "transition": 0,
        "seg": [{
            "id": 0,
            "start": 0,
            "stop": LED_COUNT,
            "fx": 0,
            "frz": False,
            "col": [COLORS[color]]
        }]
    }

def is_status_command(data):
    segments = data.get("seg", [])

    if isinstance(segments, dict):
        segments = [segments]

    if not isinstance(segments, list) or len(segments) != 1:
        return False

    seg = segments[0]

    if str(seg.get("fx")) != "0":
        return False

    colors = seg.get("col", [])

    if not colors or not isinstance(colors[0], list):
        return False

    rgb = tuple(colors[0][:3])

    return rgb in (
        (0, 255, 0),
        (255, 255, 0),
        (255, 0, 0),
        (0, 0, 255),
        (104, 211, 145),
        (252, 211, 77),
        (237, 137, 54),
        (214, 188, 250),
        (99, 179, 237)
    )

LED_COUNT = led_count(CFG)
BOOT_SPEED = CFG["boot_speed"]
BOOT_INTENSITY = CFG["boot_intensity"]

ROOT.mkdir(parents=True, exist_ok=True)
STARTUP_MARKER = ROOT / ".startup-animation-boot"
BOOT_ID = Path("/proc/sys/kernel/random/boot_id").read_text().strip()

boot_pending = (
    not STARTUP_MARKER.exists()
    or STARTUP_MARKER.read_text().strip() != BOOT_ID
)

boot_clients = set()

async def boot_send(session, command):
    async with session.post(
        f"http://{WLED_IP}/json/state",
        json=command
    ) as response:
        response.raise_for_status()
        await response.read()

async def boot_lighting(session):
    global boot_pending

    if not boot_pending:
        return

    effect = None
    last_error = None
    ready_since = None
    ready_candidate = None
    loop = asyncio.get_running_loop()

    print("Waiting for Autodarts: boot mode", flush=True)

    while boot_pending:
        try:
            if effect is None:
                effects = await get_json(
                    session, f"http://{WLED_IP}/json/eff"
                )

                effect = next(
                    (i for i, name in enumerate(effects)
                     if name.lower().strip() == CFG["boot_effect"].lower().strip()),
                    None
                )

                if effect is None:
                    effect = next(
                        (i for i, name in enumerate(effects)
                         if name.lower().strip() == "meteor"),
                        0
                    )

            state = await get_json(
                session, f"http://{WLED_IP}/json/state"
            )

            segment = next(
                (s for s in state.get("seg", [])
                 if s.get("id") == 0),
                {}
            )

            current_color = (segment.get("col") or [[]])[0][:3]

            if (
                not state.get("on")
                or state.get("bri") != CFG["brightness"]
                or segment.get("fx") != effect
                or segment.get("stop") != LED_COUNT
                or segment.get("frz")
                or current_color != BOOT_COLOR
            ):
                await boot_send(session, {
                    "on": True,
                    "bri": CFG["brightness"],
                    "transition": 0,
                    "seg": [{
                        "id": 0,
                        "start": 0,
                        "stop": LED_COUNT,
                        "on": True,
                        "frz": False,
                        "fx": effect,
                        "sx": BOOT_SPEED,
                        "ix": BOOT_INTENSITY,
                        "pal": 0,
                        "col": [
                            BOOT_COLOR,
                            [0, 0, 0],
                            [0, 0, 0]
                        ]
                    }]
                })

                print("Light purple boot animation active", flush=True)

            candidate = None

            if boot_clients:
                local = await get_json(
                    session, "http://127.0.0.1:3180/api/state"
                )

                own, _ = await get_player(session)
                status = local.get("status")

                if (
                    local.get("connected")
                    and own is not None
                    and status != "calibrating"
                ):
                    mode, name = await get_mode(session)

                    valid = (
                        (status in ("throw", "takeout")
                         and mode in ("GROEN", "BLAUW"))
                        or (status == "stopped"
                            and mode == "ORANJE")
                        or (status == "takeoutInProgress" and mode in ("GEEL", "BLAUW"))
                        or (status == "error"
                            and mode in ("GEEL", "ORANJE"))
                    )

                    if valid:
                        candidate = (status, mode)

            if candidate != ready_candidate:
                ready_candidate = candidate
                ready_since = loop.time() if candidate else None

            if (
                candidate is not None
                and ready_since is not None
                and (
                    status == "error"
                    or loop.time() - ready_since >= CFG["boot_ready_seconds"]
                )
            ):
                command = color_command(mode)
                command["seg"][0].update({
                    "sx": 128,
                    "ix": 128,
                    "pal": 0
                })

                await boot_send(session, command)

                STARTUP_MARKER.write_text(BOOT_ID)
                boot_pending = False

                print(
                    f"Boot animation complete -> {color_label(mode)}",
                    flush=True
                )
                return

            last_error = None

        except asyncio.CancelledError:
            raise

        except Exception as e:
            ready_candidate = None
            ready_since = None
            error = type(e).__name__

            if error != last_error:
                print("Boot mode waiting:", error, flush=True)

            last_error = error

        await asyncio.sleep(2)

async def boot_context(app):
    task = asyncio.create_task(boot_lighting(app["session"]))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def websocket_handler(request):
    session = request.app["session"]

    async with session.ws_connect(f"ws://{WLED_IP}/ws", heartbeat=5) as upstream:
        downstream = web.WebSocketResponse()
        await downstream.prepare(request)
        boot_clients.add(id(downstream))

        lock = asyncio.Lock()
        last = None
        seen_darts = None
        reported_counts = False

        print("Darts-WLED connected", flush=True)

        async def pulse():
            down, up, wait = pulse_commands(
                CFG["brightness"], CFG["dart_pulse_depth"], CFG["dart_pulse_ms"]
            )
            try:
                async with lock:
                    await upstream.send_json(down)
                await asyncio.sleep(wait + 0.05)
                async with lock:
                    await upstream.send_json(up)
            except Exception:
                pass  # connection closed; the status color is resent on reconnect

        def watch_darts(mode):
            # Optional dart pulse: only during your own normal turn, never in boot mode.
            nonlocal seen_darts, reported_counts
            if not CFG["dart_pulse"]:
                return
            if mode == "GROEN" and not reported_counts:
                print("Dart pulse:", "board reports darts" if latest_darts is not None
                      else "board does not report darts; pulse unavailable", flush=True)
                reported_counts = True
            if mode == "GROEN" and dart_landed(seen_darts, latest_darts):
                asyncio.create_task(pulse())
            seen_darts = latest_darts if mode == "GROEN" else None

        async def refresh(fresh=False):
            if boot_pending:
                return "BOOT"
            nonlocal last
            mode, name = await get_mode(session, fresh)
            watch_darts(mode)
            current = (mode, name)

            if current != last:
                print(f"{name} -> {color_label(mode)}", flush=True)

                if last is None or last[0] != mode:
                    await upstream.send_json(color_command(mode))

                last = current

            return mode

        async def monitor():
            nonlocal last
            while True:
                async with lock:
                    await refresh()
                await asyncio.sleep(0.25)

        async def forward_commands():
            async for msg in downstream:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    continue

                try:
                    data = json.loads(msg.data)
                except ValueError:
                    continue

                if not isinstance(data, dict):
                    continue

                if set(data).issubset({"v", "lv"}):
                    await upstream.send_str(msg.data)
                    continue

                async with lock:
                    mode = await refresh(fresh=True)
                    if mode == "BOOT":
                        continue

                    if mode == "GROEN":
                        if is_status_command(data):
                            await upstream.send_json(color_command(mode))
                            print("Status color updated", flush=True)
                        else:
                            segments = data.get("seg", [])
                            if isinstance(segments, dict):
                                segments = [segments]
                            for segment in segments:
                                if isinstance(segment, dict):
                                    if segment.get("stop") == 90 and segment.get("start", 0) == 0 and segment.get("id", 0) == 0:
                                        segment["stop"] = LED_COUNT
                            await upstream.send_json(data)
                            print("Effect forwarded", flush=True)
                    else:
                        await upstream.send_json(color_command(mode))
                        print(
                            f"Effect blocked -> {color_label(mode)}",
                            flush=True
                        )

        async def forward_responses():
            async for msg in upstream:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    await downstream.send_str(msg.data)
                elif msg.type == aiohttp.WSMsgType.BINARY:
                    await downstream.send_bytes(msg.data)

        tasks = [
            asyncio.create_task(monitor()),
            asyncio.create_task(forward_commands()),
            asyncio.create_task(forward_responses())
        ]

        try:
            await asyncio.wait(
                tasks,
                return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(
                *tasks, return_exceptions=True
            )
            boot_clients.discard(id(downstream))
            await downstream.close()
            print("Connection closed", flush=True)

        return downstream

async def http_handler(request):
    session = request.app["session"]

    if request.method not in ("GET", "HEAD"):
        return web.Response(status=405)

    async with session.request(
        request.method,
        f"http://{WLED_IP}{request.rel_url}",
        allow_redirects=False
    ) as response:
        return web.Response(
            body=await response.read(),
            status=response.status,
            headers={
                "Content-Type": response.headers.get(
                    "Content-Type", "application/json"
                )
            }
        )

async def session_context(app):
    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(
            resolver=aiohttp.ThreadedResolver(),
            use_dns_cache=False
        ),
        
        timeout=aiohttp.ClientTimeout(total=5)
    ) as session:

        app["session"] = session
        worker = asyncio.create_task(cloud_worker(session))

        try:
            yield
        finally:
            worker.cancel()
            await asyncio.gather(
                worker,
                return_exceptions=True
            )


WLED_WATCHDOG_INTERVAL = CFG["watchdog_interval"]

async def wled_watchdog(session):
    last_error = None
    announced = False

    while True:
        try:
            state = await get_json(
                session,
                f"http://{WLED_IP}/json/state"
            )

            if not state.get("on") and not boot_pending:
                mode, name = await get_mode(session)
                await boot_send(session, color_command(mode))
                print(
                    f"WLED watchdog: lighting restored -> {color_label(mode)}",
                    flush=True
                )

            async with session.get(
                f"http://{WLED_IP}/win&NL=1&NT=0&NF=0"
            ) as response:
                response.raise_for_status()
                await response.read()

            if not announced or last_error is not None:
                print(
                    "WLED watchdog active: 10s heartbeat / 60s timeout",
                    flush=True
                )
                announced = True

            last_error = None

        except asyncio.CancelledError:
            raise

        except Exception as e:
            error = type(e).__name__
            if error != last_error:
                print("WLED watchdog waiting:", error, flush=True)
            last_error = error

        await asyncio.sleep(WLED_WATCHDOG_INTERVAL)

async def watchdog_context(app):
    task = asyncio.create_task(wled_watchdog(app["session"]))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def connection_recovery(session):
    loop = asyncio.get_running_loop()
    last_mode = None
    next_retry = None
    last_error = None

    while True:
        try:
            if boot_clients:
                last_mode = None
                next_retry = None

            else:
                if next_retry is None:
                    next_retry = loop.time() + 20

                if not boot_pending:
                    mode, name = await get_mode(session)

                    if mode != last_mode and not boot_clients:
                        await boot_send(
                            session, color_command(mode)
                        )
                        last_mode = mode
                        print(
                            f"Standalone status: {name} -> {color_label(mode)}",
                            flush=True
                        )

                if loop.time() >= next_retry:
                    next_retry = loop.time() + 30

                    await get_json(
                        session,
                        f"http://{WLED_IP}/json/state"
                    )

                    proc = await asyncio.create_subprocess_exec(
                        "systemctl", "--user", "is-active",
                        "--quiet", "awled-effects.service"
                    )

                    active = await proc.wait() == 0

                    if active and not boot_clients:
                        print(
                            "Restoring Darts-WLED connection",
                            flush=True
                        )

                        proc = await asyncio.create_subprocess_exec(
                            "systemctl", "--user", "--no-block",
                            "try-restart", "awled-effects.service"
                        )

                        await proc.wait()

            last_error = None

        except asyncio.CancelledError:
            raise

        except Exception as e:
            last_mode = None
            error = type(e).__name__

            if error != last_error:
                print(
                    "Connection recovery waiting:", error,
                    flush=True
                )

            last_error = error

        await asyncio.sleep(0.5)

async def recovery_context(app):
    task = asyncio.create_task(
        connection_recovery(app["session"])
    )
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

async def dartglow_effects(session):
    """DartGlow's own effects (Settings: effects by DartGlow). Replaces Darts-WLED: reads the
    Autodarts match states this proxy already receives, plays each moment's effect during your
    own turn, then returns to the status color. Status colors and the dart pulse keep working."""
    tracker = MatchTracker()
    names = None
    seen = {"line": None, "fields": None}
    loop = asyncio.get_running_loop()

    while True:
        try:
            async with session.ws_connect(f"ws://{WLED_IP}/ws", heartbeat=5) as upstream:
                lock = asyncio.Lock()
                state = {"mode": None, "until": 0.0, "seen": None, "reported": False}
                boot_clients.add("dartglow")
                print("DartGlow effects active", flush=True)

                async def send(command):
                    async with lock:
                        await upstream.send_json(command)

                async def pulse():
                    down, up, wait = pulse_commands(
                        CFG["brightness"], CFG["dart_pulse_depth"], CFG["dart_pulse_ms"]
                    )
                    try:
                        await send(down)
                        await asyncio.sleep(wait + 0.05)
                        await send(up)
                    except Exception:
                        pass

                def on_state(data):
                    # Name-free log for the system check: field names when they change, then numbers.
                    try:
                        fields = structure(data)
                        if fields != seen["fields"]:
                            seen["fields"] = fields
                            log_line(fields)
                        line = describe(data, BOARD_ID)
                        if line != seen["line"]:
                            seen["line"] = line
                            log_line(line)
                        moment = tracker.handle(data, BOARD_ID, CFG)
                    except Exception as e:
                        print("Match state skipped:", type(e).__name__, flush=True)
                        return
                    if moment:
                        log_line("moment: " + moment)
                        asyncio.create_task(play(moment))

                async def play(moment):
                    nonlocal names
                    if boot_pending or state["mode"] != "GROEN":
                        return
                    try:
                        if names is None:
                            names = await get_json(session, f"http://{WLED_IP}/json/eff")
                        command, seconds = build_effect(CFG["effects"][moment], names, CFG, LED_COUNT)
                        await send(command)
                    except Exception as e:
                        print("Effect skipped:", moment, type(e).__name__, flush=True)
                        return
                    state["until"] = loop.time() + seconds
                    print(f"Effect played: {moment} ({seconds}s)", flush=True)

                async def monitor():
                    while True:
                        if not boot_pending:
                            mode, name = await get_mode(session)
                            if CFG["dart_pulse"]:
                                if mode == "GROEN" and not state["reported"]:
                                    print("Dart pulse:", "board reports darts" if latest_darts is not None
                                          else "board does not report darts; pulse unavailable", flush=True)
                                    state["reported"] = True
                                effect_playing = state["until"] and loop.time() < state["until"]
                                if mode == "GROEN" and dart_landed(state["seen"], latest_darts) and not effect_playing:
                                    asyncio.create_task(pulse())
                                state["seen"] = latest_darts if mode == "GROEN" else None
                            if mode != state["mode"]:
                                state["until"] = 0.0  # a new status ends a running effect
                                await send(color_command(mode))
                                print(f"{name} -> {color_label(mode)}", flush=True)
                                state["mode"] = mode
                            elif state["until"] and loop.time() >= state["until"]:
                                state["until"] = 0.0
                                await send(color_command(mode))
                        await asyncio.sleep(0.25)

                async def listen():
                    async for msg in upstream:
                        if msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                            break

                tasks = [
                    asyncio.create_task(monitor()),
                    asyncio.create_task(listen())
                ]
                match_hooks.append(on_state)
                try:
                    await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    if on_state in match_hooks:
                        match_hooks.remove(on_state)
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)

        except asyncio.CancelledError:
            raise

        except Exception as e:
            print("DartGlow effects waiting:", type(e).__name__, flush=True)

        finally:
            boot_clients.discard("dartglow")

        await asyncio.sleep(5)

async def engine_context(app):
    task = None
    if CFG["effects_engine"] == "dartglow":
        task = asyncio.create_task(dartglow_effects(app["session"]))
    try:
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

app = web.Application()
app.cleanup_ctx.append(session_context)
app.cleanup_ctx.append(boot_context)
app.cleanup_ctx.append(watchdog_context)
app.cleanup_ctx.append(recovery_context)
app.cleanup_ctx.append(engine_context)
app.router.add_get("/ws", websocket_handler)
app.router.add_route("*", "/{path:.*}", http_handler)

print("WLED proxy with automatic Board ID filtering")
print("Listening on 127.0.0.1:8088")

if __name__ == "__main__":
    web.run_app(app, host="127.0.0.1", port=PORT, shutdown_timeout=3)
