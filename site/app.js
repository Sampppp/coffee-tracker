(() => {
  'use strict';

  const state = { releases: [], packages: [], roasters: [], history: [], filtered: [], visible: 12, flavorMode: 'single' };
  const filters = { search: '', roaster: '', origin: '', process: '', variety: '', flavor: '', available: false, sort: 'name' };
  const colors = ['#244d3b', '#d66a3d', '#9dae70', '#d3a556', '#758b86', '#b7a58d'];
  const $ = (selector) => document.querySelector(selector);
  const money = (value) => Number.isFinite(value) ? `$${value.toFixed(2)}` : '—';
  const escapeHtml = (value) => String(value ?? '').replace(/[&<>'"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[char]);
  const unique = (values) => [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b));
  const average = (values) => values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
  const median = (values) => {
    if (!values.length) return null;
    const sorted = [...values].sort((a, b) => a - b);
    const middle = Math.floor(sorted.length / 2);
    return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
  };

  function countBy(releases, field, nested = false) {
    const counts = new Map();
    releases.forEach((release) => {
      const values = nested ? release[field] : [release[field]];
      new Set(values.filter(Boolean)).forEach((value) => counts.set(value, (counts.get(value) || 0) + 1));
    });
    return [...counts.entries()].map(([label, count]) => ({ label, count })).sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
  }

  function safeUrl(value) {
    try {
      const url = new URL(value);
      return ['http:', 'https:'].includes(url.protocol) ? escapeHtml(url.href) : '#';
    } catch { return '#'; }
  }

  function populateSelect(selector, values) {
    const select = $(selector);
    const current = select.value;
    select.innerHTML = select.options[0].outerHTML + values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join('');
    select.value = current;
  }

  function renderSummary() {
    $('#stat-coffees').textContent = state.releases.length;
    $('#stat-roasters').textContent = new Set(state.releases.map((item) => item.roaster)).size;
    $('#stat-origins').textContent = unique(state.releases.map((item) => item.origin_country)).length;
    $('#stat-price').textContent = money(median(state.releases.map((item) => item.price_per_250g).filter(Number.isFinite)));
  }

  function barChart(items, target, filter) {
    const visible = items.slice(0, 8);
    const max = Math.max(...visible.map((item) => item.count), 1);
    $(target).innerHTML = visible.length ? visible.map((item) => `
      <div class="bar-row" role="listitem">
        <span class="bar-label" title="${escapeHtml(item.label)}">${escapeHtml(item.label)}</span>
        <div class="bar-track">${filter ? `<button class="bar-button" style="width:${Math.max(3, item.count / max * 100)}%" data-filter="${filter}" data-value="${escapeHtml(item.label)}" aria-label="Explore ${item.count} coffees with ${escapeHtml(item.label)}"></button>` : `<span class="bar-button" style="width:${Math.max(3, item.count / max * 100)}%"></span>`}</div>
        <span class="bar-count">${item.count}</span>
      </div>`).join('') : '<p class="panel-note">No data in this snapshot.</p>';
  }

  function flavorPairs() {
    const counts = new Map();
    state.releases.forEach((release) => {
      const flavors = unique(release.flavors);
      for (let first = 0; first < flavors.length; first += 1) {
        for (let second = first + 1; second < flavors.length; second += 1) {
          const label = `${flavors[first]} + ${flavors[second]}`;
          counts.set(label, (counts.get(label) || 0) + 1);
        }
      }
    });
    return [...counts.entries()].map(([label, count]) => ({ label, count })).sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
  }

  function renderFlavors() {
    const single = state.flavorMode === 'single';
    $('#flavor-singles').classList.toggle('active', single);
    $('#flavor-pairs').classList.toggle('active', !single);
    $('#flavor-singles').setAttribute('aria-pressed', String(single));
    $('#flavor-pairs').setAttribute('aria-pressed', String(!single));
    $('#flavor-chart').setAttribute('aria-label', single ? 'Most common individual tasting notes' : 'Most common paired tasting notes');
    barChart(single ? countBy(state.releases, 'flavors', true) : flavorPairs(), '#flavor-chart', single ? 'flavor' : null);
  }

  function renderOrigins() {
    const items = countBy(state.releases, 'origin_country');
    const top = items.slice(0, 5);
    if (items.length > 5) top.push({ label: 'Other', count: items.slice(5).reduce((sum, item) => sum + item.count, 0) });
    const total = items.reduce((sum, item) => sum + item.count, 0);
    let angle = 0;
    const segments = top.map((item, index) => {
      const start = angle;
      angle += item.count / total * 360;
      return `${colors[index]} ${start}deg ${angle}deg`;
    });
    $('#origin-chart').innerHTML = items.length ? `
      <div class="donut" style="background:conic-gradient(${segments.join(',')})"><div class="donut-center"><strong>${total}</strong><span>coffees</span></div></div>
      <div class="legend">${top.map((item, index) => `<button ${item.label === 'Other' ? 'disabled' : `data-filter="origin" data-value="${escapeHtml(item.label)}"`}><i style="background:${colors[index]}"></i><span>${escapeHtml(item.label)}</span><strong>${item.count}</strong></button>`).join('')}</div>` : '<p class="panel-note">No origin data in this snapshot.</p>';
  }

  function renderPrices() {
    const dimension = $('#price-dimension').value || 'origin_country';
    const nested = ['varieties', 'additional_processes', 'roast_levels'].includes(dimension);
    const titles = { origin_country: 'origin', varieties: 'varietal', base_process: 'process', additional_processes: 'secondary process', roast_levels: 'roast level', roaster: 'roaster' };
    $('#price-title').textContent = `Cost by ${titles[dimension]}`;
    const groups = new Map();
    state.releases.forEach((release) => {
      if (!Number.isFinite(release.price_per_250g)) return;
      const values = unique(nested ? release[dimension] : [release[dimension]]);
      values.forEach((label) => {
        if (!groups.has(label)) groups.set(label, []);
        groups.get(label).push(release.price_per_250g);
      });
    });
    const items = [...groups.entries()].map(([label, prices]) => ({ label, price: median(prices) })).sort((a, b) => b.price - a.price).slice(0, 6);
    const max = Math.max(...items.map((item) => item.price), 1);
    $('#price-chart').innerHTML = items.length ? items.map((item) => `<div class="price-row"><span title="${escapeHtml(item.label)}">${escapeHtml(item.label)}</span><div class="price-track"><span style="width:${item.price / max * 100}%"></span></div><strong>${money(item.price)}</strong></div>`).join('') : '<p class="panel-note">No normalized prices in this snapshot.</p>';
  }

  function renderProcesses() {
    const items = countBy(state.releases, 'base_process').slice(0, 6);
    $('#process-chart').innerHTML = items.length ? items.map((item) => `<button class="process-item" data-filter="process" data-value="${escapeHtml(item.label)}"><strong>${item.count}</strong><span>${escapeHtml(item.label)} process →</span></button>`).join('') : '<p class="panel-note">No process data in this snapshot.</p>';
  }

  function renderElevation() {
    const groups = new Map();
    state.releases.forEach((release) => {
      if (!Number.isFinite(release.altitude_midpoint_masl)) return;
      release.varieties.forEach((variety) => {
        if (!groups.has(variety)) groups.set(variety, []);
        groups.get(variety).push(release.altitude_midpoint_masl);
      });
    });
    const items = [...groups.entries()].map(([label, elevations]) => ({ label, elevation: median(elevations), count: elevations.length })).sort((a, b) => b.count - a.count || b.elevation - a.elevation).slice(0, 8);
    const max = Math.max(...items.map((item) => item.elevation), 1);
    $('#elevation-chart').innerHTML = items.length ? items.map((item) => `<div class="price-row"><span title="${escapeHtml(item.label)}">${escapeHtml(item.label)}</span><div class="price-track elevation-track"><button data-filter="variety" data-value="${escapeHtml(item.label)}" style="width:${Math.max(3, item.elevation / max * 100)}%" aria-label="Explore ${item.count} ${escapeHtml(item.label)} coffees, median elevation ${Math.round(item.elevation)} meters"></button></div><strong>${Math.round(item.elevation).toLocaleString()} m</strong></div>`).join('') : '<p class="panel-note">No variety-specific elevation data in this snapshot.</p>';
  }

  function renderCharts() {
    renderFlavors();
    renderOrigins();
    renderPrices();
    renderProcesses();
    renderElevation();
  }

  function syncFilters() {
    Object.entries(filters).forEach(([key, value]) => {
      const control = $(`#${key === 'search' ? 'search' : key === 'sort' ? 'sort' : `${key}-filter`}`);
      if (!control) return;
      if (control.type === 'checkbox') control.checked = value;
      else control.value = value;
    });
  }

  function applyFilters(resetVisible = true) {
    const needle = filters.search.trim().toLocaleLowerCase();
    state.filtered = state.releases.filter((release) => {
      const searchable = [release.coffee, release.roaster, release.origin_country, release.region, release.producer, release.general_notes, ...release.flavors, ...release.varieties].filter(Boolean).join(' ').toLocaleLowerCase();
      return (!needle || searchable.includes(needle)) &&
        (!filters.roaster || release.roaster === filters.roaster) &&
        (!filters.origin || release.origin_country === filters.origin) &&
        (!filters.process || release.base_process === filters.process) &&
        (!filters.variety || release.varieties.includes(filters.variety)) &&
        (!filters.flavor || release.flavors.includes(filters.flavor)) &&
        (!filters.available || release.available);
    });
    state.filtered.sort((a, b) => {
      if (filters.sort === 'price-asc') return (a.price_per_250g ?? Infinity) - (b.price_per_250g ?? Infinity) || a.coffee.localeCompare(b.coffee);
      if (filters.sort === 'price-desc') return (b.price_per_250g ?? -Infinity) - (a.price_per_250g ?? -Infinity) || a.coffee.localeCompare(b.coffee);
      if (filters.sort === 'roaster') return a.roaster.localeCompare(b.roaster) || a.coffee.localeCompare(b.coffee);
      return a.coffee.localeCompare(b.coffee);
    });
    if (resetVisible) state.visible = 12;
    renderCoffees();
    renderActiveFilters();
  }

  function coffeeCard(release) {
    const details = [release.base_process, release.varieties.join(' · ')].filter(Boolean).join(' · ');
    return `<article class="coffee-card">
      <div class="card-top"><span class="card-roaster">${escapeHtml(release.roaster)}</span><span class="stock ${release.available ? '' : 'sold-out'}">${release.available ? 'In stock' : 'Sold out'}</span></div>
      <p class="card-origin">${escapeHtml(release.origin_country || 'Origin not stated')}${release.region ? ` · ${escapeHtml(release.region)}` : ''}</p>
      <h3>${escapeHtml(release.coffee)}</h3>
      <p class="card-meta">${escapeHtml(details || 'Coffee details not stated')}</p>
      <div class="tag-list">${release.flavors.slice(0, 4).map((flavor) => `<span class="tag">${escapeHtml(flavor)}</span>`).join('') || '<span class="tag">Notes not stated</span>'}</div>
      <div class="card-bottom"><div class="card-price"><strong>${money(release.price_per_250g)}</strong><span>per 250 g</span></div><button class="card-link" data-coffee="${release.release_id}" aria-label="View details for ${escapeHtml(release.coffee)}">View coffee ↗</button></div>
    </article>`;
  }

  function renderCoffees() {
    $('#result-count').textContent = `${state.filtered.length} ${state.filtered.length === 1 ? 'coffee' : 'coffees'}${state.filtered.length !== state.releases.length ? ` of ${state.releases.length}` : ''}`;
    $('#coffee-grid').innerHTML = state.filtered.slice(0, state.visible).map(coffeeCard).join('');
    $('#empty-state').hidden = state.filtered.length > 0;
    $('#show-more').hidden = state.visible >= state.filtered.length;
    $('#show-more').textContent = `Show ${Math.min(12, state.filtered.length - state.visible)} more coffees`;
  }

  function renderActiveFilters() {
    const labels = { roaster: 'Roaster', origin: 'Origin', process: 'Process', variety: 'Variety', flavor: 'Note' };
    const chips = Object.entries(labels).filter(([key]) => filters[key]).map(([key, label]) => `<button class="filter-chip" data-clear="${key}" aria-label="Remove ${label} filter">${label}: ${escapeHtml(filters[key])} ×</button>`);
    if (filters.available) chips.push('<button class="filter-chip" data-clear="available">In stock ×</button>');
    $('#active-filters').innerHTML = chips.join('');
    const count = Object.keys(labels).filter((key) => filters[key]).length + Number(filters.available);
    $('#filter-count').hidden = !count;
    $('#filter-count').textContent = count;
  }

  function clearFilters() {
    Object.assign(filters, { search: '', roaster: '', origin: '', process: '', variety: '', flavor: '', available: false, sort: 'name' });
    syncFilters();
    applyFilters();
  }

  function setFilter(key, value) {
    if (!(key in filters)) return;
    clearFilters();
    filters[key] = value;
    syncFilters();
    applyFilters();
    $('#coffees').scrollIntoView({ behavior: 'smooth' });
  }

  function renderRoasters() {
    const names = unique(state.releases.map((release) => release.roaster));
    $('#roaster-grid').innerHTML = names.map((name, index) => {
      const releases = state.releases.filter((release) => release.roaster === name);
      const metadata = state.roasters.find((roaster) => roaster.name === name) || {};
      const origins = countBy(releases, 'origin_country');
      const processes = countBy(releases, 'base_process');
      return `<article class="roaster-card"><span class="roaster-index">${String(index + 1).padStart(2, '0')}</span><h3>${escapeHtml(name)}</h3><p class="roaster-location">${escapeHtml(metadata.location || 'Independent coffee roaster')}</p>
        <div class="roaster-stats"><div><strong>${releases.length}</strong><span>Coffees</span></div><div><strong>${origins.length}</strong><span>Origins</span></div><div><strong>${money(median(releases.map((item) => item.price_per_250g).filter(Number.isFinite)))}</strong><span>Median / 250g</span></div></div>
        <p class="roaster-specialty">${origins[0] ? `Mostly ${escapeHtml(origins[0].label)}` : 'Origins vary'}${processes[0] ? ` · ${escapeHtml(processes[0].label)} process` : ''}</p>
        <button data-filter="roaster" data-value="${escapeHtml(name)}">Explore ${escapeHtml(name)} →</button>${metadata.website_url ? ` <a href="${safeUrl(metadata.website_url)}" target="_blank" rel="noopener" aria-label="Visit ${escapeHtml(name)} website" style="font-size:10px;margin-left:12px">Website ↗</a>` : ''}</article>`;
    }).join('');
  }

  function altitude(release) {
    if (!release.altitude_min_masl && !release.altitude_max_masl) return 'Not stated';
    return `${release.altitude_min_masl || release.altitude_max_masl}–${release.altitude_max_masl || release.altitude_min_masl} m`;
  }

  function priceHistory(releaseId) {
    const points = state.history.filter((item) => item.release_id === releaseId && Number.isFinite(item.price_per_250g));
    const dates = unique(points.map((item) => item.observed_at.slice(0, 10)));
    if (dates.length < 2) return '';
    const daily = dates.map((date) => ({ date, price: median(points.filter((point) => point.observed_at.startsWith(date)).map((point) => point.price_per_250g)) }));
    const prices = daily.map((point) => point.price);
    const min = Math.min(...prices), max = Math.max(...prices), spread = Math.max(max - min, 1);
    const coords = daily.map((point, index) => ({ ...point, x: 42 + index * (516 / Math.max(daily.length - 1, 1)), y: 105 - (point.price - min) / spread * 72 }));
    const path = coords.map((point, index) => `${index ? 'L' : 'M'}${point.x.toFixed(1)},${point.y.toFixed(1)}`).join(' ');
    return `<h3 class="detail-section-title">Price history</h3><svg class="history-chart" viewBox="0 0 600 150" role="img" aria-label="Median normalized price history from ${escapeHtml(daily[0].date)} to ${escapeHtml(daily[daily.length - 1].date)}"><path class="grid-line" d="M42 33H558M42 105H558"/><path class="price-line" d="${path}"/>${coords.map((point) => `<circle class="price-point" cx="${point.x}" cy="${point.y}" r="4"><title>${escapeHtml(point.date)}: ${money(point.price)} / 250g</title></circle>`).join('')}<text x="0" y="36">${money(max)}</text><text x="0" y="108">${money(min)}</text><text x="42" y="135">${escapeHtml(daily[0].date)}</text><text x="558" y="135" text-anchor="end">${escapeHtml(daily[daily.length - 1].date)}</text></svg>`;
  }

  function showCoffee(id, updateUrl = true) {
    const release = state.releases.find((item) => item.release_id === Number(id));
    if (!release) return;
    const packages = state.packages.filter((item) => item.release_id === release.release_id);
    const fields = [
      ['Origin', release.origin_country], ['Region', release.region], ['Producer', release.producer], ['Farm / station', release.farm_or_station],
      ['Variety', release.varieties.join(', ')], ['Process', [release.base_process, ...release.additional_processes].filter(Boolean).join(', ')],
      ['Elevation', altitude(release)], ['Roast', release.roast_levels.join(', ')], ['Original process text', release.raw_process_text]
    ];
    $('#coffee-detail').innerHTML = `<div class="detail-header"><span class="card-roaster">${escapeHtml(release.roaster)}</span><h2 id="detail-title">${escapeHtml(release.coffee)}</h2><p class="detail-origin">${escapeHtml(release.origin_country || 'Origin not stated')}${release.region ? ` · ${escapeHtml(release.region)}` : ''}</p><div class="tag-list">${release.flavors.map((flavor) => `<span class="tag">${escapeHtml(flavor)}</span>`).join('')}</div></div>
      <div class="detail-body"><p class="detail-description">${escapeHtml(release.general_notes || 'The roaster has not provided additional notes for this coffee.')}</p>
      <div class="detail-price-row"><div><strong>${money(release.price_per_250g)}</strong><span>Median available / 250 g</span></div><div><strong>${release.available ? 'In stock' : 'Sold out'}</strong><span>Snapshot availability</span></div></div>
      <div class="detail-grid">${fields.map(([label, value]) => `<div class="detail-field"><span>${label}</span><strong>${escapeHtml(value || 'Not stated')}</strong></div>`).join('')}</div>
      ${priceHistory(release.release_id)}
      <h3 class="detail-section-title">Current packages</h3>${packages.length ? `<div style="overflow-x:auto"><table class="package-table"><thead><tr><th>Package</th><th>Size</th><th>Price</th><th>Per 250 g</th><th>Status</th></tr></thead><tbody>${packages.map((item) => `<tr><td>${escapeHtml(item.package)}</td><td>${item.mass_grams ? `${item.mass_grams} g` : '—'}</td><td>${money(item.price)}</td><td>${money(item.price_per_250g)}</td><td>${item.available ? 'In stock' : 'Sold out'}</td></tr>`).join('')}</tbody></table></div>` : '<p class="panel-note">No current package prices are recorded.</p>'}
      <div class="detail-actions">${release.product_url ? `<a class="button button-primary" href="${safeUrl(release.product_url)}" target="_blank" rel="noopener">Visit roaster ↗</a>` : ''}<button class="text-button" id="share-coffee" type="button">Copy link to this coffee</button></div></div>`;
    if (!$('#coffee-dialog').open) $('#coffee-dialog').showModal();
    if (updateUrl) {
      const url = new URL(window.location.href);
      url.searchParams.set('coffee', release.release_id);
      history.replaceState(null, '', url);
    }
    $('#share-coffee').addEventListener('click', async (event) => {
      try { await navigator.clipboard.writeText(window.location.href); event.target.textContent = 'Link copied ✓'; }
      catch { event.target.textContent = 'Copy the URL from your address bar'; }
    });
  }

  function closeCoffee() {
    $('#coffee-dialog').close();
    const url = new URL(window.location.href);
    url.searchParams.delete('coffee');
    history.replaceState(null, '', url);
  }

  function bindEvents() {
    $('#flavor-singles').addEventListener('click', () => { state.flavorMode = 'single'; renderFlavors(); });
    $('#flavor-pairs').addEventListener('click', () => { state.flavorMode = 'pairs'; renderFlavors(); });
    $('#price-dimension').addEventListener('change', renderPrices);
    const bindings = { search: 'search', '#roaster-filter': 'roaster', '#origin-filter': 'origin', '#process-filter': 'process', '#variety-filter': 'variety', '#flavor-filter': 'flavor', '#available-filter': 'available', '#sort': 'sort' };
    Object.entries(bindings).forEach(([selector, key]) => {
      const element = selector === 'search' ? $('#search') : $(selector);
      element.addEventListener(element.type === 'search' ? 'input' : 'change', (event) => {
        filters[key] = element.type === 'checkbox' ? event.target.checked : event.target.value;
        applyFilters();
      });
    });
    $('#more-filters-button').addEventListener('click', () => {
      const expanded = $('#more-filters-button').getAttribute('aria-expanded') === 'true';
      $('#more-filters-button').setAttribute('aria-expanded', String(!expanded));
      $('#more-filters').hidden = expanded;
    });
    ['#clear-filters', '#empty-clear'].forEach((selector) => $(selector).addEventListener('click', clearFilters));
    $('#show-more').addEventListener('click', () => { state.visible += 12; renderCoffees(); });
    document.addEventListener('click', (event) => {
      const coffee = event.target.closest('[data-coffee]');
      const filter = event.target.closest('[data-filter]');
      const clear = event.target.closest('[data-clear]');
      if (coffee) showCoffee(coffee.dataset.coffee);
      if (filter && filter.dataset.value) setFilter(filter.dataset.filter, filter.dataset.value);
      if (clear) { filters[clear.dataset.clear] = clear.dataset.clear === 'available' ? false : ''; syncFilters(); applyFilters(); }
    });
    $('#close-dialog').addEventListener('click', closeCoffee);
    $('#coffee-dialog').addEventListener('click', (event) => { if (event.target === $('#coffee-dialog')) closeCoffee(); });
    $('#coffee-dialog').addEventListener('cancel', (event) => { event.preventDefault(); closeCoffee(); });
  }

  async function init() {
    try {
      const response = await fetch(new URL('./data/catalog.json', document.baseURI));
      if (!response.ok) throw new Error(`Catalog request failed (${response.status})`);
      const data = await response.json();
      if (data.schema_version !== 1 || !Array.isArray(data.releases)) throw new Error('Unsupported catalog format');
      state.releases = data.releases;
      state.packages = data.packages || [];
      state.roasters = data.roasters || [];
      state.history = data.price_history || [];
      populateSelect('#roaster-filter', unique(state.releases.map((item) => item.roaster)));
      populateSelect('#origin-filter', unique(state.releases.map((item) => item.origin_country)));
      populateSelect('#process-filter', unique(state.releases.map((item) => item.base_process)));
      populateSelect('#variety-filter', unique(state.releases.flatMap((item) => item.varieties)));
      populateSelect('#flavor-filter', unique(state.releases.flatMap((item) => item.flavors)));
      const date = new Date(data.generated_at);
      $('#catalog-date').innerHTML = `${data.is_demo ? '<span class="demo-badge">DEMO DATA</span><br>' : ''}Snapshot updated <time datetime="${escapeHtml(data.generated_at)}">${Number.isNaN(date.getTime()) ? 'recently' : date.toLocaleDateString(undefined, { month: 'long', day: 'numeric', year: 'numeric' })}</time><br>Prices and availability may change at the roaster.`;
      renderSummary();
      renderCharts();
      applyFilters();
      renderRoasters();
      bindEvents();
      const selected = new URL(window.location.href).searchParams.get('coffee');
      if (selected) showCoffee(selected, false);
    } catch (error) {
      console.error(error);
      $('#coffee-grid').innerHTML = `<div class="load-error"><h2>Catalog unavailable</h2><p>We couldn’t load this coffee snapshot. Please refresh the page or try again later.</p><a href="./data/catalog.json">Download the data directly</a></div>`;
    }
  }

  init();
})();
