"""The layer cheat sheet: a .vil in, every layer's keys out, through
keymap.load_keymap and the daemon's `keymap` command."""

import asyncio
import json
import os
import shutil
import time

import daemon as mod
import pytest
from keymap import KeymapError, load_keymap

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "mini.vil")
WRITTEN = time.mktime((2026, 12, 17, 12, 0, 0, 0, 0, -1))  # local noon

BINDS = [
    {"modmask": 64, "key": "", "keycode": 10, "submap": "", "mouse": False,
     "description": "Switch to workspace 1"},
    {"modmask": 69, "key": "LEFT", "keycode": 0, "submap": "", "mouse": False,
     "description": "Move window to left monitor"},
    # Inside a submap, so not what Super+W does from the desktop.
    {"modmask": 64, "key": "W", "keycode": 0, "submap": "resize", "mouse": False,
     "description": "Shrink"},
]


@pytest.fixture
def vil(tmp_path):
    path = tmp_path / "board.vil"
    shutil.copy(FIXTURE, path)
    os.utime(path, (WRITTEN, WRITTEN))
    return str(path)


def _layer(keymap, index):
    return next(layer for layer in keymap["layers"] if layer["index"] == index)


def _key(keymap, index, row, col):
    return next(k for k in _layer(keymap, index)["keys"] if (k["row"], k["col"]) == (row, col))


def test_a_vil_reads_as_named_layers_with_labelled_keys(vil):
    assert load_keymap(vil, BINDS, "latam") == {
        "source": vil,
        "generated": "2026-12-17",
        "layout": "latam",
        "geometry": [
            {"row": 0, "col": 0, "x": 0.5, "y": 1.375, "w": 1, "h": 1, "r": 0},
            {"row": 0, "col": 1, "x": 1.5, "y": 1.375, "w": 1, "h": 1, "r": 0},
            {"row": 0, "col": 2, "x": 2.5, "y": 1.125, "w": 1, "h": 1, "r": 0},
            {"row": 0, "col": 3, "x": 3.5, "y": 1.0, "w": 1, "h": 1, "r": 0},
            {"row": 1, "col": 1, "x": 1.5, "y": 2.375, "w": 1, "h": 1, "r": 0},
            {"row": 1, "col": 2, "x": 2.5, "y": 2.125, "w": 1, "h": 1, "r": 0},
            {"row": 1, "col": 7, "x": 10.0, "y": 2.25, "w": 1, "h": 1, "r": 0},
            {"row": 1, "col": 8, "x": 11.0, "y": 2.125, "w": 1, "h": 1, "r": 0},
            {"row": 1, "col": 11, "x": 14.0, "y": 2.375, "w": 1, "h": 1, "r": 0},
            {"row": 2, "col": 7, "x": 10.0, "y": 3.25, "w": 1, "h": 1, "r": 0},
            {"row": 3, "col": 3, "x": 4.0, "y": 4.3, "w": 1, "h": 1, "r": 0},
            {"row": 3, "col": 4, "x": 5.1, "y": 4.42, "w": 1, "h": 1, "r": 15},
            {"row": 3, "col": 7, "x": 10.4, "y": 4.42, "w": 1, "h": 1, "r": -15},
            {"row": 3, "col": 8, "x": 11.5, "y": 4.3, "w": 1, "h": 1, "r": 0},
        ],
        "layers": [
            {"index": 0, "name": "Base", "role": "base", "held_by": None, "keys": [
                {"row": 0, "col": 0, "label": "Tab", "detail": "", "kind": "edit"},
                {"row": 0, "col": 1, "label": "Q", "detail": "", "kind": "alpha"},
                {"row": 1, "col": 11, "label": "Ñ", "detail": "", "kind": "alpha"},
                {"row": 3, "col": 3, "label": "Win", "detail": "hold", "kind": "layer",
                 "holds": 2},
                {"row": 3, "col": 4, "label": "Space", "detail": "hold: Nav", "kind": "layer",
                 "holds": 1},
                {"row": 3, "col": 7, "label": "Bksp", "detail": "", "kind": "edit"},
                {"row": 3, "col": 8, "label": "Super", "detail": "", "kind": "mod"},
            ]},
            {"index": 1, "name": "Nav", "role": "nav", "held_by": "Space", "keys": [
                {"row": 0, "col": 0, "label": "New tab", "detail": "Ctrl+T", "kind": "edit"},
                {"row": 1, "col": 7, "label": "←", "detail": "", "kind": "nav"},
                {"row": 1, "col": 8, "label": "↓", "detail": "", "kind": "nav"},
                {"row": 2, "col": 7, "label": "To mon ←", "detail": "Ctrl+Shift+Super+←",
                 "kind": "wm", "description": "Move window to left monitor"},
            ]},
            {"index": 2, "name": "Win", "role": "win", "held_by": "left thumb", "keys": [
                {"row": 0, "col": 1, "label": "WS 1", "detail": "Super+1", "kind": "wm",
                 "description": "Switch to workspace 1"},
                {"row": 0, "col": 2, "label": "Super+W", "detail": "", "kind": "wm"},
                {"row": 0, "col": 3, "label": "Super+F", "detail": "", "kind": "wm"},
                {"row": 1, "col": 1, "label": "(", "detail": "Shift+8", "kind": "sym"},
                {"row": 1, "col": 2, "label": "@", "detail": "AltGr+Q", "kind": "sym"},
            ]},
        ],
    }


