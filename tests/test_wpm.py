from evdev import ecodes as e
from wpm import TypingBurst, TypingTracker


def test_a_bursts_clock_starts_at_its_first_keystroke():
    # 26 keystrokes over 10 s type 25 characters after the first: 5 words, 30 WPM.
    assert TypingBurst(0.0, 10000, 26).wpm == 30.0


def test_burst_closes_on_idle_gap():
    tracker = TypingTracker(idle_gap_ms=2000, min_keystrokes=2, min_duration_ms=100)
    t = 1000.0
    assert tracker.on_press(e.KEY_H, False, t, t) is None
    t += 0.2
    assert tracker.on_press(e.KEY_I, False, t, t) is None
    t += 3.0  # gap exceeds idle_gap_ms
    closed = tracker.on_press(e.KEY_A, False, t, t)
    assert closed is not None
    assert closed.keystroke_count == 2
    assert closed.duration_ms == 200


def test_presses_under_a_shortcut_modifier_are_not_typing():
    tracker = TypingTracker(min_keystrokes=1, min_duration_ms=0)
    assert tracker.on_press(e.KEY_C, True, 0.01, 0.01) is None
    assert tracker.flush(0.1) is None


def test_non_typing_keys_are_ignored():
    tracker = TypingTracker(min_keystrokes=1, min_duration_ms=0)
    tracker.on_press(e.KEY_F5, False, 0.0, 0.0)
    tracker.on_press(e.KEY_LEFTSHIFT, False, 0.0, 0.0)
    assert tracker.flush(0.1) is None


def test_short_burst_discarded():
    tracker = TypingTracker(min_keystrokes=5, min_duration_ms=300)
    t = 0.0
    for _ in range(3):
        tracker.on_press(e.KEY_A, False, t, t)
        t += 0.05
    assert tracker.flush(t) is None
