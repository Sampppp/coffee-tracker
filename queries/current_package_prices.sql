-- Installed by the initial Alembic migration; provided here for easy inspection.
SELECT DISTINCT ON (po.id)
    po.id AS package_option_id,
    obs.id AS price_observation_id,
    po.currency,
    obs.price,
    obs.compare_at_price,
    obs.is_available,
    obs.observed_at,
    CASE WHEN po.mass_grams > 0
        THEN ROUND((obs.price / po.mass_grams) * 18, 2)
        ELSE NULL
    END AS price_per_18g,
    CASE WHEN po.mass_grams > 0
        THEN (obs.price / po.mass_grams) * 18
        ELSE NULL
    END AS price_per_18g_exact
FROM package_options po
JOIN price_observations obs ON obs.package_option_id = po.id
WHERE po.is_active
ORDER BY po.id, obs.observed_at DESC, obs.id DESC;
