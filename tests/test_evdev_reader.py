import asyncio

import evdev_reader as mod
import pytest
from evdev import ecodes as e
from evdev_reader import EvdevSource
from keybinds import NavComboMatcher


class FakeEvent:
    def __init__(self, type_, code, value):
        self.type = type_
        self.code = code
        self.value = value


def make_source():
    calls = {"mouse": [], "typing": [], "kbd_nav": [], "app_launch": [], "panel_launch": [],
             "cheatsheet": []}
    source = EvdevSource(
        nav_matcher=NavComboMatcher(),  # required by the key-modifier path
        on_typing_burst=calls["typing"].append,
        on_mouse_activity=lambda ts: calls["mouse"].append(ts),
        on_keyboard_nav_combo=lambda ts: calls["kbd_nav"].append(ts),
        on_app_launch_keybind_combo=lambda ts: calls["app_launch"].append(ts),
        on_panel_launch_combo=lambda ts: calls["panel_launch"].append(ts),
        on_cheatsheet_combo=lambda ts: calls["cheatsheet"].append(ts),
    )
    return source, calls


def test_button_press_counts_but_release_does_not():
    source, calls = make_source()
    source._handle_event(FakeEvent(e.EV_KEY, e.BTN_LEFT, 1))
    assert len(calls["mouse"]) == 1
    source._handle_event(FakeEvent(e.EV_KEY, e.BTN_LEFT, 0))
    assert len(calls["mouse"]) == 1  # release is not a second action


def test_pointer_motion_is_ignored():
    # deliberate: cursor movement must not pollute the keyboard/mouse split
    source, calls = make_source()
    for _ in range(100):
        source._handle_event(FakeEvent(e.EV_REL, e.REL_X, 20))
        source._handle_event(FakeEvent(e.EV_REL, e.REL_Y, -20))
    assert calls["mouse"] == []


def test_wheel_scroll_counts_as_activity():
    source, calls = make_source()
    source._handle_event(FakeEvent(e.EV_REL, e.REL_WHEEL, 1))
    source._handle_event(FakeEvent(e.EV_REL, e.REL_WHEEL, -1))
    source._handle_event(FakeEvent(e.EV_REL, e.REL_HWHEEL, 1))
    if hasattr(e, "REL_WHEEL_HI_RES"):
        source._handle_event(FakeEvent(e.EV_REL, e.REL_WHEEL_HI_RES, 120))
    assert len(calls["mouse"]) == 3 + (1 if hasattr(e, "REL_WHEEL_HI_RES") else 0)


def make_source_with_matcher():
    calls = {"mouse": [], "typing": [], "kbd_nav": [], "app_launch": [], "panel_launch": [],
             "cheatsheet": []}
    matcher = NavComboMatcher()
    matcher.update_allowlist({(64, "LEFT")})
    matcher.update_app_launch_allowlist({(64, "RETURN")})
    matcher.update_panel_launch_allowlist({(64, "SPACE")})
    matcher.update_cheatsheet_allowlist({(64, "K")})
    source = EvdevSource(
        nav_matcher=matcher,
        on_typing_burst=calls["typing"].append,
        on_mouse_activity=lambda ts: calls["mouse"].append(ts),
        on_keyboard_nav_combo=lambda ts: calls["kbd_nav"].append(ts),
        on_app_launch_keybind_combo=lambda ts: calls["app_launch"].append(ts),
        on_panel_launch_combo=lambda ts: calls["panel_launch"].append(ts),
        on_cheatsheet_combo=lambda ts: calls["cheatsheet"].append(ts),
    )
    return source, calls


def test_app_launch_keybind_combo_fires_app_launch_callback():
    source, calls = make_source_with_matcher()
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_LEFTMETA, 1))
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_ENTER, 1))
    assert len(calls["app_launch"]) == 1
    assert calls["kbd_nav"] == []
    assert calls["panel_launch"] == []


def test_panel_launch_combo_fires_panel_launch_callback():
    source, calls = make_source_with_matcher()
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_LEFTMETA, 1))
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_SPACE, 1))
    assert len(calls["panel_launch"]) == 1
    assert calls["app_launch"] == []
    assert calls["kbd_nav"] == []


