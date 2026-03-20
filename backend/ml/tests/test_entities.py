from backend.ml.src.entities import extract_entities


def test_extract_student_and_loan_id():
    out = extract_entities("renew loan id 45 for student s1234567")
    assert out["loanId"] == 45
    assert out["studentNumber"] == "s1234567"


def test_extract_book_title_and_amount():
    out = extract_entities("Do you have \"Atomic Habits\" latest edition for AED 25?")
    assert out["bookTitle"] == "Atomic Habits"
    assert out["amount"] == 25.0


def test_extract_none_when_missing():
    out = extract_entities("hello")
    assert out["loanId"] is None
    assert out["bookId"] is None
    assert out["fineId"] is None
    assert out["amount"] is None


def test_extract_book_title_from_natural_search_phrase():
    out = extract_entities("search catalog for organic chemistry")
    assert out["bookTitle"] == "organic chemistry"


def test_extract_book_title_from_do_you_have_phrase():
    out = extract_entities("Do you have Organic Chemistry by Bruice?")
    assert out["bookTitle"] == "Organic Chemistry by Bruice"


def test_extract_book_title_from_recommendation_phrase():
    out = extract_entities("I need organic chemistry textbook recommendations")
    assert out["bookTitle"] == "organic chemistry"


def test_extract_book_title_from_messy_spoken_phrase():
    out = extract_entities("hey i heard a book named dan browns angles demon something can u find that?")
    assert out["bookTitle"] is not None
    assert "angle" in out["bookTitle"].lower() or "demon" in out["bookTitle"].lower()
