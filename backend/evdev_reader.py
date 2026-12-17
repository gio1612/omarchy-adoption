"""Evdev device discovery and raw keyboard/mouse event classification.

Rescans for hot-plugged devices, classifies each event, and immediately
discards the raw evdev event after classification -- no event, timestamp or
key sequence is queued or persisted. The one thing kept per key code is a
press count (key_counts.KeyCounter): which key, with which modifiers held, on
which keyboard, how many times. Requires the running user to already be in
the `input` group (no root/setuid needed to read /dev/input/event*).

Optional audit logging: when `logging_enabled` is True, device discovery and
classifications are emitted to an `on_log` callback (wired by the daemon to a
transient in-memory log; nothing is persisted and no raw key codes /
coordinates are ever exposed -- only classification labels).
"""

from __future__ import annotations

import asyncio
import contextlib
import glob
import os
import time
from collections.abc import Callable

import evdev
from evdev import ecodes as e
from key_counts import KeyCounter, KeyCountKey, device_label
from keybinds import NavComboMatcher
from modifiers import ModifierState, is_modifier
from wpm import TypingBurst, TypingTracker

RESCAN_INTERVAL_S = 20

# Keys that identify a device as a real typing keyboard rather than a
# power button, lid switch, or "System Control" node. A laptop with no
# readable keyboard cannot measure anything, which is worth reporting
# loudly instead of silently showing "no data yet" forever.
_KEYBOARD_PROBE_KEYS = (
    getattr(e, "KEY_A", 30), getattr(e, "KEY_S", 31), getattr(e, "KEY_SPACE", 57),
)

_MOUSE_BUTTONS = frozenset({
    e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE, e.BTN_SIDE, e.BTN_EXTRA,
})

# Only deliberate pointer actions count as "mouse navigation": button clicks,
# wheel scrolls and two-finger trackpad scrolls. Pointer *motion* is
# deliberately excluded -- moving the cursor happens constantly for
# non-navigation reasons and would swamp the keyboard-vs-mouse split.
_MOUSE_WHEEL = frozenset({
    getattr(e, "REL_WHEEL", 8), getattr(e, "REL_HWHEEL", 11),
    getattr(e, "REL_WHEEL_HI_RES", 12), getattr(e, "REL_HWHEEL_HI_RES", 13),
})

# Multitouch (protocol B) trackpad axes. A two-finger scroll on a touchpad
# shows up as >=2 concurrently active ABS_MT tracking slots whose positions
# move together -- a deliberate scroll/gesture action, analogous to a physical
# mouse's REL_WHEEL. Single-finger cursor motion is deliberately excluded,
# consistent with the REL_X/REL_Y exclusion above.
_ABS_MT_SLOT = getattr(e, "ABS_MT_SLOT", 47)
_ABS_MT_TRACKING_ID = getattr(e, "ABS_MT_TRACKING_ID", 57)
_ABS_MT_POSITION_X = getattr(e, "ABS_MT_POSITION_X", 53)
_ABS_MT_POSITION_Y = getattr(e, "ABS_MT_POSITION_Y", 54)
_ABS_MT_TRACKING_ID_EMPTY = -1
_BTN_TOOL_FINGER = getattr(e, "BTN_TOOL_FINGER", 325)

# A touchpad and a touchscreen both report ABS_MT_POSITION_X, so multitouch
# capability alone does not make a device a pointer. The kernel's own answer
# is INPUT_PROP_POINTER ("moves a cursor somewhere else") vs INPUT_PROP_DIRECT
# ("you touch the thing you are pointing at"); libinput draws the same line.
# Without this check a laptop touchscreen and its pen digitizer both enrol as
# trackpads and every screen touch counts as mouse navigation.
_INPUT_PROP_POINTER = getattr(e, "INPUT_PROP_POINTER", 0)
_INPUT_PROP_DIRECT = getattr(e, "INPUT_PROP_DIRECT", 1)

