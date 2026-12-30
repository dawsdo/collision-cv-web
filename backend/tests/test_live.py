from ml.live import MIN_FRAME_INTERVAL, LiveSession, LiveSessions

# --- frame limits ----------------------------------------------------------


def test_first_frame_is_accepted():
    assert LiveSession().claim(100.0) is None


def test_second_frame_is_turned_away_while_the_first_is_processed():
    session = LiveSession()
    session.claim(100.0)
    assert session.claim(105.0) == "busy"
    session.release()
    assert session.claim(105.0) is None


def test_frames_closer_than_the_limit_are_turned_away():
    session = LiveSession()
    session.claim(100.0)
    session.release()
    assert session.claim(100.0 + MIN_FRAME_INTERVAL * 0.9) == "rate"
    # A turned-away frame neither holds the session nor restarts the clock.
    assert session.claim(100.0 + MIN_FRAME_INTERVAL * 1.1) is None


def test_the_apps_own_capture_rate_is_never_limited():
    session = LiveSession()
    for i in range(50):
        assert session.claim(100.0 + i * 0.1) is None
        session.release()


def test_faster_clients_are_held_to_fifteen_frames_a_second():
    session = LiveSession()
    accepted = 0
    for i in range(1000):  # ten seconds at 100 frames a second
        if session.claim(i * 0.01) is None:
            accepted += 1
            session.release()
    assert accepted <= 150


# --- session bookkeeping ---------------------------------------------------


def test_sessions_are_separate_and_removed_on_close():
    sessions = LiveSessions()
    sessions.open("a")
    sessions.open("b")
    assert sessions.get("a") is not sessions.get("b")
    sessions.close("a")
    assert sessions.get("a") is None
    assert len(sessions) == 1


def test_closing_an_unknown_session_is_harmless():
    LiveSessions().close("never-opened")
