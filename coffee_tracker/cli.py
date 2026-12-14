from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import typer
from alembic.config import Config
from sqlalchemy import select

from alembic import command
from coffee_tracker.db import SessionLocal
from coffee_tracker.models import ExtractionRecord, Roaster
from coffee_tracker.normalize import slugify
from coffee_tracker.queries import cheapest_coffee, roaster_specialization
from coffee_tracker.review import (
    ReviewImportError,
    export_review_csv,
    import_review_csv,
    pending_review_records,
)
from coffee_tracker.schemas import RawCoffeeProduct
from coffee_tracker.scrape import scrape_roaster
from coffee_tracker.site_export import export_catalog
from scrapers.base import ProductPage
from scrapers.registry import create_scraper, registered_scrapers

app = typer.Typer(help="Collect and query single-origin coffee releases.", no_args_is_help=True)
query_app = typer.Typer(help="Run catalog analytics.", no_args_is_help=True)
review_app = typer.Typer(help="Review extraction records.", no_args_is_help=True)
app.add_typer(query_app, name="query")
app.add_typer(review_app, name="review")


def _print_json(value: object) -> None:
    typer.echo(json.dumps(value, indent=2, default=str))


def _project_path(relative: str) -> Path:
    return Path(__file__).parent.parent / relative


@app.command("db-upgrade")
def db_upgrade() -> None:
    """Apply database migrations."""
    config = Config(str(_project_path("alembic.ini")))
    config.set_main_option("script_location", str(_project_path("alembic")))
    command.upgrade(config, "head")
    typer.echo("Database is up to date.")


@app.command("add-roaster")
def add_roaster(
    name: str = typer.Option(..., help="Display name"),
    website: str = typer.Option(..., help="Online shop URL"),
    slug: str | None = typer.Option(None),
    location: str | None = typer.Option(None),
    not_local: bool = typer.Option(False, "--not-local"),
) -> None:
    """Register a roaster before creating its scraper adapter."""
    with SessionLocal() as session:
        slug = slug or slugify(name)
        if session.scalar(select(Roaster).where(Roaster.slug == slug)):
            raise typer.BadParameter(f"Roaster slug '{slug}' already exists")
        roaster = Roaster(
            name=name,
            slug=slug,
            website_url=website,
            location_text=location,
            is_local=not not_local,
        )
        session.add(roaster)
        session.commit()
        _print_json({"id": roaster.id, "name": name, "slug": slug, "website_url": website})


@app.command("dashboard")
def dashboard(
    host: str = typer.Option("127.0.0.1", help="Interface to bind"),
    port: int = typer.Option(8501, min=1, max=65535),
) -> None:
    """Launch the local Streamlit analytics dashboard."""
    app_path = _project_path("dashboard/app.py")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(app_path),
            "--server.address",
            host,
            "--server.port",
            str(port),
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ],
        check=False,
    )


@app.command("export-site")
def export_site(
    output: Path = typer.Option(
        Path("site/data/catalog.json"),
        "--output",
        "-o",
        help="Destination for the public JSON snapshot",
    ),
) -> None:
    """Export the current catalog and price history for the static field guide."""
    with SessionLocal() as session:
        snapshot = export_catalog(session, output)
    typer.echo(
        f"Exported {len(snapshot['releases'])} coffees, "
        f"{len(snapshot['packages'])} packages, and "
        f"{len(snapshot['price_history'])} price observations to {output}"
    )


@app.command("list-scrapers")
def list_scrapers() -> None:
    _print_json(sorted(registered_scrapers()))


@app.command("new-scraper")
def new_scraper(roaster: str = typer.Option(..., help="Existing roaster slug")) -> None:
    """Create a safe adapter stub and fixture directory; never overwrite an adapter."""
    with SessionLocal() as session:
        item = session.scalar(select(Roaster).where(Roaster.slug == roaster))
        if item is None:
            raise typer.BadParameter(f"Unknown roaster '{roaster}'")
    module_name = roaster.replace("-", "_")
    if not module_name.isidentifier():
        raise typer.BadParameter("Roaster slug must produce a valid Python module name")
    path = _project_path(f"scrapers/roasters/{module_name}.py")
    if path.exists():
        raise typer.BadParameter(f"Adapter already exists: {path}")
    class_name = "".join(part.capitalize() for part in roaster.split("-")) + "Scraper"
    path.write_text(
        f'''from coffee_tracker.schemas import RawCoffeeProduct
from scrapers.base import ProductPage, RoasterScraper
from scrapers.registry import register_scraper


@register_scraper("{roaster}")
class {class_name}(RoasterScraper):
    version = "1"

    def discover_product_urls(self) -> list[str]:
        # Use the shop sitemap, collection pages, or platform JSON here.
        raise NotImplementedError("Add product discovery for {item.name}")

    def parse_product(self, page: ProductPage) -> RawCoffeeProduct:
        # Parse only the supplied page. Shared code handles fetching and imports.
        raise NotImplementedError("Add product parsing for {item.name}")
''',
        encoding="utf-8",
    )
    fixtures = _project_path(f"tests/fixtures/{module_name}")
    fixtures.mkdir(parents=True, exist_ok=True)
    typer.echo(f"Created {path}\nAdd saved HTML files to {fixtures}")


