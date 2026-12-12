BASE_PROCESSES = [
    ("Washed", "washed", ["washed process", "fully washed"]),
    ("Natural", "natural", ["natural process", "dry process", "dry processed"]),
    ("Honey", "honey", ["honey process", "red honey", "yellow honey", "black honey"]),
    ("Pulped Natural", "pulped-natural", ["pulped natural"]),
    ("Wet-Hulled", "wet-hulled", ["wet hulled", "giling basah"]),
    ("Other", "other", []),
    ("Unknown", "unknown", []),
]

ADDITIONAL_PROCESSES = [
    ("Anaerobic", "anaerobic", ["anaerobic fermentation"]),
    ("Carbonic Maceration", "carbonic-maceration", ["carbonic maceration"]),
    ("Thermal Shock", "thermal-shock", ["thermal shock"]),
    ("Co-ferment", "co-ferment", ["co ferment", "co-fermented", "co fermented"]),
    ("Yeast Inoculated", "yeast-inoculated", ["yeast inoculated", "yeast fermentation"]),
    ("Lactic Fermentation", "lactic-fermentation", ["lactic fermentation"]),
    ("Extended Fermentation", "extended-fermentation", ["extended fermentation"]),
    ("Double Fermentation", "double-fermentation", ["double fermentation"]),
]

VARIETIES = [
    ("Gesha", ["geisha"]),
    ("Pink Bourbon", ["pink borbon"]),
    ("SL28", ["sl 28"]),
    ("SL34", ["sl 34"]),
    ("Heirloom", ["ethiopian heirloom", "arabica heirloom", "heirloom ethiopia"]),
    ("Bourbon", ["bourbom"]),
    ("Typica", []),
    ("Caturra", []),
    ("Catuai", ["catui"]),
    ("Catimor", ["cattimor"]),
    ("Tim Tim", ["timtim"]),
    ("74110", ["jarc 74110"]),
    ("74112", ["jarc 74112"]),
    ("Sidra", []),
    (
        "Ethiopian Landrace",
        ["landrace", "indigenous ethiopian landraces", "local landrace varietals"],
    ),
]


def seed_database(session) -> None:
    """Idempotently install controlled vocabularies and their aliases."""
    from sqlalchemy import select

    from coffee_tracker.models import Process, ProcessAlias, RoastLevel, Variety, VarietyAlias
    from coffee_tracker.normalize import slugify

    for name, slug, aliases in BASE_PROCESSES + ADDITIONAL_PROCESSES:
        category = "base" if (name, slug, aliases) in BASE_PROCESSES else "additional"
        process = session.scalar(select(Process).where(Process.slug == slug))
        if process is None:
            process = Process(canonical_name=name, slug=slug, category=category)
            session.add(process)
            session.flush()
        for alias in [name, *aliases]:
            if not session.scalar(select(ProcessAlias).where(ProcessAlias.alias == alias)):
                session.add(ProcessAlias(process_id=process.id, alias=alias))

    for name, aliases in VARIETIES:
        slug = slugify(name)
        variety = session.scalar(select(Variety).where(Variety.slug == slug))
        if variety is None:
            variety = Variety(canonical_name=name, slug=slug)
            session.add(variety)
            session.flush()
        for alias in [name, *aliases]:
            if not session.scalar(select(VarietyAlias).where(VarietyAlias.alias == alias)):
                session.add(VarietyAlias(variety_id=variety.id, alias=alias))

    for name in ROAST_LEVELS:
        slug = slugify(name)
        if not session.scalar(select(RoastLevel).where(RoastLevel.slug == slug)):
            session.add(RoastLevel(canonical_name=name, slug=slug))
    session.commit()


ROAST_LEVELS = [
    "Ultra-Light",
    "Light",
    "Light-Medium",
    "Medium",
    "Medium-Dark",
    "Dark",
]