# How far each finger must travel before a scroll chunk counts; each further
# chunk this size counts again, so both a quick flick and a long drag
# register without per-scanline noise.
#
# Millimetres, not device units, because devices disagree wildly about what a
# unit is: this laptop's touchpad reports 12 units/mm and its touchscreen 100.
# A fixed unit threshold meaning "a deliberate 3mm swipe" on the first means
# "0.4mm of jitter" on the second.
SCROLL_CHUNK_MM = 3.5

# Used when a device reports no resolution at all (0). Roughly SCROLL_CHUNK_MM
# on a typical ~12 units/mm touchpad.
SCROLL_THRESHOLD = 40

# Minimum number of concurrent fingers before movement is treated as a
# deliberate two-finger scroll rather than single-finger cursor motion.
SCROLL_MIN_FINGERS = 2

# Stand-in for a finger that has not moved since the last chunk fired.
_NO_TRAVEL = (0, 0)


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
    """(x_res, y_res) if `device` is a multitouch *pointer* -- a touchpad --
    else None. Multitouch alone is not enough: a touchscreen and a pen
    digitizer report the same ABS_MT axes, and counting a screen touch as
    mouse navigation quietly sinks the keyboard/mouse split."""
    if _ABS_MT_POSITION_X not in capabilities.get(e.EV_ABS, ()):
        return None
    props = _input_props(device)
    if props:
        if _INPUT_PROP_DIRECT in props or _INPUT_PROP_POINTER not in props:
            return None
    elif _BTN_TOOL_FINGER not in capabilities.get(e.EV_KEY, ()):
        # No INPUT_PROP_* to consult: a touchpad still advertises the
        # finger-count tools it can report, a touchscreen has BTN_TOUCH alone.
        return None
    return (_abs_resolution(device, _ABS_MT_POSITION_X),
            _abs_resolution(device, _ABS_MT_POSITION_Y))


def _chunk_threshold(resolution: int) -> float:
    """Scroll chunk size expressed in one axis's own device units."""
    if resolution and resolution > 0:
        return resolution * SCROLL_CHUNK_MM
    return float(SCROLL_THRESHOLD)


class TrackpadScrollDetector:
    """Detects deliberate two-finger scroll gestures from multitouch (protocol
    B) trackpad events. Returns True from `feed` once >=2 fingers have each
    travelled a chunk's worth in the *same* direction along the *same* axis.
    Only emits derived signals; raw coordinates are discarded after
    classification.

    Per finger, per axis, same direction is what separates a scroll from
    everything else the pad sees. Accumulating one shared signed total instead
    (what this used to do) fired on a pinch, on a two-finger tap that wobbled,
    and -- by far the most common case -- on a thumb resting on the pad while
    a single finger moved the cursor, because X and Y deltas from every finger
    all landed in the same running sum and a resting thumb's jitter counted
    towards it."""

    def __init__(self, res_x: int = 0, res_y: int = 0) -> None:
        self._slots: dict[int, int] = {}                  # slot -> tracking_id
        self._positions: dict[int, tuple[int, int]] = {}  # tracking_id -> (x, y)
        self._seen: dict[int, tuple[bool, bool]] = {}     # tracking_id -> (x_seen, y_seen)
        self._travel: dict[int, list[int]] = {}           # tracking_id -> [dx, dy]
        self._active_slot = 0
        self._thresholds = (_chunk_threshold(res_x), _chunk_threshold(res_y))

    def feed(self, code: int, value: int) -> bool:
        """Process one ABS_MT event. Returns True when a scroll chunk fired."""
        if code == _ABS_MT_SLOT:
            self._active_slot = value
            return False

        if code == _ABS_MT_TRACKING_ID:
            slot = self._active_slot
            if value == _ABS_MT_TRACKING_ID_EMPTY:
                tid = self._slots.pop(slot, None)
                if tid is not None:
                    self._positions.pop(tid, None)
                    self._seen.pop(tid, None)
                    self._travel.pop(tid, None)
                if self._finger_count() < SCROLL_MIN_FINGERS:
                    self._travel.clear()
                return False
            self._slots[slot] = value
            return False

        if code in (_ABS_MT_POSITION_X, _ABS_MT_POSITION_Y):
            tid = self._slots.get(self._active_slot)
            if tid is None:
                return False
            axis = 0 if code == _ABS_MT_POSITION_X else 1
            position = self._positions.get(tid, (0, 0))
            seen_x, seen_y = self._seen.get(tid, (False, False))
            seen = (seen_x, seen_y)[axis]
            moved = (value - position[axis]) if seen else 0  # first reading primes
            self._positions[tid] = (
                (value, position[1]) if axis == 0 else (position[0], value))
            self._seen[tid] = (True, seen_y) if axis == 0 else (seen_x, True)
            if self._finger_count() < SCROLL_MIN_FINGERS:
                return False
            self._travel.setdefault(tid, [0, 0])[axis] += moved
            return self._flush_if_scroll()

        return False

    def _finger_count(self) -> int:
        return len(self._slots)

    def _flush_if_scroll(self) -> bool:
        for axis, threshold in enumerate(self._thresholds):
            forward = backward = 0
            for tid in self._slots.values():
                travelled = self._travel.get(tid, _NO_TRAVEL)[axis]
                if travelled >= threshold:
                    forward += 1
                elif travelled <= -threshold:
                    backward += 1
            if max(forward, backward) >= SCROLL_MIN_FINGERS:
                self._travel.clear()
                return True
        return False


