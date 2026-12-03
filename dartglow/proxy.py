import asyncio
import json
import random
import aiohttp
from aiohttp import web
from pathlib import Path

from dartglow.config import load, led_count, ROOT, color_label, OFF
from dartglow import system
from dartglow.pulse import dart_count, dart_landed, pulse_commands
from dartglow.engine import MatchTracker, build_effect, describe, log_line, player_rgb, structure
from dartglow.extras import own_effect, resized, targets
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


def color_command(color, name=None):
    # A player's own "my turn" color (Settings: turn color per player) replaces green.
    rgb = player_rgb(color, name, CFG) or COLORS[color]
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
            "col": [rgb]
        }]
    }

LED_COUNT = led_count(CFG)
BOOT_SPEED = CFG["boot_speed"]
BOOT_INTENSITY = CFG["boot_intensity"]

ROOT.mkdir(parents=True, exist_ok=True)
STARTUP_MARKER = ROOT / ".startup-animation-boot"
BOOT_ID = system.boot_id()

boot_pending = (
    not STARTUP_MARKER.exists()
    or STARTUP_MARKER.read_text().strip() != BOOT_ID
)

boot_clients = set()

# ---------- extra WLED controllers (DartGlow, issue #7) ----------
# Sent over HTTP, separately from the main controller, so a missing extra never delays the main one.
EXTRAS = CFG["extra_wled"]
EXTRA_TIMEOUT = aiohttp.ClientTimeout(total=2)
extra_state = {"counts": {}, "names": {}, "errors": {}, "up": set(), "shown": None, "last": {},
               "locks": {n: asyncio.Lock() for n in range(1, len(EXTRAS) + 1)}}
background = set()


def spawn(coro):
    task = asyncio.create_task(coro)
    background.add(task)
    task.add_done_callback(background.discard)


def extra_report(number, error):
    # Numbered, not by address, like the rest of this log.
    if extra_state["errors"].get(number, "unknown") != error:
        extra_state["errors"][number] = error
        print(f"Extra WLED {number}: " + ("reachable" if error is None else "not answering (" + error + ")"), flush=True)


async def extra_count(session, extra):
    if extra["led_count"]:
        return extra["led_count"]
    if extra["ip"] not in extra_state["counts"]:
        async with session.get(f"http://{extra['ip']}/json/info", timeout=EXTRA_TIMEOUT) as response:
            response.raise_for_status()
            count = (await response.json())["leds"]["count"]
        if type(count) is not int or not 1 <= count <= 8192:
            raise ValueError("Invalid LED count")
        extra_state["counts"][extra["ip"]] = count
    return extra_state["counts"][extra["ip"]]


async def post_extra(session, number, extra, build, status=None):
    """status: the status command being sent (remembered, so the same color is not sent twice);
    None for effects and the pulse, after which the status color must be sent again."""
    # One lock per controller keeps commands in the order they were made (asyncio locks are FIFO).
    async with extra_state["locks"][number]:
        if status is not None and number in extra_state["up"] and extra_state["last"].get(number) == status:
            return  # already showing this color
        try:
            command = await build(extra)
            async with session.post(f"http://{extra['ip']}/json/state", json=command,
                                    timeout=EXTRA_TIMEOUT) as response:
                response.raise_for_status()
                await response.read()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            extra_state["up"].discard(number)
            extra_report(number, type(e).__name__)
            return
        extra_state["up"].add(number)
        extra_state["last"][number] = status
        extra_report(number, None)


async def mirror(session, command, effects=False):
    """Show a status color or start-up state (effects=False) on every extra controller, or the
    dart pulse (effects=True) only on those that play effects."""
    if not effects:
        extra_state["shown"] = command  # what a controller gets when it comes back

    async def build(extra):
        return resized(command, await extra_count(session, extra))

    await asyncio.gather(*(post_extra(session, number, extra, build, None if effects else command)
                           for number, extra in enumerate(EXTRAS, 1) if extra in targets(EXTRAS, effects)))


async def mirror_effect(session, moment, seed):
    async def build(extra):
        if extra["ip"] not in extra_state["names"]:
            async with session.get(f"http://{extra['ip']}/json/eff", timeout=EXTRA_TIMEOUT) as response:
                response.raise_for_status()
                extra_state["names"][extra["ip"]] = await response.json()
        command, _ = build_effect(own_effect(CFG, extra, moment), extra_state["names"][extra["ip"]], CFG,
                                  await extra_count(session, extra), rng=random.Random(seed))
        return command

    # The main controller's effect, or this controller's own one; none where it is "off".
    await asyncio.gather(*(post_extra(session, number, extra, build)
                           for number, extra in enumerate(EXTRAS, 1) if own_effect(CFG, extra, moment)))


