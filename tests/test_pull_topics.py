from tools.pull_topics import merge, weave


def test_weave_alternates_site_then_book():
    assert weave(["s1", "s2", "s3"], ["b1"]) == ["s1", "b1", "s2", "s3"]
    assert weave([], ["b1", "b2"]) == ["b1", "b2"]


def test_book_topics_are_used_once():
    queue, seen, added = merge(weave(["s1"], ["b1"]), [], [])
    assert queue == ["s1", "b1"] and added == 2
    queue.clear()  # the daily runs consume the queue
    queue, seen, added = merge(weave(["s1"], ["b1"]), queue, seen)
    assert queue == [] and added == 0
