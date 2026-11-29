from datetime import date
from pathlib import Path
import zipfile

import pytest
from sqlalchemy import select

from abyss import db
from abyss.models import Anime, ImportRun, WatchEntry
from abyss.services.accounts import register
from abyss.services.importer import ArchiveImportError, import_archive
from abyss.services.library import upsert_entry
from tests.conftest import build_mock_archive, default_mock_rows


def test_import_archive_filters_and_idempotency(app):
    incoming = Path(app.config["ARCHIVE_DIRECTORY"])
    archive = build_mock_archive(incoming, "dump-2026-11-24.210413Z.zip", default_mock_rows())

    with app.app_context():
        run_id, changed = import_archive(archive)
        assert changed is True

        # 7 clean anime/movies (1001..1007); book(2001), nsfw(2002), R18(2003), other/MV(2004), motion-comic(2005), PV(2006) excluded
        active_ids = set(db.session.scalars(select(Anime.id).where(Anime.active.is_(True))).all())
        assert active_ids == {1001, 1002, 1003, 1004, 1005, 1006, 1007}

        # Double-zero (1006) and future release (1007) have no reach/tier
        assert db.session.get(Anime, 1006).reach is None
        assert db.session.get(Anime, 1007).reach is None
        assert db.session.get(Anime, 1001).reach is not None
        assert db.session.get(Anime, 1001).bayes_score is not None
        assert db.session.get(Anime, 1001).tier in (0, 1)

        # Re-importing same SHA-256 is idempotent
        run_id_2, changed_2 = import_archive(archive)
        assert run_id_2 == run_id
        assert changed_2 is False


def test_import_enrichment_relations_and_staff(app):
    incoming = Path(app.config["ARCHIVE_DIRECTORY"])
    relations = [
        {"subject_id": 1001, "relation_type": 3, "related_subject_id": 1002, "order": 0},
        {"subject_id": 1001, "relation_type": 6, "related_subject_id": 1003, "order": 1},
    ]
    persons = [
        {"id": 501, "name": "模擬監督A", "type": 1},
        {"id": 601, "name": "模擬制作会社", "type": 2},
    ]
    subject_persons = [
        {"subject_id": 1001, "person_id": 501, "position": 2},
        {"subject_id": 1004, "person_id": 501, "position": 2},
        {"subject_id": 1004, "person_id": 601, "position": 67},
    ]
    archive = build_mock_archive(
        incoming, "dump-2026-11-24.210413Z.zip", default_mock_rows(),
        relations=relations, persons=persons, subject_persons=subject_persons,
    )
    with app.app_context():
        import_archive(archive)
        a1 = db.session.get(Anime, 1001)
        a4 = db.session.get(Anime, 1004)
        assert a1.franchise_count == 2
        assert a4.franchise_count == 0
        assert a4.directors == ["模擬監督A"]
        assert a4.studios == ["模擬制作会社"]
        assert a4.independence_score > a1.independence_score
        assert a4.hardcore_score is not None and a4.craft_score is not None


def test_import_rollback_preserves_previous_snapshot_and_watch_entries(app):
    incoming = Path(app.config["ARCHIVE_DIRECTORY"])
    valid_zip = build_mock_archive(incoming, "dump-2026-11-24.210413Z.zip", default_mock_rows())
    with app.app_context():
        import_archive(valid_zip)

        user = register("watcher", "secretpass123")
        upsert_entry(user.id, 1001, "done", 9, "很好看")

        # Corrupted ZIP must fail, log a failed ImportRun, and keep previous 7 active anime intact
        bad_zip = incoming / "dump-2026-12-01.000000Z.zip"
        bad_zip.write_bytes(b"not-a-valid-zip")
        with pytest.raises(ArchiveImportError):
            import_archive(bad_zip)

        active_count = db.session.query(Anime).filter_by(active=True).count()
        assert active_count == 7
        failed_run = db.session.scalar(
            select(ImportRun).where(ImportRun.status == "failed").order_by(ImportRun.id.desc())
        )
        assert failed_run is not None
        assert failed_run.diagnostics

        # Older snapshot date must be rejected
        older_zip = build_mock_archive(incoming, "dump-2026-11-01.000000Z.zip", default_mock_rows()[:2])
        with pytest.raises(ArchiveImportError):
            import_archive(older_zip)

        # Newer snapshot dropping anime 1001 soft-deactivates it without breaking WatchEntry FK
        newer_rows = [r for r in default_mock_rows() if r["id"] == 1002]
        newer_zip = build_mock_archive(incoming, "dump-2026-12-05.000000Z.zip", newer_rows)
        import_archive(newer_zip, snapshot_date=date(2026, 12, 5))

        db.session.expire_all()
        assert db.session.get(Anime, 1001).active is False
        entry = db.session.scalar(select(WatchEntry).where(WatchEntry.user_id == user.id, WatchEntry.anime_id == 1001))
        assert entry is not None and entry.score == 9
