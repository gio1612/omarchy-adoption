"""Input devices: discovery and what each raw evdev event means.

Every event is classified and dropped. What leaves this module is an event
record per bind press, pointer action or closed typing burst, sent to one
sink, plus per-key press counts through drain_key_counts. No key sequence,
coordinate or timestamp of a key is kept. Reading /dev/input/event* needs
the `input` group, never root.
"""

from __future__ import annotations

import asyncio
import contextlib
import glob
import os
import time
from collections.abc import Callable
from dataclasses import dataclass

import evdev
from audit_log import AuditLog
from evdev import ecodes as e
from events import BindPressed, BurstClosed, InputEvent, PointerMoved
from key_counts import KeyCounter, KeyCountKey, device_label
from keybinds import BindMatcher
from modifiers import ModifierState, is_modifier
from wpm import TypingTracker

RESCAN_INTERVAL_S = 20

# A device with all of these is a typing keyboard, not a power button or a
# "System Control" node.
_KEYBOARD_PROBE_KEYS = (e.KEY_A, e.KEY_S, e.KEY_SPACE)

_POINTER_BUTTONS = frozenset({
    e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE, e.BTN_SIDE, e.BTN_EXTRA, e.BTN_TOUCH,
})
_WHEEL = frozenset({e.REL_WHEEL, e.REL_HWHEEL, e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES})

# A touchpad finger counts as pointer motion once it travels this far, so a
# palm resting on the pad while typing does not. Millimetres, because devices
# disagree about units: this laptop's touchpad reports 12 per mm.
MOTION_STEP_MM = 1.0
_UNITS_PER_MM_UNKNOWN = 12


@dataclass(frozen=True)
class DeviceInfo:
    name: str
    keyboard: bool
    # (x, y) units per mm when the device is a touchpad, else None.
    trackpad: tuple[int, int] | None = None


@dataclass
class InputScan:
    total: int
    blocked: int
    # (path, open evdev.InputDevice, what it is); the caller closes them.
    devices: list[tuple[str, object, DeviceInfo]]


def _input_props(device) -> tuple[int, ...]:
    """The device's INPUT_PROP_* set, or () when python-evdev is too old to
    expose it (the caller falls back to a capability check)."""
    props = getattr(device, "input_props", None)
    if props is None:
        return ()
    try:
        return tuple(props() if callable(props) else props)
    except OSError:
        return ()


def _abs_resolution(device, code: int) -> int:
    """units/mm for one ABS axis; 0 when the device does not say."""
    try:
        return int(device.absinfo(code).resolution)
    except (OSError, AttributeError, TypeError, ValueError):
        return 0


def _trackpad_resolution(device, capabilities) -> tuple[int, int] | None:
    """(x_res, y_res) if `device` is a touchpad, else None.

    A touchscreen and a pen digitizer report the same multitouch axes. The
    kernel's answer is INPUT_PROP_POINTER ("moves a cursor somewhere else")
    vs INPUT_PROP_DIRECT ("you touch what you point at"), as in libinput.
    Tablets, joysticks and accelerometers report EV_ABS too: not touchpads."""
    if e.ABS_MT_POSITION_X not in capabilities.get(e.EV_ABS, ()):
        return None
    props = _input_props(device)
    if props:
        if e.INPUT_PROP_DIRECT in props or e.INPUT_PROP_POINTER not in props:
            return None
    elif e.BTN_TOOL_FINGER not in capabilities.get(e.EV_KEY, ()):
        # No INPUT_PROP_* to consult: a touchpad still advertises the
        # finger-count tools it can report, a touchscreen has BTN_TOUCH alone.
        return None
    return (_abs_resolution(device, e.ABS_X), _abs_resolution(device, e.ABS_Y))


def scan_inputs(skip: frozenset[str] = frozenset()) -> InputScan:
    """Opens every readable /dev/input/event* node not in `skip` that can
    carry keys or pointer motion. Blocking: run it off the event loop.

    `evdev.list_devices()` only returns nodes this process can open, so the
    blocked count comes from globbing the directory: a session locked out of
    every keyboard must not look like one with no keyboard attached."""
    all_paths = sorted(glob.glob("/dev/input/event*"))
    readable = set(evdev.list_devices())
    blocked = sum(1 for path in all_paths
                  if path not in readable and not os.access(path, os.R_OK))
    devices = []
    for path in sorted(readable - skip):
        try:
            device = evdev.InputDevice(path)
            # absinfo=False: with it, EV_ABS lists (code, AbsInfo) tuples and
            # no code membership test can match.
            capabilities = device.capabilities(absinfo=False)
            name = device.name
        except OSError:
            continue
        if e.EV_KEY not in capabilities and e.EV_REL not in capabilities:
            device.close()
            continue
        keys = capabilities.get(e.EV_KEY, ())
        devices.append((path, device, DeviceInfo(
            name, all(code in keys for code in _KEYBOARD_PROBE_KEYS),
            _trackpad_resolution(device, capabilities))))
    return InputScan(len(all_paths), blocked, devices)


class TrackpadMotion:
    """Turns a touchpad's primary-finger position (ABS_X / ABS_Y) into
    motion steps of MOTION_STEP_MM. Positions are compared and dropped."""

    def __init__(self, res_x: int = 0, res_y: int = 0) -> None:
        self._step = tuple((res or _UNITS_PER_MM_UNKNOWN) * MOTION_STEP_MM
                           for res in (res_x, res_y))
        self._last: list[int | None] = [None, None]

    def moved(self, code: int, value: int) -> bool:
        axis = 0 if code == e.ABS_X else 1 if code == e.ABS_Y else None
        if axis is None:
            return False
        last = self._last[axis]
        if last is not None and abs(value - last) < self._step[axis]:
            return False
        self._last[axis] = value
        return last is not None


