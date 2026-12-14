from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from itertools import combinations
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from coffee_tracker.analytics import RELEASE_COVERAGE_FIELDS, catalog_datasets
from coffee_tracker.db import SessionLocal

BASE_PROCESS_DEFINITIONS = {
    "Washed": (
        "The cherry is removed before drying. Fermentation and washing remove remaining "
        "mucilage, often producing a clean, origin-forward cup."
    ),
    "Natural": (
        "Coffee dries inside the whole cherry before the fruit is removed. This often "
        "emphasizes fruit sweetness and a heavier body."
    ),
    "Honey": (
        "The skin is removed but some mucilage remains on the parchment during drying. Red, "
        "yellow, and black honey labels often describe different amounts or drying conditions."
    ),
    "Pulped Natural": (
        "The pulp is removed while mucilage is retained during drying. The term overlaps "
        "with honey processing and usage varies by origin."
    ),
    "Wet-Hulled": (
        "Parchment is removed while the beans still have relatively high moisture, followed "
        "by final drying. It is common in Indonesia and often associated with earthy, "
        "full-bodied cups."
    ),
}
SECONDARY_PROCESS_DEFINITIONS = {
    "Anaerobic": (
        "Coffee ferments in a sealed or oxygen-limited environment, changing fermentation "
        "activity and flavor development."
    ),
    "Carbonic Maceration": (
        "Whole cherries ferment in a carbon-dioxide-rich environment, adapted from "
        "winemaking and typically used to create distinctive fruit notes."
    ),
    "Thermal Shock": (
        "Coffee is exposed to controlled hot and/or cold temperature changes during "
        "processing to influence fermentation and flavor."
    ),
    "Co-ferment": (
        "Coffee ferments together with additional ingredients, such as fruit or botanicals, "
        "to influence its flavor profile."
    ),
    "Yeast Inoculated": (
        "Selected yeast cultures are added to guide fermentation rather than relying only "
        "on naturally present microbes."
    ),
    "Lactic Fermentation": (
        "Fermentation conditions encourage lactic acid bacteria and lactic acid production, "
        "often used to shape acidity and texture."
    ),
    "Extended Fermentation": (
        "Fermentation is intentionally prolonged beyond the producer's conventional duration "
        "to alter flavor development."
    ),
    "Double Fermentation": (
        "Coffee undergoes two distinct fermentation stages, which may use different "
        "conditions or occur before and after washing."
    ),
}

COVERAGE_LABELS = {
    "has_origin": "Origin",
    "has_region": "Region",
    "has_producer": "Producer",
    "has_farm": "Farm / station",
    "has_variety": "Variety",
    "has_process": "Base process",
    "has_elevation": "Elevation",
    "has_roast": "Roast",
    "has_tasting_notes": "Tasting notes",
    "has_complete_package": "Mass + price",
}

st.set_page_config(page_title="Coffee Tracker", page_icon="☕", layout="wide")


@st.cache_data(ttl=300, show_spinner="Loading coffee catalog…")
def load_flavor_catalog() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    with SessionLocal() as session:
        return catalog_datasets(session)


def choices(frame: pd.DataFrame, column: str, nested: bool = False) -> list[str]:
    if nested:
        values = {value for items in frame[column] for value in items}
    else:
        values = set(frame[column].dropna())
    return sorted(values, key=str.casefold)


def count_values(
    frame: pd.DataFrame, column: str, *, nested: bool = False, include_unknown: bool = False
) -> pd.DataFrame:
    if nested:
        values = (
            frame[column]
            .apply(
                lambda items: (
                    list(items) if items else (["Unknown / not stated"] if include_unknown else [])
                )
            )
            .explode()
        )
    else:
        values = frame[column].copy()
        if include_unknown:
            values = values.fillna("Unknown / not stated")
    values = values.dropna()
    if values.empty:
        return pd.DataFrame(columns=[column, "Releases"])
    return (
        values.value_counts()
        .rename_axis(column)
        .reset_index(name="Releases")
        .sort_values("Releases", ascending=False)
    )