def test_nav_combo_does_not_arm_app_launch_or_panel_channels():
    source, calls = make_source_with_matcher()
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_LEFTMETA, 1))
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_LEFT, 1))
    assert len(calls["kbd_nav"]) == 1
    assert calls["app_launch"] == []
    assert calls["panel_launch"] == []
    assert calls["cheatsheet"] == []


def test_super_k_fires_cheatsheet_callback_only():
    source, calls = make_source_with_matcher()
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_LEFTMETA, 1))
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_K, 1))
    assert len(calls["cheatsheet"]) == 1
    assert calls["kbd_nav"] == []
    assert calls["app_launch"] == []
    assert calls["panel_launch"] == []


def test_cheatsheet_requires_super_held():
    source, calls = make_source_with_matcher()
    # bare K while typing -- no modifier held, never counts as a cheatsheet
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_K, 1))
    assert calls["cheatsheet"] == []


def test_cheatsheet_auto_repeat_is_excluded():
    source, calls = make_source_with_matcher()
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_LEFTMETA, 1))
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_K, 1))
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_K, 2))  # hold auto-repeat
    assert len(calls["cheatsheet"]) == 1


# ---------------------------------------------------------------------------
# Trackpad (multitouch / protocol B) two-finger scroll detection
# ---------------------------------------------------------------------------

# A two-finger scroll is delivered as >=2 concurrently active ABS_MT slots
# whose (slot, tracking_id, position) coordinates move together. The detector
# looks for >=2 active fingerprints whose accumulated movement crosses the
# SCROLL_THRESHOLD -- that is a deliberate scroll gesture, distinct from a
# single-finger cursor drag (which is excluded, like REL_X/REL_Y).


def _scenario_source():
    calls = {"mouse": [], "typing": [], "kbd_nav": [], "app_launch": [],
             "panel_launch": [], "cheatsheet": []}
    source = mod.EvdevSource(
        nav_matcher=None,
        on_typing_burst=calls["typing"].append,
        on_mouse_activity=lambda ts: calls["mouse"].append(ts),
        on_keyboard_nav_combo=lambda ts: calls["kbd_nav"].append(ts),
        on_app_launch_keybind_combo=lambda ts: calls["app_launch"].append(ts),
        on_panel_launch_combo=lambda ts: calls["panel_launch"].append(ts),
        on_cheatsheet_combo=lambda ts: calls["cheatsheet"].append(ts),
    )
    return source, calls


def _feed_abs(source, path, events):
    # Real devices are enrolled by EvdevSource._discover after a capability
    # check; driving _handle_event directly means doing that enrollment here.
    source.register_trackpad(path)
    for type_, code, value in events:
        source._handle_event(FakeEvent(type_, code, value), path)


def _two_finger_scroll(source, path, from_y=100, to_y=300, steps=5):
    """Touch down two fingers, drag them both down `to_y-from_y` units."""
    S, T, Y = mod._ABS_MT_SLOT, mod._ABS_MT_TRACKING_ID, mod._ABS_MT_POSITION_Y
    X = mod._ABS_MT_POSITION_X
    events = []
    # slot 0 finger 1 down
    events += [(e.EV_ABS, S, 0), (e.EV_ABS, T, 100), (e.EV_ABS, X, 10), (e.EV_ABS, Y, from_y)]
    # slot 1 finger 2 down
    events += [(e.EV_ABS, S, 1), (e.EV_ABS, T, 200), (e.EV_ABS, X, 30), (e.EV_ABS, Y, from_y)]
    # drag both fingers down in steps
    for i in range(1, steps + 1):
        y = from_y + int((to_y - from_y) * i / steps)
        events += [(e.EV_ABS, S, 0), (e.EV_ABS, Y, y)]
        events += [(e.EV_ABS, S, 1), (e.EV_ABS, Y, y)]
    _feed_abs(source, path, events)


