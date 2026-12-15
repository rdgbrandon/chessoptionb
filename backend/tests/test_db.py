from sqlmodel import Session

from app.db import CoachNote, create_database, store


def note(text: str) -> CoachNote:
    return CoachNote(game_id="g", ply=1, side="white", prompt_version="V1", model="m", text=text)


def stored_text(database) -> str:
    with Session(database) as session:
        return session.get(CoachNote, ("g", 1, "white", "V1", "m")).text


def test_store_inserts_and_updates(tmp_path):
    database = create_database(tmp_path / "test.db")
    for text in ("first", "second"):
        with Session(database) as session:
            store(session, note(text))
        assert stored_text(database) == text


def test_store_survives_another_server_storing_the_same_row(tmp_path, monkeypatch):
    database = create_database(tmp_path / "test.db")
    with Session(database) as session:
        merge = session.merge

        def merge_too_late(row):
            """The other server stores its row after this one looked for it."""
            merged = merge(row)
            monkeypatch.undo()
            with Session(database) as other:
                store(other, note("theirs"))
            return merged

        monkeypatch.setattr(session, "merge", merge_too_late)
        store(session, note("ours"))
    assert stored_text(database) == "ours"
