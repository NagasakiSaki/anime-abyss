from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
import hashlib
import json
from math import isfinite
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

from .. import db
from ..domain import (
    ALLOWED_PLATFORMS, ANIME_FRANCHISE_RELATIONS, BAYES_PRIOR_M, CohortReach,
    DEFAULT_PRIOR_MEAN, EXCLUDED_META_TAGS, GlobalReach, MIN_COHORT, PLATFORMS,
    POS_DIRECTOR, POS_STUDIO, RatingHistogram, ReachInput, STATUSES,
    bayesian_score, behavior_quality_score, behavioral_rates, classify_genres,
    classify_region, classify_source, craft_tag_score, hardcore_quality_score,
    iceberg_tier, independence_auteur_score, normalized_text,
    parse_bgm_infobox, reach_strength, watched_commitment_ratio,
)
from ..models import Anime, AnimeGenre, ImportRun

BATCH_SIZE = 500
RATING_KEYS = tuple(str(value) for value in range(1, 11))
ARCHIVE_NAME = re.compile(r"dump-(\d{4}-\d{2}-\d{2})\.(\d{6})Z\.zip")
MAX_MEMBER_SIZE = 3 * 1024 ** 3
MAX_LINE_SIZE = 8 * 1024 ** 2


class ArchiveImportError(ValueError):
    pass


def archive_date(filename):
    match = ARCHIVE_NAME.fullmatch(filename)
    if not match:
        raise ArchiveImportError("请输入快照日期，或使用官方归档文件名。")
    stamp = datetime.strptime(" ".join(match.groups()), "%Y-%m-%d %H%M%S").replace(tzinfo=UTC)
    return (stamp + timedelta(hours=8)).date()