def test_two_finger_trackpad_scroll_counts_as_mouse_activity():
    source, calls = _scenario_source()
    # EP is just an opaque path label; the detector is per-device.
    _two_finger_scroll(source, "/dev/input/eventX", from_y=100, to_y=400, steps=8)
    assert len(calls["mouse"]) >= 1


def test_single_finger_trackpad_drag_does_not_count():
    source, calls = _scenario_source()
    S, T, Y = mod._ABS_MT_SLOT, mod._ABS_MT_TRACKING_ID, mod._ABS_MT_POSITION_Y
    X = mod._ABS_MT_POSITION_X
    events = [
        (e.EV_ABS, S, 0), (e.EV_ABS, T, 100), (e.EV_ABS, X, 10), (e.EV_ABS, Y, 100),
    ]
    for y in range(110, 501, 10):
        events.append((e.EV_ABS, S, 0))
        events.append((e.EV_ABS, Y, y))
    _feed_abs(source, "/dev/input/eventY", events)
    # single finger moving the cursor is NOT navigation, matching REL_X/REL_Y
    assert calls["mouse"] == []


def test_trackpad_scroll_requires_two_active_fingers_not_lift_offset():
    source, calls = _scenario_source()
    S, T, Y = mod._ABS_MT_SLOT, mod._ABS_MT_TRACKING_ID, mod._ABS_MT_POSITION_Y
    X = mod._ABS_MT_POSITION_X
    # two fingers down, huge initial offset positions (hardware may deliver a
    # big first delta) -- must not fire because only one finger moved at a time
    events = [
        (e.EV_ABS, S, 0), (e.EV_ABS, T, 100), (e.EV_ABS, X, 10), (e.EV_ABS, Y, 100),
        (e.EV_ABS, S, 1), (e.EV_ABS, T, 200), (e.EV_ABS, X, 30), (e.EV_ABS, Y, 50),
    ]
    _feed_abs(source, "/dev/input/eventZ", events)
    assert calls["mouse"] == []


# ---------------------------------------------------------------------------
# Audit logging
# ---------------------------------------------------------------------------


def test_logging_disabled_by_default_no_lines_emitted():
    calls = {"mouse": [], "typing": [], "kbd_nav": [], "app_launch": [],
             "panel_launch": [], "cheatsheet": []}
    logged = []
    source = mod.EvdevSource(
        nav_matcher=None,
        on_typing_burst=calls["typing"].append,
        on_mouse_activity=lambda ts: calls["mouse"].append(ts),
        on_keyboard_nav_combo=lambda ts: calls["kbd_nav"].append(ts),
        on_app_launch_keybind_combo=lambda ts: calls["app_launch"].append(ts),
        on_panel_launch_combo=lambda ts: calls["panel_launch"].append(ts),
        on_cheatsheet_combo=lambda ts: calls["cheatsheet"].append(ts),
        logging_enabled=False,
        on_log=logged.append,
    )
    source._handle_event(FakeEvent(e.EV_KEY, e.BTN_LEFT, 1), "/dev/input/eventA")
    source._handle_event(FakeEvent(e.EV_REL, e.REL_WHEEL, -1), "/dev/input/eventA")
    assert logged == []


def test_logging_reports_mouse_click_wheel_and_trackpad():
    calls = {"mouse": [], "typing": [], "kbd_nav": [], "app_launch": [],
             "panel_launch": [], "cheatsheet": []}
    logged = []
    source = mod.EvdevSource(
        nav_matcher=None,
        on_typing_burst=calls["typing"].append,
        on_mouse_activity=lambda ts: calls["mouse"].append(ts),
        on_keyboard_nav_combo=lambda ts: calls["kbd_nav"].append(ts),
        on_app_launch_keybind_combo=lambda ts: calls["app_launch"].append(ts),
        on_panel_launch_combo=lambda ts: calls["panel_launch"].append(ts),
        on_cheatsheet_combo=lambda ts: calls["cheatsheet"].append(ts),
        logging_enabled=True,
        on_log=logged.append,
    )
    source._handle_event(FakeEvent(e.EV_KEY, e.BTN_LEFT, 1), "/dev/input/eventCmd")
    assert any("mouse:click" in line for line in logged)
    source._handle_event(FakeEvent(e.EV_REL, e.REL_WHEEL, -1), "/dev/input/eventCmd")
    assert any("mouse:wheel" in line for line in logged)
    _two_finger_scroll(source, "/dev/input/eventPad", from_y=100, to_y=400, steps=8)
    assert any("trackpad-scroll" in line for line in logged)