def bar_chart(counts: pd.DataFrame, label: str, title: str, limit: int = 15) -> None:
    visible = counts.head(limit).sort_values("Releases")
    if visible.empty:
        st.info(f"No {label.lower()} data matches the current filters.")
        return
    figure = px.bar(visible, x="Releases", y=label, orientation="h", title=title)
    figure.update_layout(height=max(320, len(visible) * 28 + 100), margin=dict(l=0, r=20))
    st.plotly_chart(figure, width="stretch")


def nested_filter(frame: pd.DataFrame, column: str, selected: list[str]) -> pd.DataFrame:
    if not selected:
        return frame
    return frame[frame[column].apply(lambda items: bool(set(items) & set(selected)))]


def flavor_filter(
    frame: pd.DataFrame, selected: list[str], *, require_all: bool = False
) -> pd.DataFrame:
    if not selected:
        return frame
    required = set(selected)
    if require_all:
        return frame[frame.flavors.apply(lambda items: required.issubset(set(items)))]
    return nested_filter(frame, "flavors", selected)


def flavor_pairs(frame: pd.DataFrame) -> pd.DataFrame:
    counts: Counter[tuple[str, str]] = Counter()
    for flavors in frame.flavors:
        counts.update(combinations(sorted(set(flavors)), 2))
    rows = [
        {"Flavor 1": first, "Flavor 2": second, "Releases": count}
        for (first, second), count in counts.items()
    ]
    if not rows:
        return pd.DataFrame(columns=["Flavor 1", "Flavor 2", "Releases"])
    return pd.DataFrame(rows).sort_values(
        ["Releases", "Flavor 1", "Flavor 2"], ascending=[False, True, True]
    )


def secondary_process_summary(frame: pd.DataFrame) -> pd.DataFrame:
    rows = frame.explode("additional_processes").dropna(subset=["additional_processes"])
    if rows.empty:
        return pd.DataFrame()
    return (
        rows.groupby("additional_processes")
        .agg(
            Releases=("release_id", "nunique"),
            Roasters=("roaster", "nunique"),
            Origins=("origin_country", "nunique"),
            **{
                "Base processes": (
                    "base_process",
                    lambda values: ", ".join(sorted(set(values.dropna()))),
                )
            },
        )
        .reset_index()
        .rename(columns={"additional_processes": "Secondary process"})
        .sort_values(["Releases", "Secondary process"], ascending=[False, True])
    )


def release_prices(packages: pd.DataFrame) -> pd.DataFrame:
    if packages.empty:
        return pd.DataFrame()
    rows = packages.dropna(subset=["price_per_250g"])
    if rows.empty:
        return pd.DataFrame()
    metadata = rows.groupby("release_id", as_index=False).agg(
        roaster=("roaster", "first"),
        coffee=("coffee", "first"),
        origin_country=("origin_country", "first"),
        varieties=("varieties", "first"),
        base_process=("base_process", "first"),
        additional_processes=("additional_processes", "first"),
        roast_level=("roast_level", "first"),
        price_per_250g=("price_per_250g", "median"),
        price_per_18g=("price_per_18g", "median"),
    )
    metadata["roast_levels"] = metadata.roast_level.apply(
        lambda value: [value] if pd.notna(value) else []
    )
    return metadata.drop(columns="roast_level")


def price_summary(prices: pd.DataFrame, column: str, *, nested: bool = False) -> pd.DataFrame:
    if prices.empty:
        return pd.DataFrame()
    rows = prices.explode(column) if nested else prices.copy()
    rows = rows.dropna(subset=[column])
    if rows.empty:
        return pd.DataFrame()
    return (
        rows.groupby(column)
        .agg(
            Releases=("release_id", "nunique"),
            Roasters=("roaster", "nunique"),
            **{
                "Median $/250g": ("price_per_250g", "median"),
                "Average $/250g": ("price_per_250g", "mean"),
                "Minimum $/250g": ("price_per_250g", "min"),
                "Maximum $/250g": ("price_per_250g", "max"),
            },
        )
        .reset_index()
        .sort_values(["Releases", "Median $/250g"], ascending=[False, True])
    )


