from datetime import UTC, datetime
from flask_login import UserMixin
from sqlalchemy import CheckConstraint, Index, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from . import db


def now_utc():
    return datetime.now(UTC).replace(tzinfo=None)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(32, collation="NOCASE"), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now_utc)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def verify_password(self, password):
        return check_password_hash(self.password_hash, password)


class Anime(db.Model):
    id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    name = db.Column(db.String(500), nullable=False)
    name_cn = db.Column(db.String(500), nullable=False)
    search_text = db.Column(db.Text, nullable=False)
    summary = db.Column(db.Text, nullable=False)
    date = db.Column(db.Date)
    year = db.Column(db.Integer)
    platform = db.Column(db.Integer, nullable=False)
    score = db.Column(db.Float)
    bgm_rank = db.Column(db.Integer)
    ratings = db.Column(db.JSON)
    favorites = db.Column(db.JSON)
    source_tags = db.Column(db.JSON, nullable=False)
    rating_count = db.Column(db.Integer)
    collection_count = db.Column(db.Integer)
    dispersion = db.Column(db.Float)
    polarization = db.Column(db.Float)
    bayes_score = db.Column(db.Float)
    completion_rate = db.Column(db.Float)
    drop_rate = db.Column(db.Float)
    watched_ratio = db.Column(db.Float)
    craft_score = db.Column(db.Float)
    franchise_count = db.Column(db.Integer)
    independence_score = db.Column(db.Float)
    hardcore_score = db.Column(db.Float)
    directors = db.Column(db.JSON, nullable=False, default=list)
    studios = db.Column(db.JSON, nullable=False, default=list)
    infobox = db.Column(db.JSON, nullable=False, default=list)
    region = db.Column(db.String(16))
    source_type = db.Column(db.String(16))
    active = db.Column(db.Boolean, default=True, nullable=False)
    reach = db.Column(db.Float)
    reach_n = db.Column(db.Integer)
    cohort_reach = db.Column(db.Float)
    cohort_n = db.Column(db.Integer)
    tier = db.Column(db.Integer)
    synced_at = db.Column(db.DateTime)
    genres = db.relationship("AnimeGenre", lazy="selectin", order_by="AnimeGenre.label")

    __table_args__ = (
        Index("ix_anime_release", "active", "platform", "year"),
        Index("ix_anime_reach", "active", "reach"),
        Index("ix_anime_tier", "active", "tier", "reach"),
        Index("ix_anime_bayes", "active", "bayes_score"),
        Index("ix_anime_hardcore", "active", "hardcore_score"),
        Index("ix_anime_bgm_rank", "active", "bgm_rank"),
        Index("ix_anime_region", "active", "region", "source_type"),
        # Cover aggregate queries and avoid sorting entire rows with large infobox/summary fields.
        Index("ix_anime_stats", active, score, year, rating_count),
        Index("ix_anime_rank_order", active, bgm_rank, bayes_score.desc(), reach.desc(), id),
        Index("ix_anime_votes", active, rating_count.desc(), id, reach),
        Index("ix_anime_tier_scores", active, tier, score.desc(), rating_count.desc(), id),
        Index("ix_anime_search", active, search_text, reach),
        Index("ix_anime_gems", active, reach, rating_count, bayes_score),
    )

    @property
    def title(self):
        return self.name_cn or self.name

    @property
    def genre_labels(self):
        return [genre.label for genre in self.genres]


class AnimeGenre(db.Model):
    anime_id = db.Column(db.ForeignKey("anime.id", ondelete="CASCADE"), primary_key=True)
    label = db.Column(db.String(32), primary_key=True, index=True)


class WatchEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    anime_id = db.Column(db.ForeignKey("anime.id"), nullable=False)
    status = db.Column(db.String(12), nullable=False)
    score = db.Column(db.Integer)
    episodes_watched = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    episode_total = db.Column(db.Integer)
    notes = db.Column(db.String(1000), nullable=False, default="")
    updated_at = db.Column(db.DateTime, nullable=False, default=now_utc)
    anime = db.relationship("Anime", lazy="joined")
    __mapper_args__ = {"version_id_col": updated_at, "version_id_generator": False}

    __table_args__ = (
        UniqueConstraint("user_id", "anime_id"),
        CheckConstraint("status in ('wish','doing','done','on_hold','dropped')"),
        CheckConstraint("score IS NULL OR score BETWEEN 1 AND 10"),
        CheckConstraint("episodes_watched BETWEEN 0 AND 99999"),
        CheckConstraint("episode_total BETWEEN 1 AND 99999 AND episode_total >= episodes_watched"),
    )


class AnimeRaterInsight(db.Model):
    """Sparse 7-day SQLite cache for on-demand Bangumi public commenter seniority analysis."""
    anime_id = db.Column(db.ForeignKey("anime.id", ondelete="CASCADE"), primary_key=True)
    sample_size = db.Column(db.Integer, nullable=False, default=0)
    total_comments = db.Column(db.Integer, nullable=False, default=0)
    raw_mean = db.Column(db.Float)
    weighted_mean = db.Column(db.Float)
    veteran_shift = db.Column(db.Float)
    veteran_count = db.Column(db.Integer, nullable=False, default=0)
    veteran_mean = db.Column(db.Float)
    newbie_count = db.Column(db.Integer, nullable=False, default=0)
    newbie_mean = db.Column(db.Float)
    pos_count = db.Column(db.Integer, nullable=False, default=0)
    pos_avg_years = db.Column(db.Float)
    pos_veteran_pct = db.Column(db.Float)
    neg_count = db.Column(db.Integer, nullable=False, default=0)
    neg_avg_years = db.Column(db.Float)
    neg_veteran_pct = db.Column(db.Float)
    pos_neg_age_gap = db.Column(db.Float)
    verdict_label = db.Column(db.String(32), nullable=False, default="样本不足")
    verdict_tone = db.Column(db.String(12), nullable=False, default="neu")
    brahmin_delta = db.Column(db.Float, nullable=False, default=0.0)
    fetched_at = db.Column(db.DateTime, nullable=False, default=now_utc)


class ImportRun(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(250), nullable=False)
    snapshot_date = db.Column(db.Date, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False, index=True)
    status = db.Column(db.String(12), nullable=False)
    rows_read = db.Column(db.Integer, nullable=False, default=0)
    anime_count = db.Column(db.Integer, nullable=False, default=0)
    skipped = db.Column(db.Integer, nullable=False, default=0)
    prior_mean = db.Column(db.Float)
    diagnostics = db.Column(db.JSON, nullable=False, default=list)
    imported_at = db.Column(db.DateTime, nullable=False, default=now_utc)


def latest_import():
    return db.session.scalar(
        db.select(ImportRun).where(ImportRun.status == "published")
        .order_by(ImportRun.id.desc()).limit(1)
    )