def test_logging_reports_keyboard_keystrokes():
    calls = {"mouse": [], "typing": [], "kbd_nav": [], "app_launch": [],
             "panel_launch": [], "cheatsheet": []}
    logged = []
    matcher = NavComboMatcher()
    source = mod.EvdevSource(
        nav_matcher=matcher,
        on_typing_burst=calls["typing"].append,
        on_mouse_activity=lambda ts: calls["mouse"].append(ts),
        on_keyboard_nav_combo=lambda ts: calls["kbd_nav"].append(ts),
        on_app_launch_keybind_combo=lambda ts: calls["app_launch"].append(ts),
        on_panel_launch_combo=lambda ts: calls["panel_launch"].append(ts),
        on_cheatsheet_combo=lambda ts: calls["cheatsheet"].append(ts),
        logging_enabled=True,
        on_log=logged.append,
    )
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_A, 1), "/dev/input/eventKB")
    source._handle_event(FakeEvent(e.EV_KEY, e.KEY_A, 0), "/dev/input/eventKB")
    assert any("key" in line for line in logged)
    assert not any("mouse:click" in line for line in logged)


# ---------------------------------------------------------------------------
# Per-key press counts
# ---------------------------------------------------------------------------

class _ReadableDevice:
    def __init__(self, events):
        self._events = events

    async def async_read_loop(self):
        for event in self._events:
            yield event

    def close(self):
        pass


def test_key_presses_are_counted_under_the_keyboard_label(monkeypatch):
    """A keyboard's "Consumer Control" sibling node counts under the
    keyboard's own name, and mouse buttons never enter the key counts."""
    source, calls = make_source()
    events = [FakeEvent(e.EV_KEY, e.KEY_A, 1), FakeEvent(e.EV_KEY, e.KEY_A, 2),
              FakeEvent(e.EV_KEY, e.KEY_A, 0), FakeEvent(e.EV_KEY, e.BTN_LEFT, 1)]
    monkeypatch.setattr(source, "_discover", lambda: [
        ("/dev/input/event7", _ReadableDevice(events), None, False,
         "DH747 W Corne Consumer Control")])

    async def scenario():
        task = asyncio.create_task(source.run())
        for _ in range(200):
            if calls["mouse"]:          # the last event has been handled
                break
            await asyncio.sleep(0.01)
        source.stop()
        task.cancel()

    asyncio.run(scenario())
    assert source.drain_key_counts() == {("DH747 W Corne", e.KEY_A, 0): 1}


def _press(source, path, *codes):
    for code in codes:
        source._handle_event(FakeEvent(e.EV_KEY, code, 1), path)


def test_a_modifier_press_counts_with_the_other_modifiers_held():
    source, _ = make_source()
    source._device_labels["kb"] = "KB"
    _press(source, "kb", e.KEY_LEFTCTRL, e.KEY_LEFTSHIFT, e.KEY_T)
    assert source.drain_key_counts() == {
        ("KB", e.KEY_LEFTCTRL, 0): 1, ("KB", e.KEY_LEFTSHIFT, 2): 1, ("KB", e.KEY_T, 3): 1}


class _Unplugged(_ReadableDevice):
    async def async_read_loop(self):
        for event in self._events:
            yield event
        raise OSError(19, "No such device")


def test_super_held_on_an_unplugged_keyboard_is_released():
    source, calls = make_source_with_matcher()
    source._device_labels.update({"/dev/input/event3": "A", "/dev/input/event4": "B"})
    asyncio.run(source._read_device("/dev/input/event3", _Unplugged(
        [FakeEvent(e.EV_KEY, e.KEY_LEFTMETA, 1)])))
    _press(source, "/dev/input/event4", e.KEY_K)
    assert calls["cheatsheet"] == []
    assert source.drain_key_counts()[("B", e.KEY_K, 0)] == 1


