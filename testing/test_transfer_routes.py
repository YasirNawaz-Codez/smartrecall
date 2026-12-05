"""Route tests for deck CSV export and import."""

import io

from backend.models import card as card_model
from backend.models import deck as deck_model
from conftest import query_rows


def _deck():
    deck_id = deck_model.create_deck("Biology")
    card_model.save_cards(
        deck_id,
        [
            {"question": "Powerhouse of the cell?", "answer": "Mitochondria"},
            {"question": "The sky is blue.", "answer": "true", "question_type": "true_false"},
        ],
    )
    return deck_id


def _upload(client, data, filename="geo.csv", name=None):
    form = {"file": (io.BytesIO(data), filename)}
    if name is not None:
        form["name"] = name
    return client.post("/decks/import", data=form, content_type="multipart/form-data")


def test_export_downloads_csv_attachment(client):
    deck_id = _deck()
    response = client.get(f"/deck/{deck_id}/export")

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "attachment" in response.headers["Content-Disposition"]
    assert ".csv" in response.headers["Content-Disposition"]
    text = response.get_data(as_text=True)
    assert "question,answer,question_type,options" in text
    assert "Mitochondria" in text


def test_export_missing_deck_is_404(client):
    assert client.get("/deck/999/export").status_code == 404


def test_export_database_failure_shows_home_with_error(client, empty_db):
    response = client.get("/deck/1/export")
    assert response.status_code == 500
    assert "Something went wrong" in response.get_data(as_text=True)


def test_import_creates_deck_and_redirects_to_it(client, db_path):
    response = _upload(client, b"question,answer\nCapital of France?,Paris\n", name="Geo")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/deck/1")
    assert query_rows(db_path, "SELECT name FROM decks") == [("Geo",)]
    assert query_rows(db_path, "SELECT question, answer FROM cards") == [
        ("Capital of France?", "Paris")
    ]


def test_import_uses_file_name_when_no_deck_name_given(client, db_path):
    _upload(client, b"question,answer\nq,a\n", filename="biology notes.csv")
    assert query_rows(db_path, "SELECT name FROM decks") == [("biology notes",)]


def test_export_then_import_round_trip(client, db_path):
    deck_id = _deck()
    exported = client.get(f"/deck/{deck_id}/export").get_data()

    response = _upload(client, exported, name="Copy")

    assert response.status_code == 302
    assert query_rows(db_path, "SELECT COUNT(*) FROM cards WHERE deck_id = 2") == [(2,)]
    assert query_rows(
        db_path, "SELECT question_type FROM cards WHERE deck_id = 2 ORDER BY id"
    ) == [("flashcard",), ("true_false",)]


def test_import_without_file_is_400(client):
    response = client.post("/decks/import", data={}, content_type="multipart/form-data")
    assert response.status_code == 400
    assert "Choose a CSV file" in response.get_data(as_text=True)


def test_import_bad_row_saves_nothing_and_names_the_row(client, db_path):
    response = _upload(client, b"question,answer\nGood,Yes\n,missing question\n")

    assert response.status_code == 400
    assert "Row 3" in response.get_data(as_text=True)
    assert query_rows(db_path, "SELECT COUNT(*) FROM decks") == [(0,)]


def test_import_database_failure_is_500(client, db_path, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("Could not save the deck.")

    monkeypatch.setattr("backend.services.csv_service.import_deck_csv", boom)
    response = _upload(client, b"question,answer\nq,a\n")
    assert response.status_code == 500
    assert "Could not save the deck." in response.get_data(as_text=True)


def test_home_page_has_import_form_and_deck_page_has_export_link(client):
    deck_id = _deck()
    home = client.get("/").get_data(as_text=True)
    assert 'action="/decks/import"' in home and 'enctype="multipart/form-data"' in home
    assert f"/deck/{deck_id}/export" in client.get(f"/deck/{deck_id}").get_data(as_text=True)
