from evdev import ecodes as e
from key_counts import KeyCounter, device_label, key_name

KB = "DH747 W Corne"


def test_counts_presses_per_device_code_and_mods():
    counter = KeyCounter()
    counter.on_press(KB, e.KEY_A, 0)
    counter.on_press(KB, e.KEY_A, 0)
    counter.on_press(KB, e.KEY_A, 1)
    counter.on_press("Laptop", e.KEY_A, 0)
    assert counter.drain() == {(KB, e.KEY_A, 0): 2, (KB, e.KEY_A, 1): 1,
                               ("Laptop", e.KEY_A, 0): 1}


def test_mouse_and_touch_buttons_are_not_keys():
    counter = KeyCounter()
    for code in (e.BTN_LEFT, e.BTN_RIGHT, e.BTN_TOUCH, e.BTN_TOOL_FINGER):
        counter.on_press(KB, code, 0)
    assert counter.drain() == {}


def test_drain_resets():
    counter = KeyCounter()
    counter.on_press(KB, e.KEY_A, 0)
    assert counter.drain()
    assert counter.drain() == {}


def test_device_label_groups_sibling_nodes():
    assert device_label("DH747 W Corne Consumer Control") == "DH747 W Corne"
    assert device_label("DH747 W Corne System Control") == "DH747 W Corne"
    assert device_label("DH747 W Corne") == "DH747 W Corne"
    assert device_label("AT Translated Set 2 keyboard") == "AT Translated Set 2 keyboard"


def test_key_name():
    assert key_name(e.KEY_A) == "KEY_A"
    assert key_name(e.KEY_RIGHTALT) == "KEY_RIGHTALT"
    assert key_name(e.KEY_MUTE) == "KEY_MUTE"   # shares 113 with a range marker
    assert key_name(0xFF) == "KEY_255"
