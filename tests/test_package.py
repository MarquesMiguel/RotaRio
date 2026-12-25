import rotario


def test_package_is_importable():
    assert rotario.__name__ == "rotario"


def test_ci_rejects_failures():
    assert False, "deliberate failure, reverted in the next commit"