def test_syn_dropped_releases_the_devices_modifiers():
    source, calls = make_source_with_matcher()
    _press(source, "kb", e.KEY_LEFTMETA)
    source._handle_event(FakeEvent(e.EV_SYN, e.SYN_DROPPED, 0), "kb")
    _press(source, "kb", e.KEY_K)
    assert calls["cheatsheet"] == []


# ---------------------------------------------------------------------------
# Trackpad enrollment is explicit
# ---------------------------------------------------------------------------

def test_abs_events_from_an_unregistered_device_are_ignored():
    """Regression: _handle_event used to create a scroll detector for ANY
    device that emitted an EV_ABS event, which quietly enrolled graphics
    tablets, joysticks and lid switches as trackpads. Only devices whose
    capabilities advertise ABS_MT_POSITION_X are enrolled now."""
    source, calls = _scenario_source()
    S, T, Y = mod._ABS_MT_SLOT, mod._ABS_MT_TRACKING_ID, mod._ABS_MT_POSITION_Y
    X = mod._ABS_MT_POSITION_X
    events = [
        (e.EV_ABS, S, 0), (e.EV_ABS, T, 100), (e.EV_ABS, X, 10), (e.EV_ABS, Y, 100),
        (e.EV_ABS, S, 1), (e.EV_ABS, T, 200), (e.EV_ABS, X, 30), (e.EV_ABS, Y, 100),
    ]
    for y in range(120, 601, 20):
        events += [(e.EV_ABS, S, 0), (e.EV_ABS, Y, y),
                   (e.EV_ABS, S, 1), (e.EV_ABS, Y, y)]

    # NOT registered as a trackpad
    for type_, code, value in events:
        source._handle_event(FakeEvent(type_, code, value), "/dev/input/eventTablet")

    assert calls["mouse"] == []
    assert "/dev/input/eventTablet" not in source._trackpads


def test_register_trackpad_is_idempotent():
    source, _ = _scenario_source()
    first = source.register_trackpad("/dev/input/eventTP")
    assert source.register_trackpad("/dev/input/eventTP") is first


def test_health_starts_empty_and_counts_registered_devices():
    source, _ = _scenario_source()
    assert source.health() == {"readable": 0, "blocked": 0, "total": 0, "keyboards": 0}


def test_keyboard_probe_keys_are_real_codes():
    """A typo here would silently classify every keyboard as 'not a keyboard'
    and make the input-access warning fire on a perfectly healthy system."""
    for code in mod._KEYBOARD_PROBE_KEYS:
        assert isinstance(code, int) and code > 0
    assert e.KEY_A in mod._KEYBOARD_PROBE_KEYS
    assert e.KEY_SPACE in mod._KEYBOARD_PROBE_KEYS


# ---------------------------------------------------------------------------
# _discover must actually recognise a real trackpad
# ---------------------------------------------------------------------------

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
            # What python-evdev really returns by default: EV_ABS as a list
            # of (code, AbsInfo) tuples, not bare codes.
            return {t: ([(c, object()) for c in codes] if t == e.EV_ABS else codes)
                    for t, codes in self._capabilities.items()}
        return self._capabilities

    def close(self):
        self.closed = True


_MT_AXES = [e.ABS_X, e.ABS_Y, mod._ABS_MT_SLOT,
            mod._ABS_MT_POSITION_X, mod._ABS_MT_POSITION_Y,
            mod._ABS_MT_TRACKING_ID]
# A real touchpad advertises its finger-count tools (BTN_TOOL_FINGER, ...);
# a touchscreen reports BTN_TOUCH alone.
_TOUCHPAD_CAPS = {
    e.EV_KEY: [e.BTN_LEFT, e.BTN_TOUCH, e.BTN_TOOL_FINGER, e.BTN_TOOL_DOUBLETAP],
    e.EV_ABS: _MT_AXES,
}
_TOUCHSCREEN_CAPS = {e.EV_KEY: [e.BTN_TOUCH], e.EV_ABS: _MT_AXES}
_KEYBOARD_CAPS = {e.EV_KEY: [e.KEY_A, e.KEY_S, e.KEY_SPACE, e.KEY_LEFTMETA]}
_MOUSE_CAPS = {e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT], e.EV_REL: [e.REL_X, e.REL_Y]}


