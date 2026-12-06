"""What a run shows: one line per event on screen, everything in its log."""

from mainline_cli.output import Output


def test_events_go_on_screen_and_in_the_log(tmp_path):
    shown = []
    output = Output(tmp_path / "run.log", show=shown.append)

    output.event("Claimed 'Shoppers can pay'.")
    output.detail("tester: reading test/acceptance/test_pay.rb")
    output.close()

    assert shown == ["Claimed 'Shoppers can pay'."]
    assert (tmp_path / "run.log").read_text().splitlines() == [
        "Claimed 'Shoppers can pay'.", "tester: reading test/acceptance/test_pay.rb"]


def test_verbose_shows_the_details_too(tmp_path):
    shown = []
    output = Output(tmp_path / "run.log", show=shown.append, verbose=True)

    output.detail("tester: reading test/acceptance/test_pay.rb")

    assert shown == ["tester: reading test/acceptance/test_pay.rb"]
