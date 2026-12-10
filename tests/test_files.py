"""Mainline story CCEC1665, a tester agent writes a story's tests without
seeing the code. A specialist has no shell, so it finds its way round its
working folder with two tools of its own, which reach nothing outside it."""

from dsl import FilesWorld


def test_listing_gives_every_file_in_the_folder(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card", "checks/steps/pay.txt": "pay", ".notes/job.txt": "x"})

    assert world.listed() == [".notes/job.txt", "checks/pay_check.txt", "checks/steps/pay.txt"]


def test_listing_can_be_kept_to_one_folder(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card", "steps/pay.txt": "pay"})

    assert world.listed("checks") == ["checks/pay_check.txt"]


def test_nothing_outside_the_folder_is_listed(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})
    world.beside_it({"engine/pay.txt": "takes the money"})

    assert world.listed("../engine") == []
    assert world.refused


def test_a_link_out_of_the_folder_is_not_followed(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})
    world.beside_it({"engine/pay.txt": "takes the money"})
    world.link("checks/engine", to="engine")
    world.link("checks/pay.txt", to="engine/pay.txt")

    assert world.listed() == ["checks/pay_check.txt"]
    assert world.found("money") == []


def test_a_long_listing_says_how_much_it_left_out(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({f"checks/check_{number:04}.txt": "x" for number in range(1200)})

    listed = world.listed()

    assert listed[0] == "checks/check_0000.txt"
    assert len(listed) == 1001
    assert "200 more" in listed[-1]


def test_a_folder_that_is_not_there_is_refused(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})

    assert world.listed("contracts") == []
    assert world.refused


def test_search_finds_the_lines_that_match(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "a shopper\npays by card\n", "checks/refund_check.txt": "refunds a card\n"})

    assert world.found("pays by \\w+") == ["checks/pay_check.txt:2: pays by card"]


def test_search_can_be_kept_to_one_folder(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card\n", "steps/pay.txt": "pays by card\n"})

    assert world.found("card", folder="steps") == ["steps/pay.txt:1: pays by card"]


def test_search_reaches_nothing_outside_the_folder(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card\n"})
    world.beside_it({"engine/pay.txt": "takes the money\n"})

    assert world.found("money", folder="..") == []
    assert world.refused


def test_a_pattern_that_cannot_be_read_is_refused(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card\n"})

    assert world.found("pays (by") == []
    assert world.refused


def test_a_file_that_is_not_text_is_passed_over(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card\n"})
    (world.work / "checks" / "till.bin").write_bytes(b"\xff\xfe card \x00\x81")

    assert world.found("card") == ["checks/pay_check.txt:1: pays by card"]
