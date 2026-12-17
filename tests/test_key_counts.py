from evdev import ecodes as e
from key_counts import MOD_BITS, KeyCounter, device_label, key_name

PRESS, REPEAT, RELEASE = 1, 2, 0
KB = "DH747 W Corne"
SHIFT, CTRL, ALT, ALTGR, SUPER = 1, 2, 4, 8, 16


def tap(counter, code, device=KB):
    counter.on_key(device, code, PRESS)
    counter.on_key(device, code, RELEASE)


def test_counts_presses_not_autorepeat_or_release():
    counter = KeyCounter()
    counter.on_key(KB, e.KEY_A, PRESS)
    for _ in range(30):
        counter.on_key(KB, e.KEY_A, REPEAT)
    counter.on_key(KB, e.KEY_A, RELEASE)
    tap(counter, e.KEY_A)
    assert counter.drain() == {(KB, e.KEY_A, 0): 2}


def test_mouse_and_touch_buttons_are_not_keys():
    counter = KeyCounter()
    for code in (e.BTN_LEFT, e.BTN_RIGHT, e.BTN_TOUCH, e.BTN_TOOL_FINGER):
        tap(counter, code)
    assert counter.drain() == {}


def test_altgr_and_alt_are_distinct_bits():
    counter = KeyCounter()
    counter.on_key(KB, e.KEY_RIGHTALT, PRESS)
    tap(counter, e.KEY_Q)            # AltGr+Q is "@" on Spanish LatAm
    counter.on_key(KB, e.KEY_RIGHTALT, RELEASE)
    counter.on_key(KB, e.KEY_LEFTALT, PRESS)
    tap(counter, e.KEY_TAB)
    counter.on_key(KB, e.KEY_LEFTALT, RELEASE)
    counts = counter.drain()
    assert counts[(KB, e.KEY_Q, ALTGR)] == 1
    assert counts[(KB, e.KEY_TAB, ALT)] == 1


def test_modifier_press_counts_with_the_other_modifiers_held():
    counter = KeyCounter()
    counter.on_key(KB, e.KEY_LEFTCTRL, PRESS)
    counter.on_key(KB, e.KEY_LEFTSHIFT, PRESS)
    counter.on_key(KB, e.KEY_LEFTSHIFT, REPEAT)
    tap(counter, e.KEY_T)
    counter.on_key(KB, e.KEY_LEFTSHIFT, RELEASE)
    counter.on_key(KB, e.KEY_LEFTCTRL, RELEASE)
    tap(counter, e.KEY_T)
    assert counter.drain() == {
        (KB, e.KEY_LEFTCTRL, 0): 1,
        (KB, e.KEY_LEFTSHIFT, CTRL): 1,
        (KB, e.KEY_T, CTRL | SHIFT): 1,
        (KB, e.KEY_T, 0): 1,
    }


def test_releasing_one_shift_keeps_the_other_held():
    counter = KeyCounter()
    counter.on_key(KB, e.KEY_LEFTSHIFT, PRESS)
    counter.on_key(KB, e.KEY_RIGHTSHIFT, PRESS)
    counter.on_key(KB, e.KEY_LEFTSHIFT, RELEASE)
    tap(counter, e.KEY_A)
    assert counter.drain()[(KB, e.KEY_A, SHIFT)] == 1


def test_modifiers_are_shared_across_keyboards():
    counter = KeyCounter()
    counter.on_key("Laptop", e.KEY_LEFTMETA, PRESS)
    tap(counter, e.KEY_K, device=KB)
    assert counter.drain()[(KB, e.KEY_K, SUPER)] == 1


def test_drain_resets():
    counter = KeyCounter()
    tap(counter, e.KEY_A)
    assert counter.drain()
    assert counter.drain() == {}


def test_mod_bits_table():
    assert MOD_BITS == {"shift": SHIFT, "ctrl": CTRL, "alt": ALT,
                        "altgr": ALTGR, "super": SUPER}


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
