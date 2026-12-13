"""Database-level immutability (docs/production-dashboard-plan.md section 6a: M4a, M4b and M4d).

M4d (migration 0036): a locked frame (from_video_frames, status 'locked', set by the owner's "Approve this frame" click)
never changes: UPDATE and DELETE of it are refused (checks 9 and 10); locking a draft frame is allowed and a draft frame can
still be edited and deleted (checks 11 and 12).

M4b (migration 0034): a production snapshot (from_video_snapshots) never changes: every UPDATE and every DELETE of it is
refused by the database (checks 1 and 2).

A locked library version, and the angle pictures of a locked version, are refused by the DATABASE on UPDATE and DELETE, so
no route, job or raw SQL can change them by mistake. Locking a draft (its one UPDATE from 'draft' to 'locked') is allowed,
and a draft and its angles can still be edited and deleted. PostgreSQL (production) and SQLite (tests, development) both
get the triggers: the app's tables are made by `Base.metadata.create_all` in tests and by migration 0030 in production; both
use the SQL below (migration 0030 keeps its own copy of the same text, so the migration never changes with the code).

Limit: a database administrator can still drop or disable a trigger. This protects against mistakes, not against someone
with full access to the database.
"""
from __future__ import annotations

from sqlalchemy import DDL, event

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


def attach(versions_table, angles_table) -> None:
    """Create the triggers when create_all makes the tables (tests, development). The trigger on a table is attached to that
    table's own creation; the angle triggers look up library_versions only when they fire, so the creation order is free."""
    for table, idx in ((versions_table, (0, 1)), (angles_table, (2, 3))):
        for i in idx:
            event.listen(table, "after_create", DDL(SQLITE[i]).execute_if(dialect="sqlite"))
    for table, idx in ((versions_table, (0, 1)), (angles_table, (2, 3))):
        for i in idx:
            event.listen(table, "after_create", DDL(POSTGRES[i]).execute_if(dialect="postgresql"))


SNAPSHOT = "A production snapshot never changes."

SNAPSHOT_SQLITE = [
    f"""CREATE TRIGGER from_video_snapshots_no_update BEFORE UPDATE ON from_video_snapshots
        BEGIN SELECT RAISE(ABORT, '{SNAPSHOT}'); END""",
    f"""CREATE TRIGGER from_video_snapshots_no_delete BEFORE DELETE ON from_video_snapshots
        BEGIN SELECT RAISE(ABORT, '{SNAPSHOT}'); END""",
]

SNAPSHOT_POSTGRES = [
    f"""CREATE OR REPLACE FUNCTION from_video_snapshots_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION '{SNAPSHOT}' USING ERRCODE = 'restrict_violation';
        END $$""",
    """CREATE TRIGGER from_video_snapshots_guard BEFORE UPDATE OR DELETE ON from_video_snapshots
        FOR EACH ROW EXECUTE FUNCTION from_video_snapshots_guard()""",
]

SNAPSHOT_DROP_SQLITE = ["DROP TRIGGER IF EXISTS from_video_snapshots_no_delete", "DROP TRIGGER IF EXISTS from_video_snapshots_no_update"]
SNAPSHOT_DROP_POSTGRES = ["DROP TRIGGER IF EXISTS from_video_snapshots_guard ON from_video_snapshots",
                          "DROP FUNCTION IF EXISTS from_video_snapshots_guard()"]


def attach_snapshots(snapshots_table) -> None:
    """The snapshot triggers, made with the table by create_all (tests, development); migration 0034 in production."""
    for sql in SNAPSHOT_SQLITE:
        event.listen(snapshots_table, "after_create", DDL(sql).execute_if(dialect="sqlite"))
    for sql in SNAPSHOT_POSTGRES:
        event.listen(snapshots_table, "after_create", DDL(sql).execute_if(dialect="postgresql"))


LOCKED_FRAME = "An approved frame never changes. Pick another frame or make a new one."

FRAME_SQLITE = [
    f"""CREATE TRIGGER from_video_frames_no_update_locked BEFORE UPDATE ON from_video_frames
        WHEN OLD.status = 'locked' BEGIN SELECT RAISE(ABORT, '{LOCKED_FRAME}'); END""",
    f"""CREATE TRIGGER from_video_frames_no_delete_locked BEFORE DELETE ON from_video_frames
        WHEN OLD.status = 'locked' BEGIN SELECT RAISE(ABORT, '{LOCKED_FRAME}'); END""",
]

FRAME_POSTGRES = [
    f"""CREATE OR REPLACE FUNCTION from_video_frames_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF OLD.status = 'locked' THEN
            RAISE EXCEPTION '{LOCKED_FRAME}' USING ERRCODE = 'restrict_violation';
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END $$""",
    """CREATE TRIGGER from_video_frames_guard BEFORE UPDATE OR DELETE ON from_video_frames
        FOR EACH ROW EXECUTE FUNCTION from_video_frames_guard()""",
]

FRAME_DROP_SQLITE = ["DROP TRIGGER IF EXISTS from_video_frames_no_delete_locked", "DROP TRIGGER IF EXISTS from_video_frames_no_update_locked"]
FRAME_DROP_POSTGRES = ["DROP TRIGGER IF EXISTS from_video_frames_guard ON from_video_frames",
                       "DROP FUNCTION IF EXISTS from_video_frames_guard()"]


def attach_frames(frames_table) -> None:
    """The locked-frame triggers, made with the table by create_all (tests, development); migration 0036 in production."""
    for sql in FRAME_SQLITE:
        event.listen(frames_table, "after_create", DDL(sql).execute_if(dialect="sqlite"))
    for sql in FRAME_POSTGRES:
        event.listen(frames_table, "after_create", DDL(sql).execute_if(dialect="postgresql"))
