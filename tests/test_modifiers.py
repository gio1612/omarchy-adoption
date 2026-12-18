from evdev import ecodes as e
from modifiers import MOD_BITS, ModifierState

PRESS, REPEAT, RELEASE = 1, 2, 0
SHIFT, CTRL, ALT, ALTGR, SUPER = 1, 2, 4, 8, 16


def test_mod_bits_table():
    assert MOD_BITS == {"shift": SHIFT, "ctrl": CTRL, "alt": ALT,
                        "altgr": ALTGR, "super": SUPER}


def test_heatmap_and_hyprland_masks():
    state = ModifierState()
    state.update("kb", e.KEY_LEFTMETA, PRESS)
    state.update("kb", e.KEY_LEFTSHIFT, PRESS)
    assert state.heatmap_mods() == SUPER | SHIFT
    assert state.hypr_mask() == 64 | 1


def test_altgr_and_alt_are_distinct_for_the_heatmap():
    state = ModifierState()
    state.update("kb", e.KEY_RIGHTALT, PRESS)
    assert state.heatmap_mods() == ALTGR
    assert state.hypr_mask() == 8
    assert not state.shortcut_held()   # AltGr types symbols
    state.update("kb", e.KEY_RIGHTALT, RELEASE)
    state.update("kb", e.KEY_LEFTALT, PRESS)
    assert state.heatmap_mods() == ALT
    assert state.shortcut_held()


def test_releasing_one_shift_keeps_the_other_held():
    state = ModifierState()
    state.update("kb", e.KEY_LEFTSHIFT, PRESS)
    state.update("kb", e.KEY_RIGHTSHIFT, PRESS)
    state.update("kb", e.KEY_LEFTSHIFT, RELEASE)
    assert state.heatmap_mods() == SHIFT


def test_modifiers_are_shared_across_keyboards():
    state = ModifierState()
    state.update("laptop", e.KEY_LEFTMETA, PRESS)
    state.update("corne", e.KEY_K, PRESS)
    assert state.hypr_mask() == 64


def test_forgetting_a_device_releases_only_its_modifiers():
    state = ModifierState()
    state.update("laptop", e.KEY_LEFTMETA, PRESS)
    state.update("corne", e.KEY_LEFTSHIFT, REPEAT)
    state.forget("laptop")
    assert state.heatmap_mods() == SHIFT


def test_non_modifiers_are_not_held():
    state = ModifierState()
    state.update("kb", e.KEY_A, PRESS)
    assert state.heatmap_mods() == 0
    assert not state.shortcut_held()