def money_columns(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    for column in result.columns:
        if "$/" in column:
            result[column] = result[column].round(2)
    return result


def join_values(values: Iterable[str]) -> str:
    return ", ".join(values)


def process_label(row: Any) -> str | None:
    values = [row.base_process, *row.additional_processes]
    return ", ".join(value for value in values if isinstance(value, str) and value) or None


def altitude_label(row: Any) -> str | None:
    if pd.isna(row.altitude_midpoint_masl):
        return None
    minimum = "" if pd.isna(row.altitude_min_masl) else str(int(row.altitude_min_masl))
    maximum = "" if pd.isna(row.altitude_max_masl) else str(int(row.altitude_max_masl))
    return f"{minimum}–{maximum} m"


releases_data, packages_data = load_flavor_catalog()
all_releases = pd.DataFrame(releases_data)
all_packages = pd.DataFrame(packages_data)

st.title("☕ Coffee Tracker")
st.caption("Single-origin catalog analytics · Prices normalized across bag sizes")

with st.sidebar:
    st.header("Catalog filters")
    selected_roasters = st.multiselect("Roasters", choices(all_releases, "roaster"))
    available_only = st.toggle("Available coffees only", value=False)
    include_unknown = st.toggle("Show unknown values in popularity charts", value=False)
    if st.button("Refresh database", width="stretch"):
        load_flavor_catalog.clear()
        st.rerun()
    st.caption("Data is cached for five minutes. Refresh after a new scrape or review import.")

releases = all_releases.copy()
packages = all_packages.copy()
if selected_roasters:
    releases = releases[releases.roaster.isin(selected_roasters)]
    packages = packages[packages.roaster.isin(selected_roasters)]
if available_only:
    releases = releases[releases.available]
    packages = packages[packages.available]
release_ids = set(releases.release_id)
packages = packages[packages.release_id.isin(release_ids)]

if releases.empty:
    st.warning("No coffees match the selected filters.")
    st.stop()

overview_tab, flavors_tab, prices_tab, origins_tab, roasters_tab, browser_tab = st.tabs(
    [
        "Overview",
        "Flavor explorer",
        "Price explorer",
        "Origins & elevation",
        "Roaster comparison",
        "Coffee browser",
    ]
)

with overview_tab:
    metrics = st.columns(5)
    metrics[0].metric("Coffee releases", len(releases))
    metrics[1].metric("Available releases", int(releases.available.sum()))
    metrics[2].metric("Roasters", releases.roaster.nunique())
    metrics[3].metric("Origin countries", releases.origin_country.nunique())
    metrics[4].metric("Stated varieties", len(choices(releases, "varieties", nested=True)))
    st.caption("Popularity counts distinct releases, not listings, bags, or grind variants.")
    left, right = st.columns(2)
    with left:
        counts = count_values(releases, "base_process", include_unknown=include_unknown)
        bar_chart(counts, "base_process", "Most common base processes")
        counts = count_values(releases, "varieties", nested=True, include_unknown=include_unknown)
        bar_chart(counts, "varieties", "Most common varieties")
    with right:
        counts = count_values(releases, "additional_processes", nested=True)
        bar_chart(counts, "additional_processes", "Most common additional processes")
        counts = count_values(releases, "origin_country", include_unknown=include_unknown)
        bar_chart(counts, "origin_country", "Most common origins")
    st.subheader("Elevation by variety")
    elevation_varieties = releases.dropna(subset=["altitude_midpoint_masl"]).explode("varieties")
    elevation_varieties = elevation_varieties.dropna(subset=["varieties"])
    if elevation_varieties.empty:
        st.info("No variety-specific elevation data matches the current filters.")
    else:
        top_elevation_varieties = (
            elevation_varieties.varieties.value_counts().head(10).index.tolist()
        )
        elevation_varieties = elevation_varieties[
            elevation_varieties.varieties.isin(top_elevation_varieties)
        ]
        figure = px.box(
            elevation_varieties,
            x="varieties",
            y="altitude_midpoint_masl",
            points="all",
            hover_data=["coffee", "roaster", "origin_country"],
            labels={
                "varieties": "Variety",
                "altitude_midpoint_masl": "Elevation midpoint (MASL)",
            },
        )
        st.plotly_chart(figure, width="stretch")
        st.caption(
            "Shows the ten most common varieties with elevation data. Points represent stated "
            "range midpoints; single elevations remain single points."
        )
    with st.expander("Process glossary: base and secondary processes"):
        base_definitions, secondary_definitions = st.columns(2)
        with base_definitions:
            st.markdown("**Base processes**")
            for process, definition in BASE_PROCESS_DEFINITIONS.items():
                st.markdown(f"**{process}:** {definition}")
        with secondary_definitions:
            st.markdown("**Secondary processes**")
            for process, definition in SECONDARY_PROCESS_DEFINITIONS.items():
                st.markdown(f"**{process}:** {definition}")
    st.subheader("Secondary process details")
    secondary_summary = secondary_process_summary(releases)
    if secondary_summary.empty:
        st.info("No secondary processes are recorded for the current filters.")
    else:
        st.dataframe(secondary_summary, width="stretch", hide_index=True)
        selected_secondary = st.selectbox(
            "Inspect coffees by secondary process",
            secondary_summary["Secondary process"].tolist(),
        )
        secondary_coffees = nested_filter(
            releases, "additional_processes", [selected_secondary]
        ).copy()
        secondary_coffees["Secondary processes"] = secondary_coffees.additional_processes.apply(
            join_values
        )
        st.dataframe(
            secondary_coffees[
                [
                    "coffee",
                    "roaster",
                    "origin_country",
                    "base_process",
                    "Secondary processes",
                    "raw_process_text",
                    "product_url",
                ]
            ]
            .rename(
                columns={
                    "coffee": "Coffee",
                    "roaster": "Roaster",
                    "origin_country": "Origin",
                    "base_process": "Base process",
                    "raw_process_text": "Original process text",
                    "product_url": "Listing",
                }
            )
            .sort_values(["Roaster", "Coffee"]),
            width="stretch",
            hide_index=True,
            column_config={"Listing": st.column_config.LinkColumn(display_text="Open product")},
        )

with flavors_tab:
    st.subheader("Flavor profiles")
    st.caption(
        "Analysis uses explicit tasting-note tags. Counts are distinct releases; each tag or pair "
        "is counted at most once per coffee. Associations describe this catalog, not causation."
    )
    flavor_controls = st.columns([3, 1])
    with flavor_controls[0]:
        selected_flavors = st.multiselect(
            "Flavor tags", choices(releases, "flavors", nested=True), key="explorer_flavors"
        )
    with flavor_controls[1]:
        require_all_flavors = st.toggle("Require all selected", value=False)
    flavor_releases = flavor_filter(releases, selected_flavors, require_all=require_all_flavors)
    tagged = flavor_releases[flavor_releases.flavors.apply(bool)]
    flavor_metrics = st.columns(3)
    flavor_metrics[0].metric("Tagged releases", len(tagged))
    flavor_metrics[1].metric(
        "Unique tags", len({flavor for values in tagged.flavors for flavor in values})
    )
    flavor_metrics[2].metric(
        "Average tags per tagged coffee",
        f"{tagged.flavors.apply(len).mean():.1f}" if not tagged.empty else "0.0",
    )
    if tagged.empty:
        st.info("No tagged coffees match these flavor filters.")
    else:
        flavor_chart = st.radio(
            "Flavor visualization",
            ["Top single flavors", "Top paired flavors"],
            horizontal=True,
        )
        if flavor_chart == "Top single flavors":
            common_flavors = count_values(tagged, "flavors", nested=True)
            bar_chart(common_flavors, "flavors", "Most common flavor tags", limit=20)
        else:
            pairs = flavor_pairs(tagged).head(20)
            if pairs.empty:
                st.info("Select coffees with at least two tags to see flavor pairs.")
            else:
                pairs["Pair"] = pairs["Flavor 1"] + " + " + pairs["Flavor 2"]
                figure = px.bar(
                    pairs.sort_values("Releases"),
                    x="Releases",
                    y="Pair",
                    orientation="h",
                    title="Most common flavor pairs",
                )
                figure.update_layout(height=600, margin=dict(l=0, r=20))
                st.plotly_chart(figure, width="stretch")
        st.subheader("Flavor associations")
        all_flavor_counts = count_values(releases, "flavors", nested=True)
        association_controls = st.columns(2)
        with association_controls[0]:
            association_flavor = st.selectbox(
                "Flavor to compare", all_flavor_counts.flavors.tolist()
            )
        with association_controls[1]:
            association_dimension = st.selectbox(
                "Compare by",
                ["Origin", "Variety", "Base process", "Secondary process"],
            )
        dimension_settings = {
            "Origin": ("origin_country", False),
            "Variety": ("varieties", True),
            "Base process": ("base_process", False),
            "Secondary process": ("additional_processes", True),
        }
        dimension, nested = dimension_settings[association_dimension]
        associated = flavor_filter(releases, [association_flavor])
        association_counts = count_values(associated, dimension, nested=nested)
        bar_chart(
            association_counts,
            dimension,
            f"{association_flavor} releases by {association_dimension.lower()}",
            limit=20,
        )
        st.subheader("Matching coffees")
        flavor_table = flavor_releases.copy()
        flavor_table["Flavors"] = flavor_table.flavors.apply(join_values)
        flavor_table["Varieties"] = flavor_table.varieties.apply(join_values)
        flavor_table["Process"] = flavor_table.apply(process_label, axis=1)
        st.dataframe(
            flavor_table[
                [
                    "coffee",
                    "roaster",
                    "origin_country",
                    "Varieties",
                    "Process",
                    "Flavors",
                    "product_url",
                ]
            ]
            .rename(
                columns={
                    "coffee": "Coffee",
                    "roaster": "Roaster",
                    "origin_country": "Origin",
                    "product_url": "Listing",
                }
            )
            .sort_values(["Roaster", "Coffee"]),
            width="stretch",
            hide_index=True,
            column_config={"Listing": st.column_config.LinkColumn(display_text="Open product")},
        )

with prices_tab:
    st.subheader("Normalized retail prices")
    available_prices_only = st.toggle("Use available packages only", value=True, key="price_stock")
    price_packages = packages[packages.available] if available_prices_only else packages
    filter_columns = st.columns(4)
    with filter_columns[0]:
        price_origins = st.multiselect("Origins", choices(price_packages, "origin_country"))
    with filter_columns[1]:
        price_varieties = st.multiselect(
            "Varieties", choices(price_packages, "varieties", nested=True)
        )
    with filter_columns[2]:
        price_processes = st.multiselect("Base processes", choices(price_packages, "base_process"))
    with filter_columns[3]:
        price_secondary = st.multiselect(
            "Secondary processes",
            choices(price_packages, "additional_processes", nested=True),
        )
    if price_origins:
        price_packages = price_packages[price_packages.origin_country.isin(price_origins)]
    if price_varieties:
        price_packages = price_packages[
            price_packages.varieties.apply(lambda items: bool(set(items) & set(price_varieties)))
        ]
    if price_processes:
        price_packages = price_packages[price_packages.base_process.isin(price_processes)]
    price_packages = nested_filter(price_packages, "additional_processes", price_secondary)
    prices = release_prices(price_packages)
    if prices.empty:
        st.info("No packages with both mass and price match these filters.")
    else:
        st.caption(
            "Each coffee contributes its median package price per 250 g, preventing bag and grind "
            "variants from overweighting it. Averages and medians are then calculated per group."
        )
        price_group = st.selectbox(
            "Display cost by",
            ["Variety", "Origin", "Base process", "Secondary process", "Roast level", "Roaster"],
        )
        group_settings = {
            "Variety": ("varieties", True),
            "Origin": ("origin_country", False),
            "Base process": ("base_process", False),
            "Secondary process": ("additional_processes", True),
            "Roast level": ("roast_levels", True),
            "Roaster": ("roaster", False),
        }
        group_column, group_nested = group_settings[price_group]
        summary = price_summary(prices, group_column, nested=group_nested)
        minimum_releases = st.slider(f"Minimum releases per {price_group.lower()}", 1, 10, 1)
        visible_summary = summary[summary.Releases >= minimum_releases]
        st.dataframe(
            money_columns(visible_summary),
            width="stretch",
            hide_index=True,
            column_config={
                column: st.column_config.NumberColumn(format="$%.2f")
                for column in visible_summary
                if "$/" in column
            },
        )
        top_groups = visible_summary.head(12)[group_column].tolist()
        distribution = prices.explode(group_column) if group_nested else prices.copy()
        distribution = distribution[distribution[group_column].isin(top_groups)]
        if not distribution.empty:
            figure = px.box(
                distribution,
                x=group_column,
                y="price_per_250g",
                points="all",
                hover_data=["coffee", "roaster"],
                title=f"{price_group} price distribution",
                labels={group_column: price_group, "price_per_250g": "USD per 250 g"},
            )
            st.plotly_chart(figure, width="stretch")

with origins_tab:
    st.subheader("Where is the coffee coming from?")
    country_counts = (
        releases.groupby("origin_country")
        .agg(Releases=("release_id", "nunique"), Roasters=("roaster", "nunique"))
        .reset_index()
        .dropna()
    )
    figure = px.choropleth(
        country_counts,
        locations="origin_country",
        locationmode="country names",
        color="Releases",
        hover_data=["Roasters"],
        color_continuous_scale="YlOrBr",
    )
    figure.update_layout(height=480, margin=dict(l=0, r=0, t=20, b=0))
    st.plotly_chart(figure, width="stretch")
    selected_origin = st.selectbox("Origin detail", choices(releases, "origin_country"))
    origin_releases = releases[releases.origin_country == selected_origin]
    left, right = st.columns(2)
    with left:
        region_counts = count_values(origin_releases, "region", include_unknown=True)
        bar_chart(region_counts, "region", f"Regions in {selected_origin}", limit=20)
    with right:
        process_origin = releases.dropna(subset=["origin_country", "base_process"])
        heatmap = pd.crosstab(process_origin.origin_country, process_origin.base_process)
        figure = px.imshow(
            heatmap,
            aspect="auto",
            text_auto=True,
            color_continuous_scale="YlOrBr",
            title="Origin × base process releases",
            labels={"x": "Base process", "y": "Origin", "color": "Releases"},
        )
        st.plotly_chart(figure, width="stretch")
    st.subheader("Elevation")
    elevation = releases.dropna(subset=["altitude_midpoint_masl"]).copy()
    if elevation.empty:
        st.info("No elevation data matches the current filters.")
    else:
        st.caption(
            "Points show stated range midpoints; error bars preserve stated minimum "
            "and maximum elevations."
        )
        elevation["error_plus"] = (
            elevation.altitude_max_masl.fillna(elevation.altitude_min_masl)
            - elevation.altitude_midpoint_masl
        )
        elevation["error_minus"] = (
            elevation.altitude_midpoint_masl
            - elevation.altitude_min_masl.fillna(elevation.altitude_max_masl)
        )
        figure = px.scatter(
            elevation,
            x="altitude_midpoint_masl",
            y="price_per_250g",
            color="origin_country",
            symbol="base_process",
            error_x="error_plus",
            error_x_minus="error_minus",
            hover_data=["coffee", "roaster", "region", "altitude_min_masl", "altitude_max_masl"],
            labels={
                "altitude_midpoint_masl": "Elevation midpoint (MASL)",
                "price_per_250g": "Available median USD per 250 g",
                "origin_country": "Origin",
                "base_process": "Process",
            },
        )
        st.plotly_chart(figure, width="stretch")
        elevation_table = elevation.sort_values("altitude_midpoint_masl", ascending=False)[
            [
                "coffee",
                "roaster",
                "origin_country",
                "region",
                "altitude_min_masl",
                "altitude_max_masl",
            ]
        ]
        st.dataframe(elevation_table, width="stretch", hide_index=True)

with roasters_tab:
    st.subheader("Roaster specialization")
    specialization = []
    for roaster, group in releases.groupby("roaster"):
        origin_counts = count_values(group, "origin_country")
        process_counts = count_values(group, "base_process")
        secondary_counts = count_values(group, "additional_processes", nested=True)
        specialization.append(
            {
                "Roaster": roaster,
                "Releases": len(group),
                "Available": int(group.available.sum()),
                "Origins": group.origin_country.nunique(),
                "Varieties": len({item for values in group.varieties for item in values}),
                "Top origin": origin_counts.iloc[0].origin_country
                if not origin_counts.empty
                else None,
                "Top process": process_counts.iloc[0].base_process
                if not process_counts.empty
                else None,
                "Secondary processes": len(
                    {item for values in group.additional_processes for item in values}
                ),
                "Top secondary": secondary_counts.iloc[0].additional_processes
                if not secondary_counts.empty
                else None,
                "Median $/250g": group.price_per_250g.median(),
            }
        )
    specialization_frame = pd.DataFrame(specialization).sort_values("Releases", ascending=False)
    st.dataframe(
        money_columns(specialization_frame),
        width="stretch",
        hide_index=True,
        column_config={"Median $/250g": st.column_config.NumberColumn(format="$%.2f")},
    )
    st.subheader("Product-data completeness")
    coverage_rows = []
    for roaster, group in releases.groupby("roaster"):
        row: dict[str, Any] = {"Roaster": roaster, "Releases": len(group)}
        for field in RELEASE_COVERAGE_FIELDS:
            row[COVERAGE_LABELS[field]] = group[field].mean() * 100
        row["Overall"] = sum(row[label] for label in COVERAGE_LABELS.values()) / len(
            COVERAGE_LABELS
        )
        coverage_rows.append(row)
    coverage = pd.DataFrame(coverage_rows).sort_values("Overall", ascending=False)
    display_coverage = coverage.copy()
    for column in [*COVERAGE_LABELS.values(), "Overall"]:
        display_coverage[column] = display_coverage[column].round(1)
    st.dataframe(
        display_coverage,
        width="stretch",
        hide_index=True,
        column_config={
            column: st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%")
            for column in [*COVERAGE_LABELS.values(), "Overall"]
        },
    )
    heatmap = coverage.set_index("Roaster")[list(COVERAGE_LABELS.values())]
    figure = px.imshow(
        heatmap,
        aspect="auto",
        zmin=0,
        zmax=100,
        color_continuous_scale="YlGn",
        title="Percentage of each roaster's releases with metadata present",
        labels={"x": "Metadata field", "y": "Roaster", "color": "Coverage %"},
    )
    figure.update_layout(height=max(500, len(heatmap) * 25 + 150))
    st.plotly_chart(figure, width="stretch")

with browser_tab:
    st.subheader("Search the catalog")
    search = st.text_input("Search names, descriptions, producers, regions, and flavor text")
    browser_columns = st.columns(4)
    with browser_columns[0]:
        browser_origins = st.multiselect(
            "Origin", choices(releases, "origin_country"), key="browser_origin"
        )
    with browser_columns[1]:
        browser_varieties = st.multiselect(
            "Variety", choices(releases, "varieties", nested=True), key="browser_variety"
        )
    with browser_columns[2]:
        browser_processes = st.multiselect(
            "Base process", choices(releases, "base_process"), key="browser_process"
        )
    with browser_columns[3]:
        browser_secondary = st.multiselect(
            "Secondary process",
            choices(releases, "additional_processes", nested=True),
            key="browser_secondary",
        )
    browser_flavor_controls = st.columns([3, 1])
    with browser_flavor_controls[0]:
        browser_flavors = st.multiselect(
            "Flavor tags", choices(releases, "flavors", nested=True), key="browser_flavors"
        )
    with browser_flavor_controls[1]:
        browser_require_all_flavors = st.toggle(
            "Require all flavors", value=False, key="browser_all_flavors"
        )
    browser = releases.copy()
    if search:
        needle = search.casefold()
        browser["flavor_search"] = browser.flavors.apply(join_values)
        searchable = (
            browser[["coffee", "roaster", "region", "producer", "general_notes", "flavor_search"]]
            .fillna("")
            .agg(" ".join, axis=1)
        )
        browser = browser[searchable.str.casefold().str.contains(needle, regex=False)]
    if browser_origins:
        browser = browser[browser.origin_country.isin(browser_origins)]
    if browser_varieties:
        browser = browser[
            browser.varieties.apply(lambda items: bool(set(items) & set(browser_varieties)))
        ]
    if browser_processes:
        browser = browser[browser.base_process.isin(browser_processes)]
    browser = nested_filter(browser, "additional_processes", browser_secondary)
    browser = flavor_filter(browser, browser_flavors, require_all=browser_require_all_flavors)
    browser_table = browser.copy()
    browser_table["Varieties"] = browser_table.varieties.apply(join_values)
    browser_table["Process"] = browser_table.apply(process_label, axis=1)
    browser_table["Flavors"] = browser_table.flavors.apply(join_values)
    browser_table["Roast"] = browser_table.roast_levels.apply(join_values)
    browser_table["Altitude"] = browser_table.apply(altitude_label, axis=1)
    browser_table = browser_table.rename(
        columns={
            "coffee": "Coffee",
            "roaster": "Roaster",
            "origin_country": "Origin",
            "region": "Region",
            "available": "Available",
            "price_per_250g": "$/250g",
            "product_url": "Listing",
        }
    )
    st.dataframe(
        browser_table[
            [
                "Coffee",
                "Roaster",
                "Origin",
                "Region",
                "Varieties",
                "Process",
                "Flavors",
                "Roast",
                "Altitude",
                "Available",
                "$/250g",
                "Listing",
            ]
        ].sort_values(["Roaster", "Coffee"]),
        width="stretch",
        hide_index=True,
        column_config={
            "$/250g": st.column_config.NumberColumn(format="$%.2f"),
            "Listing": st.column_config.LinkColumn(display_text="Open product"),
        },
    )
    if not browser.empty:
        options = {f"{row.roaster} — {row.coffee}": row.release_id for row in browser.itertuples()}
        selected_label = st.selectbox("Coffee detail", list(options))
        selected_id = options[selected_label]
        detail = releases[releases.release_id == selected_id].iloc[0]
        notes = (
            detail.general_notes if pd.notna(detail.general_notes) else "No additional description."
        )
        st.markdown(f"**{detail.coffee}**  \n{notes}")
        detail_packages = packages[packages.release_id == selected_id].copy()
        if not detail_packages.empty:
            st.dataframe(
                detail_packages[
                    ["package", "mass_grams", "price", "price_per_250g", "available", "product_url"]
                ].rename(
                    columns={
                        "package": "Package",
                        "mass_grams": "Grams",
                        "price": "Price",
                        "price_per_250g": "$/250g",
                        "available": "Available",
                        "product_url": "Listing",
                    }
                ),
                width="stretch",
                hide_index=True,
                column_config={
                    "Price": st.column_config.NumberColumn(format="$%.2f"),
                    "$/250g": st.column_config.NumberColumn(format="$%.2f"),
                    "Listing": st.column_config.LinkColumn(display_text="Open product"),
                },
            )