@app.command("scrape")
def scrape(
    roaster: str | None = typer.Option(None, help="Roaster slug"),
    all_roasters: bool = typer.Option(
        False, "--all", help="Scrape every active configured adapter"
    ),
    limit: int | None = typer.Option(None, min=1, help="Limit products per roaster for testing"),
) -> None:
    """Run one or all registered scraper adapters."""
    if bool(roaster) == all_roasters:
        raise typer.BadParameter("Choose exactly one of --roaster or --all")
    with SessionLocal() as session:
        if roaster:
            roasters = session.scalars(select(Roaster).where(Roaster.slug == roaster)).all()
            if not roasters:
                raise typer.BadParameter(f"Unknown roaster '{roaster}'")
        else:
            adapters = registered_scrapers()
            roasters = session.scalars(
                select(Roaster).where(Roaster.is_active, Roaster.slug.in_(adapters))
            ).all()
        results = []
        for item in roasters:
            run = scrape_roaster(session, item, limit=limit)
            results.append(
                {
                    "roaster": item.slug,
                    "run_id": run.id,
                    "status": run.status,
                    "discovered": run.products_discovered,
                    "skipped": run.products_skipped,
                    "succeeded": run.products_succeeded,
                    "failed": run.products_failed,
                    "error": run.error_summary,
                }
            )
        _print_json(results)


@app.command("test-scraper")
def test_scraper(
    roaster: str = typer.Option(..., help="Roaster slug"),
    fixture_dir: Path = typer.Option(..., exists=True, file_okay=False),
) -> None:
    """Run a parser against saved *.html fixtures without network or database writes."""
    with SessionLocal() as session:
        item = session.scalar(select(Roaster).where(Roaster.slug == roaster))
        if item is None:
            raise typer.BadParameter(f"Unknown roaster '{roaster}'")

        class FixtureClient:
            def fetch(self, url: str):
                raise RuntimeError("Fixture tests cannot make network requests")

        scraper = create_scraper(item, FixtureClient())
        from scrapers.base import extract_json_ld

        results = []
        for path in sorted(fixture_dir.glob("*.html")):
            html = path.read_text(encoding="utf-8")
            page = ProductPage(
                url=f"fixture://{path.name}",
                html=html,
                structured_data=extract_json_ld(html),
                fetched_at=datetime.now(UTC),
            )
            try:
                raw: RawCoffeeProduct = scraper.parse_product(page)
                results.append(
                    {"fixture": path.name, "valid": True, "data": raw.model_dump(mode="json")}
                )
            except Exception as error:
                results.append({"fixture": path.name, "valid": False, "error": str(error)})
        _print_json(results)
        if not results or any(not result["valid"] for result in results):
            raise typer.Exit(1)


@query_app.command("cheapest")
def query_cheapest(
    variety: str = typer.Option("gesha"),
    base_process: str = typer.Option("natural"),
    additional_process: str | None = typer.Option("co-ferment"),
    any_additional_process: bool = typer.Option(
        False, "--any-additional-process", help="Do not filter by additional process"
    ),
    limit: int = typer.Option(20, min=1, max=100),
) -> None:
    """Find current available coffees, sorted by 18g dose cost."""
    with SessionLocal() as session:
        _print_json(
            cheapest_coffee(
                session,
                variety=variety,
                base_process=base_process,
                additional_process=None if any_additional_process else additional_process,
                limit=limit,
            )
        )


@query_app.command("specialization")
def query_specialization() -> None:
    with SessionLocal() as session:
        _print_json(roaster_specialization(session))


@review_app.command("list")
def review_list(limit: int = typer.Option(50, min=1, max=500)) -> None:
    """List only the latest flagged extraction for each current product listing."""
    with SessionLocal() as session:
        records = pending_review_records(session)[:limit]
        _print_json(
            [
                {
                    "id": record.id,
                    "roaster": record.product_listing.roaster.name,
                    "url": record.product_listing.product_url,
                    "coffee": record.product_listing.raw_title,
                    "validation_status": record.validation_status,
                    "issues": record.validation_errors,
                }
                for record in records
            ]
        )


@review_app.command("export")
def review_export(
    output: Path = typer.Option(Path("review-queue.csv"), "--output", "-o"),
) -> None:
    """Export one editable spreadsheet row per currently flagged coffee."""
    with SessionLocal() as session:
        count = export_review_csv(session, output)
    typer.echo(f"Exported {count} coffees to {output}")


@review_app.command("import")
def review_import(
    source: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
) -> None:
    """Apply approvals/removals atomically; blank rows stay pending."""
    with SessionLocal() as session:
        try:
            result = import_review_csv(session, source)
        except ReviewImportError as error:
            raise typer.BadParameter(str(error)) from error
    _print_json(result)


@review_app.command("approve")
def review_approve(extraction_id: int) -> None:
    with SessionLocal() as session:
        record = session.get(ExtractionRecord, extraction_id)
        if record is None:
            raise typer.BadParameter(f"Unknown extraction record {extraction_id}")
        if record.validation_status == "invalid":
            raise typer.BadParameter("Invalid extraction records cannot be approved")
        record.review_status = "approved"
        record.reviewed_at = datetime.now(UTC)
        session.commit()
        typer.echo(f"Approved extraction record {extraction_id}.")


if __name__ == "__main__":
    app()
