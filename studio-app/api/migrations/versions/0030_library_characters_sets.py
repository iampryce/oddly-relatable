"""Shared library of characters and sets (M4a of docs/production-dashboard-plan.md)

Revision ID: 0030
Revises: 0029
Additive: three new tables (library_items, library_versions, library_angles) and one column on from_video_refs
(library_version_id). Data: every existing from_video_refs row is COPIED into the library as one item with version 1
(locked if the reference was locked) and the reference points to it. The reference's own columns are left exactly as
they were, so a downgrade loses nothing that existed before. Same-named references in different projects become separate
items: nothing is merged by guess. Last, the immutability triggers (PostgreSQL and SQLite): a locked version and the
angle pictures of a locked version refuse UPDATE and DELETE.
"""
import secrets
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

TEXTS = ("description", "headwear", "accessories", "torso_colour", "sheet_prompt")

# Database-level immutability (plan section 6a): a copy of oddstudio/immutability.py as text, so this migration never
# changes with the code. A locked version, and the angle pictures of a locked version, refuse UPDATE and DELETE; locking a
# draft is allowed; drafts and their angles stay editable and deletable.
LOCKED_VERSION = "A locked library version never changes. Make a new version instead."
LOCKED_ANGLE = "The angle pictures of a locked library version never change. Make a new version instead."

SQLITE = [
    f"""CREATE TRIGGER library_versions_no_update_locked BEFORE UPDATE ON library_versions
        WHEN OLD.status = 'locked' BEGIN SELECT RAISE(ABORT, '{LOCKED_VERSION}'); END""",
    f"""CREATE TRIGGER library_versions_no_delete_locked BEFORE DELETE ON library_versions
        WHEN OLD.status = 'locked' BEGIN SELECT RAISE(ABORT, '{LOCKED_VERSION}'); END""",
    f"""CREATE TRIGGER library_angles_no_update_locked BEFORE UPDATE ON library_angles
        WHEN (SELECT status FROM library_versions WHERE id = OLD.version_id) = 'locked'
        BEGIN SELECT RAISE(ABORT, '{LOCKED_ANGLE}'); END""",
    f"""CREATE TRIGGER library_angles_no_delete_locked BEFORE DELETE ON library_angles
        WHEN (SELECT status FROM library_versions WHERE id = OLD.version_id) = 'locked'
        BEGIN SELECT RAISE(ABORT, '{LOCKED_ANGLE}'); END""",
]

POSTGRES = [
    f"""CREATE OR REPLACE FUNCTION library_versions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF OLD.status = 'locked' THEN
            RAISE EXCEPTION '{LOCKED_VERSION}' USING ERRCODE = 'restrict_violation';
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END $$""",
    """CREATE TRIGGER library_versions_guard BEFORE UPDATE OR DELETE ON library_versions
        FOR EACH ROW EXECUTE FUNCTION library_versions_guard()""",
    f"""CREATE OR REPLACE FUNCTION library_angles_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF EXISTS (SELECT 1 FROM library_versions v WHERE v.id = OLD.version_id AND v.status = 'locked') THEN
            RAISE EXCEPTION '{LOCKED_ANGLE}' USING ERRCODE = 'restrict_violation';
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END $$""",
    """CREATE TRIGGER library_angles_guard BEFORE UPDATE OR DELETE ON library_angles
        FOR EACH ROW EXECUTE FUNCTION library_angles_guard()""",
]

DROP_SQLITE = ["DROP TRIGGER IF EXISTS library_angles_no_delete_locked", "DROP TRIGGER IF EXISTS library_angles_no_update_locked",
               "DROP TRIGGER IF EXISTS library_versions_no_delete_locked", "DROP TRIGGER IF EXISTS library_versions_no_update_locked"]
DROP_POSTGRES = ["DROP TRIGGER IF EXISTS library_angles_guard ON library_angles", "DROP FUNCTION IF EXISTS library_angles_guard()",
                 "DROP TRIGGER IF EXISTS library_versions_guard ON library_versions", "DROP FUNCTION IF EXISTS library_versions_guard()"]


def upgrade() -> None:
    op.create_table(
        "library_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gid", sa.String(20), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False, server_default="character"),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "library_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("item_id", sa.Integer(), nullable=False, index=True),
        sa.Column("number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(10), nullable=False, server_default="draft"),
        *[sa.Column(c, sa.Text(), nullable=False, server_default="") for c in (*TEXTS, "set_notes")],
        sa.Column("picture", sa.JSON(), nullable=True),
        sa.Column("files_history", sa.JSON(), nullable=True),
        sa.Column("voice", sa.JSON(), nullable=True),
        sa.Column("voice_history", sa.JSON(), nullable=True),
        sa.Column("text_history", sa.JSON(), nullable=True),
        sa.Column("source", sa.String(40), nullable=False, server_default="typed"),
        sa.Column("source_paste_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("item_id", "number", name="uq_library_version_number"),
    )
    op.create_table(
        "library_angles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version_id", sa.Integer(), nullable=False, index=True),
        sa.Column("label", sa.String(60), nullable=False, server_default=""),
        sa.Column("picture", sa.JSON(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )
    with op.batch_alter_table("from_video_refs") as b:
        b.add_column(sa.Column("library_version_id", sa.Integer(), nullable=True))
        b.create_index("ix_from_video_refs_library_version_id", ["library_version_id"])

    # copy every existing reference into the library (version 1); the reference row itself is not changed otherwise
    conn = op.get_bind()
    meta = sa.MetaData()
    refs = sa.Table("from_video_refs", meta, autoload_with=conn)
    items = sa.Table("library_items", meta, autoload_with=conn)
    versions = sa.Table("library_versions", meta, autoload_with=conn)
    stamp = datetime.now(timezone.utc)
    used = set()
    for r in conn.execute(sa.select(refs).order_by(refs.c.id)).mappings().all():
        kind = r["kind"] if r["kind"] in ("character", "set") else "character"
        while True:
            gid = f"{'set' if kind == 'set' else 'chr'}_{secrets.token_hex(4)}"
            if gid not in used:
                used.add(gid)
                break
        item_id = conn.execute(items.insert().values(gid=gid, kind=kind, name=r["name"], created_at=r["created_at"] or stamp,
                                                     archived_at=None)).inserted_primary_key[0]
        locked = r["locked_at"]
        ver_id = conn.execute(versions.insert().values(
            item_id=item_id, number=1, status="locked" if locked else "draft",
            **{c: r[c] or "" for c in TEXTS}, set_notes="", picture=r["picture"], files_history=r["files_history"] or [],
            voice=r["voice"], voice_history=r["voice_history"] or [], text_history=r["text_history"] or [],
            source="moved from project", source_paste_id=None, created_at=r["created_at"] or stamp, locked_at=locked,
        )).inserted_primary_key[0]
        conn.execute(refs.update().where(refs.c.id == r["id"]).values(library_version_id=ver_id))

    # the triggers come last, after the copied rows (some are already locked)
    for sql in (POSTGRES if conn.dialect.name == "postgresql" else SQLITE):
        op.execute(sql)


def downgrade() -> None:
    for sql in (DROP_POSTGRES if op.get_bind().dialect.name == "postgresql" else DROP_SQLITE):
        op.execute(sql)
    with op.batch_alter_table("from_video_refs") as b:
        b.drop_index("ix_from_video_refs_library_version_id")
        b.drop_column("library_version_id")
    op.drop_table("library_angles")
    op.drop_table("library_versions")
    op.drop_table("library_items")
