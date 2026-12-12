from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from coffee_tracker.models import Base, RawPage, Roaster, ScrapeRun
from coffee_tracker.seeds import seed_database


@pytest.fixture
def session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as database_session:
        seed_database(database_session)
        yield database_session
    engine.dispose()


@pytest.fixture
def roaster(session: Session) -> Roaster:
    item = Roaster(name="Test Roaster", slug="test-roaster", website_url="https://test.example")
    session.add(item)
    session.commit()
    return item


@pytest.fixture
def scrape_context(session: Session, roaster: Roaster) -> tuple[ScrapeRun, RawPage]:
    run = ScrapeRun(roaster_id=roaster.id, scraper_version="test-1")
    session.add(run)
    session.flush()
    page = RawPage(scrape_run_id=run.id, url="https://test.example/products/gesha")
    session.add(page)
    session.commit()
    return run, page