class EvdevSource:
    """Reads every input device and reports to `sink`: a BindPressed for a
    keydown on a Hyprland bind, a PointerMoved for a click, wheel tick,
    touch or pointer motion, a BurstClosed when typing pauses."""

    def __init__(self, sink: Callable[[InputEvent], object], audit: AuditLog):
        self._sink = sink
        self._audit = audit
        self.binds = BindMatcher()
        self._typing = TypingTracker()
        self._key_counter = KeyCounter()
        self._modifiers = ModifierState()
        self._devices: dict[str, DeviceInfo] = {}
        self._trackpads: dict[str, TrackpadMotion] = {}
        self._readers: dict[str, asyncio.Task] = {}
        self._blocked = 0
        self._total = 0
        self._stop = False

    # ------------------------------------------------------------- devices

    def attach(self, path: str, info: DeviceInfo) -> None:
        self._devices[path] = info
        if info.trackpad is not None:
            self._trackpads[path] = TrackpadMotion(*info.trackpad)
        if self._audit.enabled:
            kinds = ("".join((" trackpad" if info.trackpad else "",
                              " keyboard" if info.keyboard else "")))
            self._audit.add(f"device:{path} name={info.name!r}{kinds}")

    def forget(self, path: str) -> None:
        """The node went away; whatever it held down is released."""
        self._devices.pop(path, None)
        self._trackpads.pop(path, None)
        self._modifiers.forget(path)

    def health(self) -> dict:
        """Input-access summary for the panel. `keyboards` is the one that
        matters: a session can open a power-button node and still see no
        keystroke at all."""
        return {
            "readable": len(self._devices),
            "blocked": self._blocked,
            "total": self._total,
            "keyboards": sum(info.keyboard for info in self._devices.values()),
        }

    def keyboard_labels(self) -> set[str]:
        """Labels of the keyboards plugged in right now, pressed or not."""
        return {device_label(info.name) for info in self._devices.values() if info.keyboard}

    async def run(self) -> None:
        while not self._stop:
            # Opening every node is tens of blocking syscalls: off the loop,
            # so a wedged node cannot stall input handling.
            try:
                scan = await asyncio.to_thread(scan_inputs, frozenset(self._devices))
            except OSError:
                scan = InputScan(self._total, self._blocked, [])
            self._total, self._blocked = scan.total, scan.blocked
            for path, device, info in scan.devices:
                if self._stop or path in self._devices:
                    device.close()
                    continue
                self.attach(path, info)
                self._readers[path] = asyncio.create_task(self._read(path, device))
            await asyncio.sleep(RESCAN_INTERVAL_S)

    def stop(self) -> None:
        self._stop = True
        for task in self._readers.values():
            task.cancel()

    async def _read(self, path: str, device) -> None:
        try:
            async for event in device.async_read_loop():
                self.feed(path, event)
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            self._readers.pop(path, None)
            self.forget(path)
            with contextlib.suppress(OSError):
                device.close()

    # -------------------------------------------------------------- events

    def feed(self, path: str, event) -> None:
        """Classifies one raw event from the node at `path`."""
        if event.type == e.EV_KEY:
            self._key(path, event.code, event.value)
        elif event.type == e.EV_REL:
            if event.code in _WHEEL and self._audit.enabled:
                self._audit.add(f"device:{path} mouse:wheel")
            self._sink(PointerMoved(time.monotonic()))
        elif event.type == e.EV_ABS:
            trackpad = self._trackpads.get(path)
            if trackpad is not None and trackpad.moved(event.code, event.value):
                self._sink(PointerMoved(time.monotonic()))
        elif event.type == e.EV_SYN and event.code == e.SYN_DROPPED:
            # The kernel lost events for this node, releases included.
            self._modifiers.forget(path)

    def _key(self, path: str, code: int, value: int) -> None:
        if value == 1 and path in self._devices:
            self._key_counter.on_press(device_label(self._devices[path].name), code,
                                       self._modifiers.heatmap_mods())
        self._modifiers.update(path, code, value)
        if value != 1 or is_modifier(code):
            return
        now = time.monotonic()
        if code in _POINTER_BUTTONS:
            if self._audit.enabled:
                self._audit.add(f"device:{path} mouse:click")
            self._sink(PointerMoved(now))
            return
        kinds = self.binds.classify(code, self._modifiers.hypr_mask())
        if kinds:
            if self._audit.enabled:
                self._audit.add(f"device:{path} bind:"
                                + ",".join(sorted(kind.value for kind in kinds)))
            self._sink(BindPressed(now, kinds))
        elif self._audit.enabled:
            self._audit.add(f"device:{path} key")
        burst = self._typing.on_press(code, self._modifiers.shortcut_held(), now, time.time())
        if burst is not None:
            self._sink(BurstClosed(burst))

    def check_idle(self) -> None:
        """Closes a typing burst the user has paused; call periodically."""
        burst = self._typing.check_idle(time.monotonic(), time.time())
        if burst is not None:
            self._sink(BurstClosed(burst))

    def flush_typing(self) -> None:
        """Closes whatever burst is open (shutdown)."""
        burst = self._typing.flush(time.time())
        if burst is not None:
            self._sink(BurstClosed(burst))

    def drain_key_counts(self) -> dict[KeyCountKey, int]:
        """Per-key press counts since the last drain (see key_counts)."""
        return self._key_counter.drain()
