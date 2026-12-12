SELECT
    r.name AS roaster,
    cr.name AS coffee,
    p.product_url,
    po.mass_grams,
    cp.currency,
    cp.price,
    cp.price_per_18g
FROM current_package_prices cp
JOIN package_options po ON po.id = cp.package_option_id
JOIN product_listings p ON p.id = po.product_listing_id
JOIN coffee_releases cr ON cr.id = p.coffee_release_id
JOIN roasters r ON r.id = cr.roaster_id
JOIN processes bp ON bp.id = cr.base_process_id
WHERE cp.is_available
  AND bp.slug = :base_process
  AND EXISTS (
      SELECT 1
      FROM coffee_release_varieties crv
      JOIN varieties v ON v.id = crv.variety_id
      WHERE crv.coffee_release_id = cr.id
        AND v.slug = :variety
  )
  AND (CAST(:additional_process AS TEXT) IS NULL OR EXISTS (
      SELECT 1
      FROM coffee_release_additional_processes crap
      JOIN processes ap ON ap.id = crap.process_id
      WHERE crap.coffee_release_id = cr.id
        AND ap.slug = :additional_process
  ))
ORDER BY cp.price_per_18g ASC, cp.price ASC
LIMIT :limit;
