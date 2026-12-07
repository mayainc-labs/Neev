from app.core.gstin import gstin_check_char, gstin_problem

# Public sample GSTINs with a correct check character.
VALID = ["27AAPFU0939F1ZV", "29AAGCB7383J1Z4", "07AAGFF2194N1Z1"]


def test_valid_samples() -> None:
    for gstin in VALID:
        assert gstin_problem(gstin) is None


def test_check_character() -> None:
    assert gstin_check_char("27AAPFU0939F1Z") == "V"


def test_typing_mistake_is_found() -> None:
    assert "check character" in (gstin_problem("27AAPFU0939F1ZW") or "")


def test_bad_shape_and_state() -> None:
    assert gstin_problem("27AAPFU0939F1Z") is not None
    assert gstin_problem("99AAPFU0939F1ZV") is not None