class EvdevSource:
    """Owns the TypingTracker and KeyCounter (1:1 with the raw keyboard event
    stream) and drives a shared NavComboMatcher's held-modifier state. Emits
    only derived signals via callbacks, plus per-key press counts through
    drain_key_counts -- never a raw event or a key sequence."""

    def __init__(self, nav_matcher: NavComboMatcher,
                 on_typing_burst: Callable[[TypingBurst], None],
                 on_mouse_activity: Callable[[float], None],
                 on_keyboard_nav_combo: Callable[[float], None],
                 on_app_launch_keybind_combo: Callable[[float], None],
                 on_panel_launch_combo: Callable[[float], None],
                 on_cheatsheet_combo: Callable[[float], None],
                 logging_enabled: bool = False,
                 on_log: Callable[[str], None] | None = None):
        self._nav_matcher = nav_matcher
        self._on_typing_burst = on_typing_burst
        self._on_mouse_activity = on_mouse_activity
        self._on_keyboard_nav_combo = on_keyboard_nav_combo
        self._on_app_launch_keybind_combo = on_app_launch_keybind_combo
        self._on_panel_launch_combo = on_panel_launch_combo
        self._on_cheatsheet_combo = on_cheatsheet_combo
        self.logging_enabled = logging_enabled
        self._on_log = on_log
        self._typing = TypingTracker()
        self._key_counter = KeyCounter()
        self._modifiers = ModifierState()
        # path -> device_label(name), set at discovery. Key counts are keyed
        # by label so a keyboard's sibling nodes count as one device.
        self._device_labels: dict[str, str] = {}
        self._stop = False
        self._devices: dict[str, asyncio.Task] = {}
        self._trackpads: dict[str, TrackpadScrollDetector] = {}
        # Input-access health, refreshed on every rescan. Without membership
        # of the `input` group (or a udev/ACL grant) most /dev/input/event*
        # nodes are EACCES, and the tracker silently measures nothing -- so
        # the counts are surfaced all the way to the panel.
        self._blocked_devices = 0
        self._total_devices = 0
        self._keyboards: set[str] = set()

    def _log(self, msg: str) -> None:
        if self.logging_enabled and self._on_log is not None:
            self._on_log(msg)

    def stop(self) -> None:
        self._stop = True
        for task in self._devices.values():
            task.cancel()

    def drain_key_counts(self) -> dict[KeyCountKey, int]:
        """Per-key press counts since the last drain (see key_counts)."""
        return self._key_counter.drain()

    def flush_typing(self) -> TypingBurst | None:
        """Force-close any open typing burst (daemon shutdown)."""
        return self._typing.flush(time.time())

    def check_idle(self) -> TypingBurst | None:
        """Call periodically so a burst closes even with no further keystrokes."""
        return self._typing.check_idle(time.monotonic(), time.time())

    def health(self) -> dict:
        """Input-access summary for the panel and the logs.

        `keyboards` is the one that matters: a session can happily open a
        power-button node and still be unable to see a single keystroke."""
        return {
            "readable": len(self._devices),
            "blocked": self._blocked_devices,
            "total": self._total_devices,
            "keyboards": len(self._keyboards),
        }

    def keyboard_labels(self) -> set[str]:
        """Labels of the keyboards plugged in right now, pressed or not."""
        return {self._device_labels[path] for path in self._keyboards
                if path in self._device_labels}

    def register_trackpad(self, path: str,
                          resolution: tuple[int, int] = (0, 0)) -> TrackpadScrollDetector:
        """Marks `path` as a multitouch trackpad so its ABS_MT stream feeds a
        scroll detector, sized to that device's own units/mm. Called by
        _rescan for devices _trackpad_resolution accepts as pointers, and by
        tests that drive _handle_event directly.

        Registration is explicit on purpose: _handle_event used to create a
        detector for *any* device that emitted an EV_ABS event, which quietly
        enrolled graphics tablets, joysticks and lid switches as trackpads."""
        detector = self._trackpads.get(path)
        if detector is None:
            detector = TrackpadScrollDetector(*resolution)
            self._trackpads[path] = detector
        return detector

    async def run(self) -> None:
        while not self._stop:
            # Device discovery opens every /dev/input/event* node and reads
            # its capabilities -- tens of blocking syscalls. Off the event
            # loop so a slow or wedged node cannot stall input handling.
            try:
                discovered = await asyncio.to_thread(self._discover)
            except OSError:
                discovered = []
            for path, device, trackpad_res, is_keyboard, name in discovered:
                if self._stop or path in self._devices:
                    device.close()
                    continue
                if trackpad_res is not None:
                    self.register_trackpad(path, trackpad_res)
                if is_keyboard:
                    self._keyboards.add(path)
                self._device_labels[path] = device_label(name)
                kinds = ("".join((" trackpad" if trackpad_res is not None else "",
                                  " keyboard" if is_keyboard else "")))
                self._log(f"device:{path} name={name!r}{kinds}")
                self._devices[path] = asyncio.create_task(
                    self._read_device(path, device))
            await asyncio.sleep(RESCAN_INTERVAL_S)

    def _discover(self) -> list[tuple[str, object, tuple[int, int] | None, bool, str]]:
        """Blocking half of the rescan: opens newly appeared devices and
        reports (path, device, trackpad_res, is_keyboard, name) for each one
        we want to read -- trackpad_res being that device's (x, y) units/mm
        when it is a multitouch pointer, and None when it is not one. Runs on a worker thread; the caller owns task creation.

        Also refreshes the access-health counters. `evdev.list_devices()` only
        returns nodes the process can already open, so counting what is
        *missing* means globbing the directory ourselves -- otherwise a
        session locked out of every keyboard looks identical to a session with
        no keyboards attached."""
        all_paths = sorted(glob.glob("/dev/input/event*"))
        self._total_devices = len(all_paths)
        readable = set(evdev.list_devices())
        self._blocked_devices = sum(
            1 for path in all_paths
            if path not in readable and not os.access(path, os.R_OK))

        found: list[tuple[str, object, tuple[int, int] | None, bool, str]] = []
        for path in sorted(readable):
            if path in self._devices:
                continue
            try:
                device = evdev.InputDevice(path)
                # absinfo=False matters: the default capabilities() reports
                # EV_ABS as a list of (code, AbsInfo) *tuples*, so testing
                # `ABS_MT_POSITION_X in capabilities[EV_ABS]` is always
                # False and no device was ever enrolled as a trackpad --
                # TrackpadScrollDetector only ever ran in its unit tests, and
                # two-finger scrolls were silently missing from the split.
                # Without absinfo the value is a plain list of codes.
                capabilities = device.capabilities(absinfo=False)
                name = device.name
            except OSError:
                continue
            if e.EV_KEY not in capabilities and e.EV_REL not in capabilities:
                device.close()
                continue
            keys = capabilities.get(e.EV_KEY, ())
            is_keyboard = all(code in keys for code in _KEYBOARD_PROBE_KEYS)
            found.append((path, device, _trackpad_resolution(device, capabilities),
                          is_keyboard, name))
        return found

    async def _read_device(self, path: str, device) -> None:
        try:
            async for event in device.async_read_loop():
                self._handle_event(event, path)
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            self._devices.pop(path, None)
            self._trackpads.pop(path, None)
            self._keyboards.discard(path)
            self._device_labels.pop(path, None)
            self._modifiers.forget(path)
            with contextlib.suppress(OSError):
                device.close()

    def _handle_event(self, event, path: str | None = None) -> None:
        # Checked before building the line: this runs on every keystroke and
        # wheel tick, and the f-string costs more than the event handling.
        audit = path is not None and self.logging_enabled
        if event.type == e.EV_KEY:
            label = self._device_labels.get(path)
            if label is not None and event.value == 1:
                self._key_counter.on_press(
                    label, event.code, self._modifiers.heatmap_mods())
            self._modifiers.update(path, event.code, event.value)
            if audit:
                if event.code in _MOUSE_BUTTONS and event.value == 1:
                    self._log(f"device:{path} mouse:click")
                else:
                    self._log(f"device:{path} key")
            self._handle_key(event.code, event.value, time.monotonic(), time.time())
        elif event.type == e.EV_SYN and event.code == e.SYN_DROPPED:
            # The kernel lost events for this node, releases included.
            self._modifiers.forget(path)
        elif event.type == e.EV_REL:
            if audit and event.code in _MOUSE_WHEEL:
                self._log(f"device:{path} mouse:wheel")
            self._handle_motion(event.code, event.value, time.monotonic())
        elif event.type == e.EV_ABS:
            # Only devices _rescan (or an explicit register_trackpad) marked
            # as multitouch trackpads feed the scroll detector. An EV_ABS
            # event from anything else is not pointer navigation.
            trackpad = self._trackpads.get(path) if path else None
            if trackpad is not None and trackpad.feed(event.code, event.value):
                self._log(f"device:{path} mouse:trackpad-scroll")
                self._on_mouse_activity(time.monotonic())

    def _handle_key(self, code: int, value: int, now: float, wall: float) -> None:
        if code in _MOUSE_BUTTONS:
            if value == 1:
                self._on_mouse_activity(now)
            return

        if value != 1 or is_modifier(code):
            return
        modmask = self._modifiers.hypr_mask()
        if self._nav_matcher.matches(code, modmask):
            self._on_keyboard_nav_combo(now)
        if self._nav_matcher.matches_app_launch(code, modmask):
            self._on_app_launch_keybind_combo(now)
        if self._nav_matcher.matches_panel_launch(code, modmask):
            self._on_panel_launch_combo(now)
        if self._nav_matcher.matches_cheatsheet(code, modmask):
            # wall-clock timestamp: this one goes straight to storage,
            # unlike the nav channels which correlate in monotonic time.
            self._on_cheatsheet_combo(wall)

        burst = self._typing.on_press(code, self._modifiers.shortcut_held(), now, wall)
        if burst is not None:
            self._on_typing_burst(burst)

    def _handle_motion(self, code: int, value: int, now: float) -> None:
        # Wheel ticks are deliberate scroll actions -> count as mouse activity.
        # Plain cursor motion (REL_X / REL_Y) is ignored on purpose.
        if code in _MOUSE_WHEEL:
            self._on_mouse_activity(now)