def archive_hash(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def count_map(mapping, keys):
    if not isinstance(mapping, dict) or set(mapping) != set(keys):
        return None
    if any(type(value) is not int or not 0 <= value <= 2**31 - 1 for value in mapping.values()):
        return None
    return {key: mapping[key] for key in keys}


def text(value, limit):
    return value.strip()[:limit] if isinstance(value, str) else ""


def parse_anime(raw):
    anime_id = raw.get("id")
    name = text(raw.get("name"), 500)
    if type(anime_id) is not int or not 0 < anime_id <= 2**63 - 1 or not name:
        raise ValueError("条目 ID 或原名无效")

    name_cn = text(raw.get("name_cn"), 500)
    try:
        released = date.fromisoformat(raw.get("date") or "")
    except (TypeError, ValueError):
        released = None
    ratings = count_map(raw.get("score_details"), RATING_KEYS)
    favorites = count_map(raw.get("favorite"), STATUSES)
    histogram = RatingHistogram(tuple(ratings.values())) if ratings is not None else None
    score = raw.get("score")
    score = float(score) if (
        histogram and histogram.total and type(score) in (int, float) and 1 <= score <= 10 and isfinite(score)
    ) else None
    rank = raw.get("rank")
    rank = rank if type(rank) is int and 0 < rank <= 2**31 - 1 else None
    primary_tags = raw.get("meta_tags")
    primary_tags = [tag for tag in primary_tags if isinstance(tag, str)] if isinstance(primary_tags, list) else []
    raw_tag_objs = raw.get("tags") if isinstance(raw.get("tags"), list) else []
    source_tags = [
        text(tag.get("name"), 80) for tag in raw_tag_objs if isinstance(tag, dict)
    ]
    all_tags = list(dict.fromkeys(tag for tag in [*primary_tags, *source_tags] if tag))
    platform = raw.get("platform")
    platform = platform if type(platform) is int and platform in PLATFORMS else 0
    completion_rate, drop_rate, _ = behavioral_rates(favorites)
    watched_r = watched_commitment_ratio(favorites)
    rc_val = histogram.total if histogram else None
    beh_val = behavior_quality_score(favorites, rc_val)
    craft_val = craft_tag_score(primary_tags, raw_tag_objs)
    hardcore_val = hardcore_quality_score(beh_val, craft_val, None)
    model = {
        "id": anime_id, "name": name, "name_cn": name_cn, "summary": text(raw.get("summary"), 30_000),
        "search_text": normalized_text(name + "\n" + name_cn), "date": released,
        "year": released.year if released else None, "platform": platform,
        "score": score, "bgm_rank": rank, "ratings": ratings, "favorites": favorites,
        "rating_count": rc_val,
        "collection_count": sum(favorites.values()) if favorites is not None else None,
        "dispersion": histogram.standard_deviation if histogram else None,
        "polarization": histogram.polarization if histogram else None,
        "bayes_score": None,
        "completion_rate": completion_rate,
        "drop_rate": drop_rate,
        "watched_ratio": watched_r,
        "craft_score": craft_val,
        "franchise_count": None,
        "independence_score": None,
        "hardcore_score": hardcore_val,
        "directors": [],
        "studios": [],
        "infobox": parse_bgm_infobox(raw.get("infobox")),
        "region": classify_region(primary_tags, source_tags),
        "source_type": classify_source(primary_tags, source_tags),
        "source_tags": all_tags, "active": True, "reach": None, "reach_n": None,
        "cohort_reach": None, "cohort_n": None, "tier": None,
    }
    return model, classify_genres(primary_tags, source_tags), beh_val


def archive_rows(path):
    with ZipFile(path) as archive:
        matches = [member for member in archive.infolist() if member.filename == "subject.jsonlines"]
        if len(matches) != 1 or matches[0].file_size > MAX_MEMBER_SIZE:
            raise ArchiveImportError("需要一个大小有效的 subject.jsonlines。")
        with archive.open(matches[0]) as handle:
            line_no = 0
            while True:
                line = handle.readline(MAX_LINE_SIZE + 1)
                if not line:
                    break
                line_no += 1
                if len(line) > MAX_LINE_SIZE:
                    raise ArchiveImportError(f"第 {line_no} 行超出大小限制。")
                try:
                    raw = json.loads(line)
                except (UnicodeDecodeError, json.JSONDecodeError) as error:
                    raise ArchiveImportError(f"第 {line_no} 行不是有效的 JSON。") from error
                if not isinstance(raw, dict):
                    raise ArchiveImportError(f"第 {line_no} 行不是一个作品对象。")
                yield line_no, raw


def write_batch(connection, records, genres):
    if records:
        command = sqlite_insert(Anime.__table__)
        command = command.on_conflict_do_update(
            index_elements=[Anime.id],
            set_={key: command.excluded[key] for key in records[0] if key != "id"},
        )
        connection.execute(command, records)
        if genres:
            connection.execute(insert(AnimeGenre.__table__), genres)


def extract_archive_enrichment(path, active_ids):
    """Stream optional subject-relations, subject-persons, and person files from official Bangumi ZIP."""
    franchise_neighbors = defaultdict(set)
    has_relations = False
    has_staff = False
    anime_dir_pids = defaultdict(list)
    anime_studio_pids = defaultdict(list)
    needed_pids = set()

    with ZipFile(path) as archive:
        members = {m.filename: m for m in archive.infolist()}

        if "subject-relations.jsonlines" in members and members["subject-relations.jsonlines"].file_size <= MAX_MEMBER_SIZE:
            has_relations = True
            with archive.open(members["subject-relations.jsonlines"]) as handle:
                for raw_line in handle:
                    try:
                        row = json.loads(raw_line)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    sid = row.get("subject_id")
                    rid = row.get("related_subject_id")
                    if sid in active_ids and rid in active_ids and sid != rid and row.get("relation_type") in ANIME_FRANCHISE_RELATIONS:
                        franchise_neighbors[sid].add(rid)

        if (
            "subject-persons.jsonlines" in members
            and "person.jsonlines" in members
            and members["subject-persons.jsonlines"].file_size <= MAX_MEMBER_SIZE
            and members["person.jsonlines"].file_size <= MAX_MEMBER_SIZE
        ):
            has_staff = True
            with archive.open(members["subject-persons.jsonlines"]) as handle:
                for raw_line in handle:
                    # Fast byte-level pre-check avoids decoding ~90% of non-director/non-studio rows
                    if b'"position":2' not in raw_line and b'"position": 2' not in raw_line and b'"position":67' not in raw_line and b'"position": 67' not in raw_line:
                        continue
                    try:
                        row = json.loads(raw_line)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    sid = row.get("subject_id")
                    pos = row.get("position")
                    pid = row.get("person_id")
                    if sid not in active_ids or not isinstance(pid, int):
                        continue
                    if pos == POS_DIRECTOR:
                        if pid not in anime_dir_pids[sid] and len(anime_dir_pids[sid]) < 4:
                            anime_dir_pids[sid].append(pid)
                            needed_pids.add(pid)
                    elif pos == POS_STUDIO:
                        if pid not in anime_studio_pids[sid] and len(anime_studio_pids[sid]) < 3:
                            anime_studio_pids[sid].append(pid)
                            needed_pids.add(pid)

            person_names = {}
            if needed_pids:
                with archive.open(members["person.jsonlines"]) as handle:
                    for raw_line in handle:
                        try:
                            row = json.loads(raw_line)
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            continue
                        pid = row.get("id")
                        if pid in needed_pids:
                            pname = text(row.get("name"), 120)
                            if pname:
                                person_names[pid] = pname
        else:
            person_names = {}

    return has_relations, has_staff, franchise_neighbors, anime_dir_pids, anime_studio_pids, person_names


def publish_metrics(connection, candidates, scored_pairs, path, active_ids, behavior_map, craft_map):
    from sqlalchemy import bindparam

    global_reach = GlobalReach(candidates)
    cohort_reach = CohortReach(candidates)
    updates = []
    for row in candidates:
        reach, size = global_reach.measure(row)
        local, local_size = cohort_reach.measure(row, MIN_COHORT)
        if not row.platform or row.year is None:
            local, local_size = None, 0
        updates.append({
            "metric_id": row.anime_id, "reach": reach, "reach_n": size,
            "cohort_reach": local, "cohort_n": local_size, "tier": iceberg_tier(reach),
        })
    if updates:
        connection.execute(
            update(Anime.__table__).where(Anime.id == bindparam("metric_id"))
            .values(**{key: bindparam(key) for key in updates[0] if key != "metric_id"}),
            updates,
        )

    # Empirical Bayes weighted score computed against the actual snapshot prior mean C
    prior_mean = DEFAULT_PRIOR_MEAN
    bayes_map = {}
    if scored_pairs:
        prior_mean = sum(sc for _, sc, _ in scored_pairs) / len(scored_pairs)
        bayes_updates = []
        for aid, sc, rc in scored_pairs:
            bs = bayesian_score(sc, rc, prior_mean=prior_mean, prior_m=BAYES_PRIOR_M)
            bayes_map[aid] = bs
            bayes_updates.append({"b_id": aid, "bayes_score": bs})
        connection.execute(
            update(Anime.__table__).where(Anime.id == bindparam("b_id"))
            .values(bayes_score=bindparam("bayes_score")),
            bayes_updates,
        )

    # Enrich with franchise independence, auteur director track record & studios when present in ZIP
    has_relations, has_staff, franchise_neighbors, anime_dir_pids, anime_studio_pids, person_names = (
        extract_archive_enrichment(path, active_ids)
    )
    if has_relations or has_staff:
        # Compute Bayesian auteur track record per director across their active scored works
        dir_scores = defaultdict(list)
        if has_staff:
            for sid, pids in anime_dir_pids.items():
                bs = bayes_map.get(sid)
                if bs is not None:
                    for pid in pids:
                        dir_scores[pid].append(bs)
        dir_bayes_map = {}
        for pid, vals in dir_scores.items():
            if len(vals) >= 2:
                dir_bayes_map[pid] = (sum(vals) + 3.0 * prior_mean) / (len(vals) + 3.0)

        enrich_updates = []
        for sid in active_ids:
            f_cnt = len(franchise_neighbors.get(sid, ())) if has_relations else None
            d_pids = anime_dir_pids.get(sid, [])
            s_pids = anime_studio_pids.get(sid, [])
            dirs = [person_names[p] for p in d_pids if p in person_names]
            stus = [person_names[p] for p in s_pids if p in person_names]
            d_rep_vals = [dir_bayes_map[p] for p in d_pids if p in dir_bayes_map]
            d_bayes = max(d_rep_vals) if d_rep_vals else None
            indep = independence_auteur_score(f_cnt, d_bayes)
            hc = hardcore_quality_score(behavior_map.get(sid), craft_map.get(sid), indep)
            enrich_updates.append({
                "e_id": sid,
                "franchise_count": f_cnt,
                "independence_score": indep,
                "hardcore_score": hc,
                "directors": dirs,
                "studios": stus,
            })
        if enrich_updates:
            connection.execute(
                update(Anime.__table__).where(Anime.id == bindparam("e_id")).values(
                    franchise_count=bindparam("franchise_count"),
                    independence_score=bindparam("independence_score"),
                    hardcore_score=bindparam("hardcore_score"),
                    directors=bindparam("directors"),
                    studios=bindparam("studios"),
                ),
                enrich_updates,
            )
    return prior_mean


def import_archive(path, snapshot_date=None, expected_hash=None, force=False):
    path = Path(path)
    if not path.is_file() or path.suffix.lower() != ".zip":
        raise ArchiveImportError("请选择存在的 ZIP 归档。")
    try:
        snapshot_date = snapshot_date or archive_date(path.name)
        digest = archive_hash(path)
    except (OSError, ValueError) as error:
        raise ArchiveImportError(str(error)) from error
    if expected_hash and digest != expected_hash.strip().lower():
        raise ArchiveImportError("归档 SHA-256 与预期值不一致。")

    counts = {"rows_read": 0, "anime_count": 0, "skipped": 0}
    diagnostics = []

    def note(message):
        if len(diagnostics) < 40:
            diagnostics.append(message)

    run = {"filename": path.name[:250], "snapshot_date": snapshot_date, "sha256": digest}
    try:
        with db.engine.begin() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            if not force:
                prior = connection.execute(
                    select(ImportRun.id).where(ImportRun.sha256 == digest, ImportRun.status == "published")
                    .limit(1)
                ).scalar()
                if prior is not None:
                    return prior, False
                published_date = connection.execute(
                    select(ImportRun.snapshot_date).where(ImportRun.status == "published")
                    .order_by(ImportRun.snapshot_date.desc()).limit(1)
                ).scalar()
                if published_date is not None and snapshot_date < published_date:
                    raise ArchiveImportError("快照日期早于当前版本。")

            connection.execute(update(Anime.__table__).values(active=False, tier=None, reach=None,
                                                               reach_n=None, cohort_reach=None, cohort_n=None,
                                                               bayes_score=None, franchise_count=None,
                                                               independence_score=None, hardcore_score=None))
            connection.execute(delete(AnimeGenre.__table__))
            records, genres, candidates, scored_pairs = [], [], [], []
            behavior_map, craft_map = {}, {}
            seen = set()
            for line_no, raw in archive_rows(path):
                counts["rows_read"] += 1
                if raw.get("type") != 2:
                    continue
                if raw.get("nsfw") is not False:
                    counts["skipped"] += 1
                    if raw.get("nsfw") is not True:
                        note(f"第 {line_no} 行缺少有效的内容标记。")
                    continue
                plat = raw.get("platform")
                if type(plat) is not int or plat not in ALLOWED_PLATFORMS:
                    counts["skipped"] += 1
                    continue
                meta_raw = raw.get("meta_tags")
                if isinstance(meta_raw, list) and any(
                    isinstance(m, str) and ((m.strip().upper() if m.strip().isascii() else m.strip()) in EXCLUDED_META_TAGS)
                    for m in meta_raw
                ):
                    counts["skipped"] += 1
                    continue
                try:
                    anime, labels, beh_val = parse_anime(raw)
                except ValueError as error:
                    note(f"第 {line_no} 行 {error}。")
                    counts["skipped"] += 1
                    continue
                anime_id = anime["id"]
                if anime_id in seen:
                    note(f"第 {line_no} 行条目 {anime_id} 重复。")
                    counts["skipped"] += 1
                    continue
                seen.add(anime_id)
                behavior_map[anime_id] = beh_val
                craft_map[anime_id] = anime["craft_score"]
                if anime["ratings"] is None or anime["favorites"] is None:
                    note(f"条目 {anime_id} 的评分或收藏分布缺失。")
                records.append(anime)
                genres.extend({"anime_id": anime_id, "label": label} for label in labels)
                counts["anime_count"] += 1
                if anime["score"] is not None and anime["rating_count"]:
                    scored_pairs.append((anime_id, anime["score"], anime["rating_count"]))
                release = anime["date"]
                strength = reach_strength(anime["collection_count"], anime["rating_count"])
                if strength is not None and (release is None or release <= snapshot_date):
                    candidates.append(ReachInput(
                        anime_id, strength, anime["collection_count"] is not None,
                        anime["rating_count"] is not None, anime["platform"], anime["year"],
                    ))
                if len(records) >= BATCH_SIZE:
                    write_batch(connection, records, genres)
                    records.clear()
                    genres.clear()
            if not seen:
                raise ArchiveImportError("归档没有可发布的动画作品。")
            write_batch(connection, records, genres)
            run["prior_mean"] = publish_metrics(connection, candidates, scored_pairs, path, seen, behavior_map, craft_map)
            # Refresh the planner's tier and vote selectivity after each bulk publish.
            connection.exec_driver_sql("ANALYZE anime")
            result = connection.execute(
                insert(ImportRun.__table__).values(**run, **counts, status="published", diagnostics=diagnostics)
            )
            return result.inserted_primary_key[0], True
    except (ArchiveImportError, BadZipFile, NotImplementedError, OSError, SQLAlchemyError) as error:
        if isinstance(error, ArchiveImportError):
            message = str(error)
        elif isinstance(error, SQLAlchemyError):
            message = "数据库写入失败，请检查空间与数据库连接。"
        else:
            message = "无法读取归档，或 ZIP 已损坏。"
        with db.engine.begin() as connection:
            connection.execute(
                insert(ImportRun.__table__).values(
                    **run, **counts, status="failed", diagnostics=[message, *diagnostics]
                )
            )
        raise ArchiveImportError(message) from error

