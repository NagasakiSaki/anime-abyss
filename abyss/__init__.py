from pathlib import Path
import os
import secrets
import sqlite3

from flask import Flask, render_template
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine


db = SQLAlchemy()
login = LoginManager()
csrf = CSRFProtect()
login.login_view = "accounts.login_view"
login.login_message = "请先登录。"
login.login_message_category = "info"


@event.listens_for(Engine, "connect")
def configure_sqlite(connection, _record):
    if isinstance(connection, sqlite3.Connection):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        connection.execute("PRAGMA journal_mode=WAL")


def instance_secret(path):
    secret_file = path / ".secret"
    try:
        with secret_file.open("x", encoding="ascii") as handle:
            handle.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return secret_file.read_text(encoding="ascii").strip()


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    instance = Path(app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)
    production = os.environ.get("ABYSS_ENV") == "production"
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("ABYSS_SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.environ.get("ABYSS_DATABASE_URI", "sqlite:///abyss.sqlite3"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        ARCHIVE_DIRECTORY=instance / "incoming",
        COVER_CACHE_DIR=instance / "covers",
        COVER_CACHE_MAX_FILES=int(os.environ.get("ABYSS_COVER_MAX_FILES", "1500")),
        COVER_CACHE_MAX_MB=int(os.environ.get("ABYSS_COVER_MAX_MB", "192")),
        COVER_CACHE_TTL_DAYS=int(os.environ.get("ABYSS_COVER_TTL_DAYS", "14")),
        ENABLE_REMOTE_COVERS=os.environ.get("ABYSS_OFFLINE") != "1",
        ENABLE_LIVE_REFRESH=os.environ.get("ABYSS_OFFLINE") != "1",
        SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_HTTPONLY=True,
        MAX_CONTENT_LENGTH=128 * 1024,
    )
    if config:
        app.config.update(config)
    if not app.config["SECRET_KEY"]:
        if production:
            raise RuntimeError("Set ABYSS_SECRET_KEY before starting production.")
        app.config["SECRET_KEY"] = instance_secret(instance)

    db.init_app(app)
    login.init_app(app)
    csrf.init_app(app)

    from . import models
    from .commands import register_commands

    # Backward-compatible lightweight schema upgrade for existing local SQLite databases
    with app.app_context():
        db.create_all()
        with db.engine.begin() as conn:
            # Preserve legacy archives. Recover C from an untouched, full-precision
            # Bayesian score before refreshing any individual titles.
            run_cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(import_run)")}
            if "prior_mean" not in run_cols:
                conn.exec_driver_sql("ALTER TABLE import_run ADD COLUMN prior_mean REAL")
            columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(watch_entry)")}
            if "episodes_watched" not in columns:
                conn.exec_driver_sql(
                    "ALTER TABLE watch_entry ADD COLUMN episodes_watched INTEGER NOT NULL "
                    "DEFAULT 0 CHECK (episodes_watched BETWEEN 0 AND 99999)"
                )
            if "episode_total" not in columns:
                conn.exec_driver_sql(
                    "ALTER TABLE watch_entry ADD COLUMN episode_total INTEGER "
                    "CHECK (episode_total BETWEEN 1 AND 99999 AND episode_total >= episodes_watched)"
                )
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(anime)")}
            for col_name, col_type in (
                ("synced_at", "DATETIME"),
                ("polarization", "FLOAT"),
                ("bayes_score", "FLOAT"),
                ("completion_rate", "FLOAT"),
                ("drop_rate", "FLOAT"),
                ("watched_ratio", "REAL"),
                ("craft_score", "REAL"),
                ("franchise_count", "INTEGER"),
                ("independence_score", "REAL"),
                ("hardcore_score", "REAL"),
                ("directors", "JSON NOT NULL DEFAULT '[]'"),
                ("studios", "JSON NOT NULL DEFAULT '[]'"),
                ("infobox", "JSON NOT NULL DEFAULT '[]'"),
                ("region", "VARCHAR(16)"),
                ("source_type", "VARCHAR(16)"),
            ):
                if col_name not in cols:
                    conn.exec_driver_sql(f"ALTER TABLE anime ADD COLUMN {col_name} {col_type}")
            for index in models.Anime.__table__.indexes:
                index.create(bind=conn, checkfirst=True)

            from .domain import BAYES_PRIOR_M
            run_id = conn.exec_driver_sql(
                "SELECT id FROM import_run WHERE status='published' ORDER BY id DESC LIMIT 1"
            ).scalar()
            if run_id and conn.exec_driver_sql(
                "SELECT prior_mean FROM import_run WHERE id=?", (run_id,)
            ).scalar() is None:
                prior = conn.exec_driver_sql(
                    "SELECT bayes_score + (bayes_score-score)*rating_count/? FROM anime "
                    "WHERE active=1 AND synced_at IS NULL AND rating_count>0 AND score IS NOT NULL "
                    "AND bayes_score IS NOT NULL ORDER BY rating_count,id LIMIT 1", (BAYES_PRIOR_M,)
                ).scalar()
                if prior is None or not 1 <= prior <= 10:
                    prior = conn.exec_driver_sql(
                        "SELECT avg(score) FROM anime WHERE active=1 AND rating_count>0"
                    ).scalar()
                if prior is not None:
                    conn.exec_driver_sql("UPDATE import_run SET prior_mean=? WHERE id=?", (prior, run_id))
                    conn.exec_driver_sql(
                        "UPDATE anime SET bayes_score=(rating_count*score+?*?)/(rating_count+?) "
                        "WHERE active=1 AND synced_at IS NOT NULL AND rating_count>0 AND score IS NOT NULL",
                        (BAYES_PRIOR_M, prior, BAYES_PRIOR_M),
                    )

    from .views.accounts import bp as accounts
    from .views.catalog import bp as catalog
    from .views.library import bp as library
    from .views.admin import bp as admin
    from .domain import (
        DECADES, DEFAULT_WEIGHTS, DIMENSIONS, DISCOVERY_PRESETS, GENRE_LIST,
        PLATFORMS, REGIONS, SOURCES, STATUSES, TIER_NAMES, TIER_RANGES, TIERS,
    )

    for blueprint in (catalog, accounts, library, admin):
        app.register_blueprint(blueprint)
    register_commands(app)

    @login.user_loader
    def load_user(user_id):
        return db.session.get(models.User, int(user_id)) if user_id.isdecimal() else None

    app.jinja_env.globals.update(
        platforms=PLATFORMS,
        regions=REGIONS,
        sources=SOURCES,
        presets=DISCOVERY_PRESETS,
        statuses=STATUSES,
        tiers=TIERS,
        tier_names=TIER_NAMES,
        tier_ranges=TIER_RANGES,
        genres=GENRE_LIST,
        decades=DECADES,
        dimensions=DIMENSIONS,
        default_weights=DEFAULT_WEIGHTS,
    )

    @app.template_filter("amount")
    def amount(value):
        return f"{value:,}" if value is not None else "—"

    @app.template_filter("decimal")
    def decimal(value, places=1):
        return f"{value:.{places}f}" if value is not None else "—"

    @app.context_processor
    def active_snapshot():
        return {"snapshot": models.latest_import()}

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def error_page(error):
        messages = {
            400: "请求未通过校验。请刷新页面后重试。",
            403: "此操作需要管理员权限。",
            404: "没有找到请求的页面或作品。",
        }
        return render_template("error.html", code=error.code, message=messages[error.code]), error.code

    return app

