WITH roaster_totals AS (
    SELECT roaster_id, COUNT(*) AS total_releases
    FROM coffee_releases
    GROUP BY roaster_id
)
SELECT
    r.name AS roaster,
    v.canonical_name AS variety,
    COUNT(DISTINCT cr.id) AS release_count,
    ROUND(
        100.0 * COUNT(DISTINCT cr.id) / rt.total_releases,
        1
    ) AS percent_of_roaster_catalog
FROM roasters r
JOIN coffee_releases cr ON cr.roaster_id = r.id
JOIN roaster_totals rt ON rt.roaster_id = r.id
JOIN coffee_release_varieties crv ON crv.coffee_release_id = cr.id
JOIN varieties v ON v.id = crv.variety_id
GROUP BY r.name, v.canonical_name, rt.total_releases
ORDER BY r.name, release_count DESC, v.canonical_name;
