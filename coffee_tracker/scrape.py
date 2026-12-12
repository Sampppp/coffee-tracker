from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from coffee_tracker.config import Settings, settings
from coffee_tracker.models import ExcludedProduct, RawPage, Roaster, ScrapeRun
from coffee_tracker.normalize import canonicalize_url
from coffee_tracker.pipeline import CoffeeImporter
from scrapers.base import HttpShopClient, SkipProduct
from scrapers.registry import create_scraper, get_scraper_class


def scrape_roaster(
    session: Session,
    roaster: Roaster,
    *,
    limit: int | None = None,
    app_settings: Settings = settings,
) -> ScrapeRun:
    run = ScrapeRun(roaster_id=roaster.id, status="running")
    session.add(run)
    session.commit()
    importer = CoffeeImporter(session)
    scraper_class = get_scraper_class(roaster.slug)

    with HttpShopClient(
        delay_seconds=getattr(
            scraper_class, "request_delay_seconds", app_settings.request_delay_seconds
        ),
        timeout_seconds=app_settings.request_timeout_seconds,
    ) as client:
        try:
            scraper = create_scraper(roaster, client)
            run.scraper_version = scraper.version
            urls = list(dict.fromkeys(scraper.discover_product_urls()))
            if limit is not None:
                urls = urls[:limit]
            run.products_discovered = len(urls)
            session.commit()
        except Exception as error:
            run.status = "failed"
            run.error_summary = str(error)
            run.finished_at = datetime.now(UTC)
            session.commit()
            return run

        excluded_urls = set(
            session.scalars(
                select(ExcludedProduct.product_url).where(ExcludedProduct.roaster_id == roaster.id)
            )
        )
        for url in urls:
            raw_page: RawPage | None = None
            try:
                response = client.fetch(url)
                page = scraper.make_page(response)
                raw_page = _archive_page(session, run, page, app_settings.data_dir)
                products = scraper.parse_products(page)
                for raw in products:
                    if canonicalize_url(raw.product_url) in excluded_urls:
                        run.products_skipped += 1
                        continue
                    importer.import_product(raw, roaster, run, raw_page, scraper.version)
                    run.products_succeeded += 1
                session.commit()
            except SkipProduct as error:
                session.rollback()
                run.products_skipped += 1
                if raw_page is not None:
                    importer.record_failure(
                        session.get(RawPage, raw_page.id),
                        scraper.version,
                        {},
                        [{"type": "skipped", "message": str(error)}],
                        validation_status="skipped",
                    )
                session.commit()
            except ValidationError as error:
                session.rollback()
                run.products_failed += 1
                if raw_page is not None:
                    importer.record_failure(
                        session.get(RawPage, raw_page.id),
                        scraper.version,
                        {},
                        json.loads(error.json()),
                    )
                session.commit()
            except Exception as error:
                session.rollback()
                run.products_failed += 1
                if raw_page is not None:
                    importer.record_failure(
                        session.get(RawPage, raw_page.id),
                        scraper.version,
                        {},
                        [{"type": "scrape_error", "message": str(error)}],
                    )
                session.commit()

    run.finished_at = datetime.now(UTC)
    run.status = (
        "succeeded"
        if run.products_failed == 0
        else "partial"
        if run.products_succeeded
        else "failed"
    )
    session.commit()
    return run


def _archive_page(session: Session, run: ScrapeRun, page: Any, data_dir: Path) -> RawPage:
    digest = hashlib.sha256(page.html.encode()).hexdigest()
    relative_path = Path("raw_pages") / str(run.roaster_id) / str(run.id) / f"{digest}.html"
    absolute_path = data_dir / relative_path
    absolute_path.parent.mkdir(parents=True, exist_ok=True)
    absolute_path.write_text(page.html, encoding="utf-8")
    raw_page = RawPage(
        scrape_run_id=run.id,
        url=page.url,
        http_status=page.status_code,
        content_hash=digest,
        html_storage_path=str(relative_path),
        structured_data_json=page.structured_data,
        fetched_at=page.fetched_at,
    )
    session.add(raw_page)
    session.commit()
    return raw_page
