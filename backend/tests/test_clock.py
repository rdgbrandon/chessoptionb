from app.analysis.clock import move_times

PGN = "1. e4 {[%clk 0:00:58]} e5 {[%clk 0:00:59.5]} 2. Nf3 {[%clk 0:00:05]} Nc6 {[%clk 0:00:50]} 3. Bb5 {[%clk 0:00:04]} *"


def test_time_spent_counts_from_the_players_own_last_move():
    times = move_times(PGN, "60")
    assert [time.spent_s for time in times] == [2, 0.5, 53, 9.5, 1]
    assert [time.remaining_s for time in times] == [58, 59.5, 5, 50, 4]


def test_time_trouble_starts_under_a_tenth_of_the_clock():
    assert [time.in_time_trouble for time in move_times(PGN, "60")] == [False, False, False, False, True]


def test_the_increment_is_not_thinking_time():
    assert move_times("1. e4 {[%clk 0:03:00]} *", "180+2")[0].spent_s == 2


def test_daily_games_and_missing_clocks_have_no_times():
    for times in (move_times(PGN, "1/86400"), move_times("1. e4 e5 *", "600")):
        assert all(time.spent_s is None and not time.in_time_trouble for time in times)
