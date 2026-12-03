"""Optional dart pulse: a short brightness dip on the ring when a dart lands."""


def dart_count(local):
    """Darts thrown this turn according to the local board, or None if not reported."""
    value = local.get("numThrows")
    if type(value) is int:
        return value
    throws = local.get("throws")
    if isinstance(throws, list):
        return len(throws)
    return None

def dart_landed(previous, current):
    return previous is not None and current is not None and current > previous

def pulse_commands(brightness, depth, ms):
    """A short dip in brightness: color and effect stay; WLED transitions are 100 ms units."""
    low = max(1, round(brightness * (100 - depth) / 100))
    down = max(1, round(ms * 0.35 / 100))
    up = max(1, round(ms * 0.65 / 100))
    return {"bri": low, "transition": down}, {"bri": brightness, "transition": up}, down / 10