async def extras_watchdog(session):
    # A controller that comes back (or was switched off) gets the current status color again.
    while True:
        for number, extra in enumerate(EXTRAS, 1):
            try:
                async with session.get(f"http://{extra['ip']}/json/state", timeout=EXTRA_TIMEOUT) as response:
                    response.raise_for_status()
                    state = await response.json()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                extra_state["up"].discard(number)
                extra_report(number, type(e).__name__)
                continue
            shown = extra_state["shown"]
            came_back = extra_state["errors"].get(number) is not None  # it did not answer before
            if shown and (came_back or not state.get("on")):
                extra_state["last"].pop(number, None)  # send it, even when it was sent before

                async def build(extra, shown=shown):
                    return resized(shown, await extra_count(session, extra))
                await post_extra(session, number, extra, build, shown)
        await asyncio.sleep(WLED_WATCHDOG_INTERVAL)


async def boot_send(session, command):
    if EXTRAS:
        spawn(mirror(session, command))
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
                command = color_command(mode, name)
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


async def session_context(app):
    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(
            resolver=aiohttp.ThreadedResolver(),
            use_dns_cache=False,
            ssl=system.tls_context()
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
                await boot_send(session, color_command(mode, name))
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
    tasks = [asyncio.create_task(wled_watchdog(app["session"]))]
    if EXTRAS:
        tasks.append(asyncio.create_task(extras_watchdog(app["session"])))
    try:
        yield
    finally:
        for task in [*tasks, *background]:
            task.cancel()
        await asyncio.gather(*tasks, *background, return_exceptions=True)


async def connection_recovery(session):
    # Status colors over HTTP while the WebSocket to WLED is down.
    last_mode = None
    last_error = None

    while True:
        try:
            if boot_clients:
                last_mode = None

            else:
                if not boot_pending:
                    mode, name = await get_mode(session)

                    shown = (mode, player_rgb(mode, name, CFG))
                    if shown != last_mode and not boot_clients:
                        await boot_send(
                            session, color_command(mode, name)
                        )
                        last_mode = shown
                        print(
                            f"Standalone status: {name} -> {color_label(mode)}",
                            flush=True
                        )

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
    """DartGlow's effects (replacing Darts-WLED since DartGlow plays them itself): reads the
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
                state = {"mode": None, "shown": None, "until": 0.0, "seen": None, "reported": False}
                boot_clients.add("dartglow")
                print("DartGlow effects active", flush=True)

                async def send(command):
                    async with lock:
                        await upstream.send_json(command)

                async def show(command):
                    # A status color: on the main controller over its WebSocket, and on every extra one.
                    if EXTRAS:
                        spawn(mirror(session, command))
                    await send(command)

                async def pulse():
                    down, up, wait = pulse_commands(
                        CFG["brightness"], CFG["dart_pulse_depth"], CFG["dart_pulse_ms"]
                    )
                    try:
                        if EXTRAS:
                            spawn(mirror(session, down, effects=True))
                        await send(down)
                        await asyncio.sleep(wait + 0.05)
                        if EXTRAS:
                            spawn(mirror(session, up, effects=True))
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
                        seed = random.random()  # the same random choice on every controller
                        # A moment can be "off" here and still play as an extra controller's own effect.
                        main = CFG["effects"][moment].strip().lower() != OFF
                        if main:
                            command, seconds = build_effect(CFG["effects"][moment], names, CFG, LED_COUNT,
                                                            rng=random.Random(seed))
                        if EXTRAS:
                            spawn(mirror_effect(session, moment, seed))
                        if not main:
                            print(f"Effect played: {moment} (extra lights only)", flush=True)
                            return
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
                            shown = (mode, player_rgb(mode, name, CFG))
                            if shown != state["shown"]:
                                state["until"] = 0.0  # a new status ends a running effect
                                await show(color_command(mode, name))
                                print(f"{name} -> {color_label(mode)}", flush=True)
                                state["mode"], state["shown"] = mode, shown
                            elif state["until"] and loop.time() >= state["until"]:
                                state["until"] = 0.0
                                await show(color_command(mode, name))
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
    task = asyncio.create_task(dartglow_effects(app["session"]))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

app = web.Application()
app.cleanup_ctx.append(session_context)
app.cleanup_ctx.append(boot_context)
app.cleanup_ctx.append(watchdog_context)
app.cleanup_ctx.append(recovery_context)
app.cleanup_ctx.append(engine_context)

print("DartGlow light service: status colors, effects and start-up animation")

if __name__ == "__main__":
    web.run_app(app, host="127.0.0.1", port=PORT, shutdown_timeout=3)