def _discover_with(monkeypatch, devices):
    """Runs EvdevSource._discover against a fake /dev/input population."""
    source, _ = make_source()
    paths = sorted(devices)
    monkeypatch.setattr(mod.glob, "glob", lambda pattern: list(paths))
    monkeypatch.setattr(mod.evdev, "list_devices", lambda: list(paths))
    monkeypatch.setattr(mod.evdev, "InputDevice", lambda path: devices[path])
    return source, source._discover()


def test_discover_enrolls_a_multitouch_trackpad(monkeypatch):
    """Regression: capabilities() reports EV_ABS as (code, AbsInfo) tuples,
    so `_ABS_MT_POSITION_X in capabilities[EV_ABS]` was ALWAYS False. No
    device was ever registered as a trackpad in production and two-finger
    scrolls never reached the keyboard/mouse split -- TrackpadScrollDetector
    only ever ran in these unit tests."""
    devices = {
        "/dev/input/event0": _FakeDevice("Touchpad", _TOUCHPAD_CAPS),
        "/dev/input/event1": _FakeDevice("Keyboard", _KEYBOARD_CAPS),
        "/dev/input/event2": _FakeDevice("Mouse", _MOUSE_CAPS),
    }
    _, found = _discover_with(monkeypatch, devices)
    by_path = {path: (trackpad_res is not None, is_keyboard)
               for path, _dev, trackpad_res, is_keyboard, _name in found}

    assert by_path["/dev/input/event0"] == (True, False)   # trackpad
    assert by_path["/dev/input/event1"] == (False, True)   # keyboard
    assert by_path["/dev/input/event2"] == (False, False)  # plain mouse


def test_discovered_trackpad_then_reports_scrolls(monkeypatch):
    """End-to-end: what _discover flags as a trackpad must actually produce
    mouse activity when two fingers scroll on it."""
    devices = {"/dev/input/event0": _FakeDevice("Touchpad", _TOUCHPAD_CAPS)}
    source, found = _discover_with(monkeypatch, devices)
    path, _dev, trackpad_res, _is_kbd, _name = found[0]
    assert trackpad_res is not None
    source.register_trackpad(path, trackpad_res)   # what _rescan does for a hit

    calls = []
    source._on_mouse_activity = calls.append
    _two_finger_scroll(source, path)
    assert calls, "a two-finger scroll on a discovered trackpad counted nothing"


@pytest.mark.parametrize("caps, props, expected", [
    # INPUT_PROP_* available: the kernel's pointer/direct flags decide.
    (_TOUCHPAD_CAPS, [mod._INPUT_PROP_POINTER], True),
    (_TOUCHPAD_CAPS, [mod._INPUT_PROP_DIRECT], False),
    (_TOUCHSCREEN_CAPS, [mod._INPUT_PROP_DIRECT], False),
    # No INPUT_PROP_* exposed: fall back to BTN_TOOL_FINGER.
    (_TOUCHPAD_CAPS, None, True),
    (_TOUCHSCREEN_CAPS, None, False),
])
def test_discover_enrolls_touchpads_but_not_touchscreens(
        monkeypatch, caps, props, expected):
    """Regression: a laptop touchscreen and its pen digitizer report the same
    ABS_MT axes as a touchpad, so every screen touch used to count as mouse
    navigation."""
    devices = {"/dev/input/event0": _FakeDevice("Device", caps, props)}
    _, found = _discover_with(monkeypatch, devices)
    assert (found[0][2] is not None) is expected


def test_discover_skips_devices_with_neither_keys_nor_rel(monkeypatch):
    devices = {"/dev/input/event0": _FakeDevice("HDMI audio", {})}
    _, found = _discover_with(monkeypatch, devices)
    assert found == []
    assert devices["/dev/input/event0"].closed