def test_symbols_follow_the_os_layout(vil):
    us = load_keymap(vil, BINDS, "us")
    assert us["layout"] == "us"
    assert _key(us, 0, 1, 11)["label"] == ";"
    assert _key(us, 2, 1, 1)["label"] == "*"
    # US has no AltGr symbols: the chord is what the key sends.
    assert _key(us, 2, 1, 2)["label"] == "AltGr+Q"


def test_an_unknown_layout_reads_as_us(vil):
    assert load_keymap(vil, BINDS, "dvorak-x")["layout"] == "us"
    assert load_keymap(vil, BINDS, None)["layout"] == "us"


def test_without_binds_a_chord_reads_as_the_chord(vil):
    keymap = load_keymap(vil, [], "latam")
    assert _key(keymap, 2, 0, 1) == {"row": 0, "col": 1, "label": "Super+1", "detail": "",
                                     "kind": "wm"}
    assert _key(keymap, 1, 2, 7)["label"] == "Ctrl+Shift+Super+←"


def test_names_can_be_given(vil):
    keymap = load_keymap(vil, BINDS, "latam", names=["Alpha", "Arrows", "Windows"])
    assert [layer["name"] for layer in keymap["layers"]] == ["Alpha", "Arrows", "Windows"]
    assert _key(keymap, 0, 3, 4)["detail"] == "hold: Arrows"


@pytest.mark.parametrize("content, message", [
    ("{not json", "not valid JSON"),
    ('{"layout": "nope"}', "no Vial layout"),
    ('{"layout": [[]]}', "no Vial layout"),
])
def test_a_file_that_is_not_a_vial_layout_is_refused(tmp_path, content, message):
    path = tmp_path / "bad.vil"
    path.write_text(content)
    with pytest.raises(KeymapError, match=message):
        load_keymap(str(path), [], "latam")


# ----------------------------------------------------------- the command

@pytest.fixture
def tracker(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))

    async def layout(signature=None):
        return "latam"
    monkeypatch.setattr(mod, "keyboard_layout", layout)
    return mod.Daemon(db_path=str(tmp_path / "tracker.db"))


def request(tracker, **params):
    message = {"v": 2, "id": 7, "command": "keymap", **params}
    return asyncio.run(tracker.handle_request(message, mod.Client(None)))


def test_the_keymap_command_answers_with_the_interpretation(tracker, vil):
    tracker.hypr_binds = BINDS
    reply = request(tracker, path=vil)
    assert reply["ok"], reply
    assert reply["result"] == load_keymap(vil, BINDS, "latam")


@pytest.mark.parametrize("path", [None, 42, "board.vil", "/tmp/board.json", "/tmp/a\0.vil"])
def test_the_path_must_be_an_absolute_vil_path(tracker, path):
    reply = request(tracker) if path is None else request(tracker, path=path)
    assert reply["error"]["code"] == "invalid_value"


def test_a_path_that_is_not_a_readable_layout_is_reported(tracker, tmp_path):
    (tmp_path / "dir.vil").mkdir()
    big = tmp_path / "big.vil"
    big.write_bytes(b" " * ((1 << 20) + 1))
    for path in (tmp_path / "missing.vil", tmp_path / "dir.vil", big):
        reply = request(tracker, path=str(path))
        assert reply["error"]["code"] == "keymap_unavailable", path


def test_an_edited_file_is_read_again(tracker, vil):
    first = request(tracker, path=vil)["result"]
    assert _key(first, 0, 0, 1)["label"] == "Q"

    with open(vil) as handle:
        doc = json.load(handle)
    doc["layout"][0][0][1] = "KC_W"
    with open(vil, "w") as handle:
        json.dump(doc, handle)
    os.utime(vil, (WRITTEN + 60, WRITTEN + 60))

    assert _key(request(tracker, path=vil)["result"], 0, 0, 1)["label"] == "W"


def test_reloaded_binds_relabel_the_chords(tracker, vil):
    assert _key(request(tracker, path=vil)["result"], 2, 0, 1)["label"] == "Super+1"
    tracker.hypr_binds = BINDS
    assert _key(request(tracker, path=vil)["result"], 2, 0, 1)["label"] == "WS 1"
