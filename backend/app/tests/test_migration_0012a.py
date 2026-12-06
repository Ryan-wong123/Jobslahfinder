"""Migration 0012a seeds the five guide topics as unpublished drafts (T053, FR-036). Needs PostgreSQL."""
import sqlalchemy as sa
from alembic import command

from app.tests.test_migration_0012 import _count, _upgrade, pg  # noqa: F401  (fixture reuse)

SLUGS = {"notice-periods", "cpf-basics", "work-passes", "salary-norms", "job-seeker-support"}
HEAD = "0012a_companion_guidance_seed"


def test_seeds_five_unpublished_topics_without_a_review_date(pg) -> None:
    conn, cfg = pg
    _upgrade(conn, cfg)
    assert _count(conn, "select count(*) from guidance_items") == 0
    command.upgrade(cfg, HEAD)
    conn.commit()
    rows = conn.execute(sa.text("select slug, published, last_reviewed_on, official_url, kind from guidance_items")).all()
    assert {r.slug for r in rows} == SLUGS
    assert all(r.published is False and r.last_reviewed_on is None and r.kind == "GUIDE" for r in rows)
    assert all(r.official_url.startswith("https://") for r in rows)


def test_seeded_urls_use_approved_hosts_only(pg) -> None:
    from urllib.parse import urlsplit

    from app.schemas.guidance import APPROVED_HOSTS

    conn, cfg = pg
    command.upgrade(cfg, HEAD)
    conn.commit()
    for (url,) in conn.execute(sa.text("select official_url from guidance_items")):
        assert urlsplit(url).hostname in APPROVED_HOSTS, url


def test_rerun_and_owner_edits_are_preserved(pg) -> None:
    conn, cfg = pg
    command.upgrade(cfg, HEAD)
    conn.commit()
    conn.execute(sa.text(
        "update guidance_items set title='Owner title', last_reviewed_on='2026-12-06', published=true where slug='cpf-basics'"
    ))
    conn.commit()
    command.downgrade(cfg, "0012_companion_additive")
    conn.commit()
    assert {r[0] for r in conn.execute(sa.text("select slug from guidance_items"))} == {"cpf-basics"}  # reviewed topic kept
    command.upgrade(cfg, HEAD)
    conn.commit()
    assert _count(conn, "select count(*) from guidance_items") == 5
    assert conn.execute(sa.text("select title from guidance_items where slug='cpf-basics'")).scalar() == "Owner title"


def test_summaries_are_within_limits(pg) -> None:
    conn, cfg = pg
    command.upgrade(cfg, HEAD)
    conn.commit()
    assert _count(conn, "select count(*) from guidance_items where length(summary) > 4000 or length(title) > 160") == 0
