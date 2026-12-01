"""Extra WLED controllers next to the main one (pure helpers, shared by the light service and tests).

Every extra controller shows the status colors and the start-up animation; one with effects=True
also plays the effects and the dart pulse. The main controller is never slowed down by an extra one:
the light service sends to extras separately, over HTTP, and only logs when one does not answer."""
import copy


def targets(extras, effects=False):
    """The extra controllers a command goes to: all for status colors, only effects=True ones for effects."""
    return [e for e in extras if e["effects"] or not effects]


def resized(command, count):
    """The same WLED state for a controller with `count` LEDs: every segment that spans the whole
    strip of the main controller (start 0 with a stop) spans this controller's strip instead."""
    command = copy.deepcopy(command)
    for segment in command.get("seg", []):
        if segment.get("start") == 0 and "stop" in segment:
            segment["stop"] = count
    return command
