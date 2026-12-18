"""What the input reader reports for raw evdev events, and which devices it reads."""

import asyncio

import evdev_reader as mod
import pytest
from audit_log import AuditLog
from evdev import ecodes as e
from evdev_reader import DeviceInfo, EvdevSource, InputScan
from events import BindPressed, BurstClosed, PointerMoved
from keybinds import BindKind, BindMatcher

KB, MOUSE, PAD = "/dev/input/event1", "/dev/input/event2", "/dev/input/event3"


class FakeEvent:
    def __init__(self, type_, code, value):
        self.type, self.code, self.value = type_, code, value


def _bind(key, modmask=64, dispatcher="movefocus", description=""):
    return {"modmask": modmask, "key": key, "keycode": 0, "dispatcher": dispatcher,
            "description": description, "mouse": False, "submap": ""}


BINDS = BindMatcher.from_binds([
    _bind("LEFT"),
    _bind("RETURN", dispatcher="exec"),
    _bind("SPACE", description="Apps"),
    _bind("K", dispatcher="exec", description="Keybindings"),
])


def make_source(logging=False):
    events = []
    audit = AuditLog(logging)
    source = EvdevSource(events.append, audit)
    source.binds = BINDS
    source.attach(KB, DeviceInfo("DH747 W Corne Consumer Control", True))
    source.attach(MOUSE, DeviceInfo("Mouse", False))
    source.attach(PAD, DeviceInfo("Touchpad", False, (12, 12)))
    return source, events, audit


def press(source, path, *codes, value=1):
    for code in codes:
        source.feed(path, FakeEvent(e.EV_KEY, code, value))


def kinds(events):
    return [event.kinds for event in events if isinstance(event, BindPressed)]


def pointer(events):
    return [event for event in events if isinstance(event, PointerMoved)]


# ------------------------------------------------------------------- binds

@pytest.mark.parametrize("key, expected", [
    (e.KEY_LEFT, {BindKind.NAV}),
    (e.KEY_ENTER, {BindKind.NAV, BindKind.LAUNCH}),
    (e.KEY_SPACE, {BindKind.NAV, BindKind.PANEL}),
    (e.KEY_K, {BindKind.NAV, BindKind.CHEATSHEET}),
])
def test_a_bind_press_is_reported_with_its_kinds(key, expected):
    source, events, _ = make_source()
    press(source, KB, e.KEY_LEFTMETA, key)
    assert kinds(events) == [expected]


def test_a_key_without_its_modifiers_is_not_a_bind():
    source, events, _ = make_source()
    press(source, KB, e.KEY_K)
    press(source, KB, e.KEY_LEFTSHIFT, e.KEY_LEFTMETA, e.KEY_K)
    assert kinds(events) == []


def test_auto_repeat_and_release_are_not_further_presses():
    source, events, _ = make_source()
    press(source, KB, e.KEY_LEFTMETA, e.KEY_K)
    press(source, KB, e.KEY_K, value=2)
    press(source, KB, e.KEY_K, value=0)
    assert len(kinds(events)) == 1


def test_super_held_on_an_unplugged_keyboard_is_released():
    source, events, _ = make_source()
    press(source, KB, e.KEY_LEFTMETA)
    source.forget(KB)
    source.attach("/dev/input/event4", DeviceInfo("B", True))
    press(source, "/dev/input/event4", e.KEY_K)
    assert kinds(events) == []
    assert source.drain_key_counts()[("B", e.KEY_K, 0)] == 1


def test_syn_dropped_releases_the_devices_modifiers():
    source, events, _ = make_source()
    press(source, KB, e.KEY_LEFTMETA)
    source.feed(KB, FakeEvent(e.EV_SYN, e.SYN_DROPPED, 0))
    press(source, KB, e.KEY_K)
    assert kinds(events) == []


# ----------------------------------------------------------------- pointer

def test_button_press_is_a_pointer_cause_but_release_is_not():
    source, events, _ = make_source()
    press(source, MOUSE, e.BTN_LEFT)
    press(source, MOUSE, e.BTN_LEFT, value=0)
    assert len(pointer(events)) == 1
    assert source.drain_key_counts() == {}


@pytest.mark.parametrize("code", [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL,
                                  e.REL_WHEEL_HI_RES])
def test_relative_motion_and_wheel_are_pointer_causes(code):
    source, events, _ = make_source()
    source.feed(MOUSE, FakeEvent(e.EV_REL, code, 1))
    assert len(pointer(events)) == 1


def test_touchpad_motion_counts_once_the_finger_travels_a_millimetre():
    source, events, _ = make_source()
    for x in (100, 105, 111, 113, 140):   # 12 units per mm: moves at 113 and 140
        source.feed(PAD, FakeEvent(e.EV_ABS, e.ABS_X, x))
    assert len(pointer(events)) == 2


