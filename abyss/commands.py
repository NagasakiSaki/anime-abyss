from datetime import date
from pathlib import Path

import click

from . import db
from .services.accounts import register
from .services.importer import ArchiveImportError, import_archive


def register_commands(app):
    @app.cli.command("init-db")
    def init_db():
        """Create the application database tables."""
        db.create_all()
        Path(app.config["ARCHIVE_DIRECTORY"]).mkdir(parents=True, exist_ok=True)
        click.echo("Database initialized.")

    @app.cli.command("import-bangumi")
    @click.argument("archive", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    @click.option("--snapshot-date", help="Override the archive date (YYYY-MM-DD).")
    @click.option("--sha256", help="Verify the archive against this SHA-256.")
    @click.option("--force", is_flag=True, help="Force re-publishing even if SHA-256 already exists.")
    def import_bangumi(archive, snapshot_date, sha256, force):
        """Publish a local Bangumi Archive snapshot."""
        try:
            day = date.fromisoformat(snapshot_date) if snapshot_date else None
            run_id, changed = import_archive(archive, day, sha256, force=force)
        except (ArchiveImportError, ValueError) as error:
            raise click.ClickException(str(error)) from error
        click.echo(f"Import {run_id}: {'published' if changed else 'already published'}.")

    @app.cli.command("create-admin")
    @click.argument("username")
    @click.password_option()
    def create_admin(username, password):
        """Create a new administrator account."""
        try:
            register(username, password, admin=True)
        except ValueError as error:
            raise click.ClickException(str(error)) from error
        click.echo("Administrator created.")

    @app.cli.command("prefetch-covers")
    @click.option("--limit", default=40, show_default=True, help="Number of top popular covers to cache locally.")
    def prefetch_covers_cmd(limit):
        """Politely cache official Bangumi covers locally for offline demos."""
        from sqlalchemy import select
        from .models import Anime
        from .services.covers import prefetch_covers

        ids = db.session.scalars(
            select(Anime.id)
            .where(Anime.active.is_(True), Anime.reach.is_not(None))
            .order_by(Anime.reach.desc(), Anime.id.asc())
            .limit(max(1, min(300, limit)))
        ).all()
        ok = prefetch_covers(ids)
        click.echo(f"Cached {ok}/{len(ids)} official covers under instance/covers/.")

    @app.cli.command("sync-latest-archive")
    def sync_latest_archive_cmd():
        """Check Bangumi Archive latest.json and hot-publish if a newer snapshot exists."""
        from .services.live_sync import LiveSyncError, sync_latest_archive

        try:
            info, run_id, changed = sync_latest_archive()
        except LiveSyncError as error:
            raise click.ClickException(str(error)) from error
        if not changed:
            click.echo(f"Already up to date ({info['name']}).")
        else:
            click.echo(f"Synced and published {info['name']} as Import #{run_id}.")