def test_abs_events_from_a_device_that_is_not_a_touchpad_are_ignored():
    """Tablets, joysticks and lid switches report EV_ABS too."""
    source, events, _ = make_source()
    for x in range(0, 1000, 100):
        source.feed(MOUSE, FakeEvent(e.EV_ABS, e.ABS_X, x))
    assert pointer(events) == []


# ------------------------------------------------------------------ typing

class _Clock:
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def time(self):
        return self.now


def test_a_typing_pause_closes_a_burst(monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(mod, "time", clock)
    source, events, _ = make_source()
    for _ in range(12):
        press(source, KB, e.KEY_A)
        clock.now += 0.1
    clock.now += 5
    source.check_idle()
    bursts = [event.burst for event in events if isinstance(event, BurstClosed)]
    assert [burst.keystroke_count for burst in bursts] == [12]


def test_key_presses_are_counted_under_the_keyboard_label():
    """A keyboard's "Consumer Control" sibling node counts under the
    keyboard's own name."""
    source, _, _ = make_source()
    press(source, KB, e.KEY_A)
    press(source, KB, e.KEY_A, value=2)
    press(source, KB, e.KEY_A, value=0)
    assert source.drain_key_counts() == {("DH747 W Corne", e.KEY_A, 0): 1}


def test_a_modifier_press_counts_with_the_other_modifiers_held():
    source, _, _ = make_source()
    press(source, KB, e.KEY_LEFTCTRL, e.KEY_LEFTSHIFT, e.KEY_T)
    assert source.drain_key_counts() == {
        ("DH747 W Corne", e.KEY_LEFTCTRL, 0): 1,
        ("DH747 W Corne", e.KEY_LEFTSHIFT, 2): 1,
        ("DH747 W Corne", e.KEY_T, 3): 1}


# --------------------------------------------------------------- audit log

def test_nothing_is_logged_while_logging_is_off():
    source, _, audit = make_source(logging=False)
    press(source, MOUSE, e.BTN_LEFT)
    source.feed(MOUSE, FakeEvent(e.EV_REL, e.REL_WHEEL, -1))
    assert len(audit) == 0


def test_the_log_names_classifications_never_keys():
    source, _, audit = make_source(logging=True)
    press(source, MOUSE, e.BTN_LEFT)
    source.feed(MOUSE, FakeEvent(e.EV_REL, e.REL_WHEEL, -1))
    press(source, KB, e.KEY_A, e.KEY_LEFTMETA, e.KEY_K)
    assert audit.tail(4) == [
        f"device:{MOUSE} mouse:click",
        f"device:{MOUSE} mouse:wheel",
        f"device:{KB} key",
        f"device:{KB} bind:cheatsheet,nav",
    ]


# ----------------------------------------------------------- the read loop

class _Device:
    def __init__(self, events, unplug=False):
        self._events, self._unplug, self.closed = events, unplug, False

    async def async_read_loop(self):
        for event in self._events:
            yield event
        if self._unplug:
            raise OSError(19, "No such device")
        await asyncio.Event().wait()

    def close(self):
        self.closed = True


def _run_until(source, done):
    async def scenario():
        task = asyncio.create_task(source.run())
        for _ in range(200):
            if done():
                break
            await asyncio.sleep(0.01)
        source.stop()
        task.cancel()
    asyncio.run(scenario())


def test_run_reads_what_the_scan_finds_and_forgets_an_unplugged_device(monkeypatch):
    events = []
    source = EvdevSource(events.append, AuditLog())
    source.binds = BINDS
    keyboard = _Device([FakeEvent(e.EV_KEY, e.KEY_LEFTMETA, 1),
                        FakeEvent(e.EV_KEY, e.KEY_A, 1)], unplug=True)
    monkeypatch.setattr(mod, "scan_inputs", lambda skip: InputScan(
        3, 1, [(KB, keyboard, DeviceInfo("Corne", True))]))

    _run_until(source, lambda: keyboard.closed)

    assert source.drain_key_counts() == {("Corne", e.KEY_LEFTMETA, 0): 1,
                                         ("Corne", e.KEY_A, 16): 1}
    assert keyboard.closed
    assert source.health() == {"readable": 0, "blocked": 1, "total": 3, "keyboards": 0}


def test_health_and_keyboards_follow_attached_devices():
    source, _, _ = make_source()
    assert source.health() == {"readable": 3, "blocked": 0, "total": 0, "keyboards": 1}
    assert source.keyboard_labels() == {"DH747 W Corne"}


# --------------------------------------------------------------- discovery

class _FakeDevice:
    """Stands in for evdev.InputDevice with a fixed capability map."""

    def __init__(self, name, capabilities, input_props=None):
        self.name = name
        self._capabilities = capabilities
        self.closed = False
        if input_props is not None:
            self.input_props = lambda: list(input_props)

    def capabilities(self, absinfo=True):
        if absinfo:
            # What python-evdev returns by default: EV_ABS as (code, AbsInfo).
            return {t: ([(c, object()) for c in codes] if t == e.EV_ABS else codes)
                    for t, codes in self._capabilities.items()}
        return self._capabilities

    def absinfo(self, code):
        raise OSError("no absinfo in tests")

    def close(self):
        self.closed = True


_MT_AXES = [e.ABS_X, e.ABS_Y, e.ABS_MT_SLOT, e.ABS_MT_POSITION_X, e.ABS_MT_POSITION_Y,
            e.ABS_MT_TRACKING_ID]
# A touchpad advertises its finger-count tools; a touchscreen BTN_TOUCH alone.
_TOUCHPAD_CAPS = {
    e.EV_KEY: [e.BTN_LEFT, e.BTN_TOUCH, e.BTN_TOOL_FINGER, e.BTN_TOOL_DOUBLETAP],
    e.EV_ABS: _MT_AXES,
}
_TOUCHSCREEN_CAPS = {e.EV_KEY: [e.BTN_TOUCH], e.EV_ABS: _MT_AXES}
_KEYBOARD_CAPS = {e.EV_KEY: [e.KEY_A, e.KEY_S, e.KEY_SPACE, e.KEY_LEFTMETA]}
_MOUSE_CAPS = {e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT], e.EV_REL: [e.REL_X, e.REL_Y]}


def _scan(monkeypatch, devices, blocked=()):
    paths = sorted(devices)
    monkeypatch.setattr(mod.glob, "glob", lambda pattern: sorted([*paths, *blocked]))
    monkeypatch.setattr(mod.evdev, "list_devices", lambda: list(paths))
    monkeypatch.setattr(mod.evdev, "InputDevice", lambda path: devices[path])
    monkeypatch.setattr(mod.os, "access", lambda path, mode: path not in blocked)
    return mod.scan_inputs()


def test_scan_classifies_keyboards_touchpads_and_mice(monkeypatch):
    """capabilities() reports EV_ABS as (code, AbsInfo) tuples unless asked
    not to; a membership test on that never matched, so no touchpad was ever
    enrolled."""
    scan = _scan(monkeypatch, {
        "/dev/input/event0": _FakeDevice("Touchpad", _TOUCHPAD_CAPS),
        "/dev/input/event1": _FakeDevice("Keyboard", _KEYBOARD_CAPS),
        "/dev/input/event2": _FakeDevice("Mouse", _MOUSE_CAPS),
    }, blocked=("/dev/input/event9",))
    assert [info for _, _, info in scan.devices] == [
        DeviceInfo("Touchpad", False, (0, 0)),
        DeviceInfo("Keyboard", True, None),
        DeviceInfo("Mouse", False, None),
    ]
    assert (scan.total, scan.blocked) == (4, 1)


@pytest.mark.parametrize("caps, props, expected", [
    # INPUT_PROP_* available: the kernel's pointer/direct flags decide.
    (_TOUCHPAD_CAPS, [e.INPUT_PROP_POINTER], True),
    (_TOUCHPAD_CAPS, [e.INPUT_PROP_DIRECT], False),
    (_TOUCHSCREEN_CAPS, [e.INPUT_PROP_DIRECT], False),
    # No INPUT_PROP_* exposed: fall back to BTN_TOOL_FINGER.
    (_TOUCHPAD_CAPS, None, True),
    (_TOUCHSCREEN_CAPS, None, False),
])
def test_scan_enrolls_touchpads_but_not_touchscreens(monkeypatch, caps, props, expected):
    """A touchscreen reports the same multitouch axes as a touchpad."""
    scan = _scan(monkeypatch, {"/dev/input/event0": _FakeDevice("Device", caps, props)})
    assert (scan.devices[0][2].trackpad is not None) is expected


def test_scan_skips_and_closes_devices_with_neither_keys_nor_rel(monkeypatch):
    device = _FakeDevice("HDMI audio", {})
    assert _scan(monkeypatch, {"/dev/input/event0": device}).devices == []
    assert device.closed


def test_scan_skips_paths_already_being_read(monkeypatch):
    devices = {"/dev/input/event1": _FakeDevice("Keyboard", _KEYBOARD_CAPS)}
    _scan(monkeypatch, devices)
    assert mod.scan_inputs(frozenset(devices)).devices == []
