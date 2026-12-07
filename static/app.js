'use strict';

const main = document.querySelector('#main');
const dialog = document.querySelector('#dialog');
const toast = document.querySelector('#toast');
const filters = {};
const roleSections = {
  student: [['applications', 'Applications'], ['tenancies', 'Tenancies'], ['repairs', 'Repairs'], ['notifications', 'Notifications']],
  landlord: [['properties', 'Properties & listings'], ['verification', 'Verification'], ['applications', 'Applications'], ['tenancies', 'Tenancies'], ['repairs', 'Repairs'], ['notifications', 'Notifications']],
  office: [['dashboard', 'Overview'], ['verifications', 'Verifications'], ['moderation', 'Listing moderation'], ['repairs', 'Repairs'], ['landlords', 'Landlords'], ['notifications', 'Notifications']],
  admin: [['audit', 'Audit log'], ['repairs', 'Repairs'], ['notifications', 'Notifications']]
};
const roleTitle = {student: 'My housing', landlord: 'Landlord portal', office: 'Housing office', admin: 'Administration'};
const roomTypes = ['Single', 'Shared', 'Studio'];
let session = {user: null, demo: false};
let listings = [];
let mode = 'grid';
let renderVersion = 0;
let resultVersion = 0;
let toastTimer;

const encode = value => encodeURIComponent(String(value));
const escape = value => String(value ?? '').replace(/[&<>"']/g, character => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[character]));
const icon = name => `<svg aria-hidden="true"><use href="#icon-${name}"/></svg>`;
const titleCase = value => String(value ?? '').replaceAll('_', ' ').replace(/\b\w/g, letter => letter.toUpperCase());
const money = amount => `${new Intl.NumberFormat('en-JO', {maximumFractionDigits: 2}).format(Number(amount))} JOD`;
const dateOnly = value => value ? new Date(`${String(value).slice(0, 10)}T00:00:00`).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'}) : '—';
const timestamp = value => value ? new Date(value).toLocaleString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'}) : '—';
const today = () => new Date().toISOString().slice(0, 10);
const attrs = pairs => Object.entries(pairs).map(([key, value]) => `${key}="${escape(value)}"`).join(' ');
const field = (label, name, type = 'text', properties = {}) => `<label class="field">${label}<input ${attrs({name, type, ...properties})}></label>`;
const select = (label, name, options, selected = '', required = true) => `<label class="field">${label}<select name="${name}" ${required ? 'required' : ''}>${options.map(([value, text]) => `<option value="${escape(value)}" ${String(value) === String(selected) ? 'selected' : ''}>${escape(text)}</option>`).join('')}</select></label>`;
const textarea = (label, name, properties = {}) => `<label class="field full">${label}<textarea ${attrs({name, ...properties})}></textarea></label>`;
const formError = '<p class="form-error full" role="alert"></p>';
const submit = label => `<div class="form-actions full"><button class="button" type="submit">${label}</button></div>`;
const button = (label, action, id = '', classes = '') => `<button type="button" class="button ${classes}" data-action="${action}" data-id="${escape(id)}">${label}</button>`;
const noData = message => `<div class="empty"><p>${escape(message)}</p></div>`;
const badge = (state, label = titleCase(state)) => {
  const kind = ['escalated', 'rejected', 'suspended', 'urgent', 'declined'].includes(state) ? 'alert' : ['pending', 'reported', 'landlord_review', 'in_repair', 'submitted'].includes(state) ? 'warn' : '';
  return `<span class="pill ${kind}">${escape(label)}</span>`;
};
const details = pairs => `<dl class="meta-pairs">${pairs.map(([label, value]) => `<div><dt>${escape(label)}</dt><dd>${escape(value)}</dd></div>`).join('')}</dl>`;
const formValues = form => Object.fromEntries(new FormData(form).entries());
const optionsFor = values => values.map(value => [value, value]);

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  if (response.status === 204) return {};
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || `The server returned ${response.status}.`);
  return result;
}

function showToast(message, error = false) {
  clearTimeout(toastTimer);
  toast.textContent = message;
  toast.classList.toggle('error', error);
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 4500);
}

function showDialog(title, contents) {
  dialog.innerHTML = `<div class="dialog-box"><div class="dialog-head"><h2 id="dialog-title">${escape(title)}</h2><button type="button" class="icon-button" data-action="close-dialog" aria-label="Close dialog">${icon('close')}</button></div>${contents}</div>`;
  if (!dialog.open) dialog.showModal();
}

function imageSource(value) {
  const source = String(value || '');
  return /^\/(?!\/)[^\\]+$/.test(source) ? escape(source) : '';
}

function listingPhoto(listing) {
  return imageSource(listing.photo_url) || `/assets/room-${({shared: 'shared', studio: 'studio'})[String(listing.room_type).toLowerCase()] || 'single'}.webp`;
}

function mapLink(listing) {
  const lat = Number(listing.latitude);
  const lon = Number(listing.longitude);
  if (!validCoordinates(listing)) return '';
  return `<a class="button secondary" href="https://www.openstreetmap.org/?mlat=${lat}&amp;mlon=${lon}#map=17/${lat}/${lon}" target="_blank" rel="noopener noreferrer">Open in OpenStreetMap ${icon('diagonal')}</a>`;
}

function validCoordinates(listing) {
  return listing.latitude != null && listing.longitude != null && listing.latitude !== '' && listing.longitude !== '' && Math.abs(Number(listing.latitude)) <= 90 && Math.abs(Number(listing.longitude)) <= 180;
}

function currentRoute() {
  const [route = 'home', subsection] = window.location.hash.substring(1).split('/');
  return {page: ['home', 'listings', 'workspace'].includes(route) ? route : 'home', subsection};
}

function updateHeader(page) {
  const user = session.user;
  const nav = [['home', 'Home'], ['listings', 'Browse rooms']];
  if (user) nav.push(['workspace', roleTitle[user.role] || 'Workspace']);
  document.querySelector('#main-nav').innerHTML = nav.map(([route, label]) => `<a href="#${route}" ${page === route ? 'aria-current="page"' : ''}>${label}</a>`).join('');
  document.querySelector('#account').innerHTML = user
    ? `<span class="account-name">${escape(user.name)}</span>${button('Sign out', 'logout', '', 'secondary')}`
    : button('Sign in', 'signin');
}

function hero() {
  return `<section class="hero" aria-labelledby="hero-title"><div class="wrap hero-inner"><div class="hero-copy">
    <p class="eyebrow">${icon('location')} Student housing in Irbid</p>
    <h1 id="hero-title">Find a room.<br><em>Feel at home.</em></h1>
    <p class="hero-lead">Explore verified student rentals, apply for a room, and stay on top of repairs once you move in.</p>
    <a href="#listings" class="button large">Explore rooms ${icon('arrow')}</a>
  </div><figure class="hero-picture" role="img" aria-label="Illustrative view of a limestone apartment building in Irbid"><figcaption class="hero-note">${icon('shield')} Verified landlords</figcaption></figure></div></section>`;
}

function steps() {
  const items = [['shield', 'Verified landlords', 'The Housing Office reviews landlord documents before listings can go live.'], ['key', 'Apply online', 'Send an application and track the landlord’s decision in your account.'], ['tool', 'Report repairs', 'Send a request, see when a visit is scheduled, and confirm the fix.']];
  return `<section class="steps" aria-label="How RentEase works"><div class="wrap steps-grid">${items.map(([symbol, title, description]) => `<article class="step"><span class="step-icon">${icon(symbol)}</span><div><h3>${title}</h3><p>${description}</p></div></article>`).join('')}</div></section>`;
}

function filterBar() {
  const {area = '', max_rent = '', room_type = '', facility = '', available = ''} = filters;
  return `<form class="filter-bar" id="filter-form">
    ${field('Area', 'area', 'search', {placeholder: 'All areas', value: area, list: 'areas'})}
    <datalist id="areas">${['University Street', 'Al Husn', 'Al Hay Hay Al Sharqi'].map(value => `<option value="${value}"></option>`).join('')}</datalist>
    ${field('Max rent (JOD)', 'max_rent', 'number', {placeholder: 'Any price', min: 0, step: '0.01', value: max_rent})}
    ${select('Room type', 'room_type', [['', 'Any type'], ...optionsFor(roomTypes)], room_type, false)}
    ${field('Facilities', 'facility', 'search', {placeholder: 'e.g. Wi-Fi', value: facility})}
    ${field('Available by', 'available', 'date', {value: available})}
    <button class="button" type="submit">${icon('search')} Search</button>
  </form>`;
}

function browse(page) {
  const heading = page === 'home' ? 'h2' : 'h1';
  return `${page === 'home' ? hero() : ''}<section class="section wrap" aria-labelledby="browse-title">
    <div class="section-heading"><div><${heading} id="browse-title">Browse available rooms</${heading}><p>Find student rentals verified by the Housing Office.</p></div>
      <div class="view-toggle" aria-label="Listing view" role="group">
        <button type="button" data-action="grid" aria-pressed="${mode === 'grid'}">${icon('grid')} List</button>
        <button type="button" data-action="map" aria-pressed="${mode === 'map'}">${icon('map')} Map</button>
      </div>
    </div>${filterBar()}<div id="results">${noData('Loading rooms…')}</div>
  </section>${page === 'home' ? steps() : ''}`;
}

function listingCard(listing) {
  const capacity = Number(listing.capacity);
  return `<article class="listing-card"><div class="listing-photo"><img src="${listingPhoto(listing)}" alt="" loading="lazy">${listing.bills_included ? '<span class="pill">Bills included</span>' : ''}</div><div class="listing-body">
    <div class="listing-area">${icon('location')} ${escape(listing.area)}</div><h3>${escape(listing.title)}</h3>
    <div class="listing-meta"><span>${icon('bed')} ${escape(titleCase(listing.room_type))}</span><span>${icon('people')} ${capacity} ${capacity === 1 ? 'place' : 'places'}</span></div>
    <div class="card-bottom"><span><strong>${money(listing.rent)}</strong> <small>/ month</small></span><button type="button" class="card-link" data-action="listing" data-id="${escape(listing.id)}" aria-label="View room: ${escape(listing.title)}">View room ${icon('arrow')}</button></div>
  </div></article>`;
}

function mapView() {
  const locations = listings.filter(validCoordinates);
  const latitudes = locations.map(item => Number(item.latitude));
  const longitudes = locations.map(item => Number(item.longitude));
  const plot = (value, values) => {
    const lower = Math.min(...values);
    const span = Math.max(...values) - lower;
    return span === 0 ? 50 : 12 + 76 * (Number(value) - lower) / span;
  };
  const streetMap = locations.length ? `<div class="street-map-controls">
    ${select('Highlight a listing on the street map', 'map_listing', locations.map(item => [item.id, item.title]), locations[0].id, false)}
    ${button('Load street map', 'street-map', '', 'secondary')}
  </div><div id="street-map"></div>` : '';
  return `<div class="map-grid"><section class="map-pane" aria-label="Listing locations"><div class="map-plane" role="group" aria-label="Listing coordinate plot">${locations.map((item, index) => `<button class="map-marker" style="left:${plot(item.longitude, longitudes)}%;top:${100 - plot(item.latitude, latitudes)}%" data-action="listing" data-id="${escape(item.id)}" type="button" aria-label="View ${escape(item.title)}">${icon('location')} ${index + 1}</button>`).join('')}</div><p class="map-caption">Relative listing locations. Open a listing for its address and street map link.</p>${streetMap}</section>
    <div class="map-list">${listings.map(item => `<article class="panel map-row"><div><small>${locations.includes(item) ? `${locations.indexOf(item) + 1} · ` : ''}${escape(item.area)}</small><h3>${escape(item.title)}</h3><small>${money(item.rent)} / month</small></div>${button('View room', 'listing', item.id, 'secondary')}</article>`).join('')}</div></div>`;
}

function loadStreetMap() {
  const pane = document.querySelector('#street-map');
  const selector = document.querySelector('select[name="map_listing"]');
  const listing = listings.find(item => String(item.id) === selector?.value && validCoordinates(item));
  if (!pane || !listing) return;
  const latitude = Number(listing.latitude);
  const longitude = Number(listing.longitude);
  const query = new URLSearchParams({
    bbox: [Math.max(-180, longitude - .016), Math.max(-85, latitude - .011), Math.min(180, longitude + .016), Math.min(85, latitude + .011)].join(','),
    layer: 'mapnik',
    marker: `${latitude},${longitude}`
  });
  const iframe = document.createElement('iframe');
  iframe.title = `Street map for ${listing.title}`;
  iframe.referrerPolicy = 'no-referrer';
  iframe.src = `https://www.openstreetmap.org/export/embed.html?${query}`;
  pane.replaceChildren(iframe);
  const trigger = document.querySelector('[data-action="street-map"]');
  trigger.textContent = 'Update street map';
}

function renderResults() {
  const node = document.querySelector('#results');
  if (!node) return;
  document.querySelectorAll('.view-toggle button').forEach(element => element.setAttribute('aria-pressed', element.dataset.action === mode));
  const clear = Object.values(filters).some(Boolean) ? '<button type="button" class="text-button" data-action="reset">Clear filters</button>' : '';
  node.innerHTML = `<div class="results-line"><span role="status">${listings.length} ${listings.length === 1 ? 'room' : 'rooms'} found</span>${clear}</div>`
    + (listings.length ? (mode === 'map' ? mapView() : `<div class="listings-grid">${listings.map(listingCard).join('')}</div>`) : noData('No rooms match these filters. Try adjusting your search.'));
}

async function loadListings() {
  const version = ++resultVersion;
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  try {
    const result = await api(`/api/listings${query.size ? `?${query}` : ''}`);
    if (version !== resultVersion) return;
    listings = result.listings || [];
    renderResults();
  } catch (error) {
    const node = document.querySelector('#results');
    if (node && version === resultVersion) node.innerHTML = noData(error.message);
  }
}

function listingDialog(listing) {
  const facilities = Array.isArray(listing.facilities) ? listing.facilities.join(', ') : listing.facilities;
  const user = session.user;
  let application = user ? '' : button('Sign in to apply', 'signin');
  if (user?.role === 'student') application = button('Apply for this room', 'apply', listing.id);
  showDialog(listing.title, `<img class="dialog-image" src="${listingPhoto(listing)}" alt=""><p><strong>${money(listing.rent)}</strong> / month · ${escape(listing.address)}</p>
    ${details([['Area', listing.area], ['Room type', titleCase(listing.room_type)], ['Capacity', listing.capacity], ['Available from', dateOnly(listing.available_from)], ['Landlord', listing.landlord_name || 'Verified landlord'], ['Bills', listing.bills_included ? 'Included' : 'Paid separately'], ['Facilities', facilities || 'None listed']])}
    <div class="inline">${application}${mapLink(listing)}</div>`);
}

function authDialog(register = false) {
  const demoRoles = [['Student', 'student1'], ['Second student', 'student2'], ['Landlord', 'landlord'], ['Housing office', 'office'], ['Admin', 'admin']];
  const demo = session.demo && !register ? `<div class="sign-in-divider"><h3>Try a demo account</h3><div class="demo-options">${demoRoles.map(([label, role]) => role.startsWith('student') ? `<a class="button secondary" href="/oidc/start?account=${role}">${label}</a>` : button(label, 'demo', role, 'secondary')).join('')}</div></div>` : '';
  showDialog(register ? 'Register as a landlord' : 'Sign in to RentEase', `<form class="form-grid" data-submit="${register ? 'register' : 'login'}">
    ${register ? `<div class="full">${field('Full name', 'name', 'text', {required: '', autocomplete: 'name', minlength: 2, maxlength: 100})}</div>` : ''}
    <div class="full">${field('Email address', 'email', 'email', {required: '', autocomplete: 'email'})}</div>
    <div class="full">${field('Password', 'password', 'password', {required: '', autocomplete: register ? 'new-password' : 'current-password', ...(register ? {minlength: '12'} : {})})}</div>
    ${formError}${submit(register ? 'Create account' : 'Sign in')}
    </form><div class="sign-in-divider inline"><span>${register ? 'Already registered?' : 'Are you a landlord?'}</span><button type="button" class="text-button" data-action="${register ? 'signin' : 'register'}">${register ? 'Sign in' : 'Register an account'}</button></div>${demo}`);
}

function applicationDialog(listing) {
  showDialog(`Apply for ${listing.title}`, `<form class="form-grid" data-submit="apply" data-id="${escape(listing.id)}">
    ${field('Tenancy start', 'start_date', 'date', {required: '', min: [today(), listing.available_from].filter(Boolean).sort().at(-1)})}
    ${field('Tenancy end', 'end_date', 'date', {required: '', min: today()})}
    ${textarea('Message to the landlord', 'message', {required: '', maxlength: 750})}${formError}${submit('Send application')}
  </form>`);
}

function workspace(subsection) {
  const user = session.user;
  if (!user) return `<section class="section wrap workspace"><div class="section-heading"><h1>Housing workspace</h1></div>${noData('Sign in to manage your housing account.')}<div class="inline">${button('Sign in', 'signin')}</div></section>`;
  const sections = roleSections[user.role] || [];
  const active = sections.some(([key]) => key === subsection) ? subsection : sections[0]?.[0];
  const nav = sections.map(([key, label]) => `<a href="#workspace/${key}" ${active === key ? 'aria-current="page"' : ''}>${label}</a>`).join('');
  const activeLabel = sections.find(([key]) => key === active)?.[1];
  return `<section class="section wrap workspace"><div class="section-heading"><div><p class="eyebrow workspace-label">${escape(user.name)}</p><h1>${escape(roleTitle[user.role] || 'Workspace')}</h1></div></div>
    ${user.suspended ? '<p class="notice">This landlord account is suspended. Its listings are hidden.</p>' : ''}
    <div class="workspace-grid"><nav class="side-nav" aria-label="Workspace navigation">${nav}</nav><section class="workspace-content" data-section="${escape(active)}" aria-labelledby="section-title"><h2 id="section-title">${escape(activeLabel)}</h2><div id="workspace-body">${noData('Loading…')}</div></section></div></section>`;
}

function record(title, state, content, customState) {
  return `<article class="panel"><div class="panel-heading"><h3>${escape(title)}</h3>${state ? badge(state, customState) : ''}</div>${content}</article>`;
}

async function showApplications() {
  const {applications = []} = await api('/api/applications');
  if (!applications.length) return noData('There are no applications yet.');
  return `<div class="stack">${applications.map(item => {
    const state = item.decision || item.status || 'pending';
    const controls = session.user.role === 'landlord' && !session.user.suspended && ['pending', 'submitted'].includes(state)
      ? `<div class="inline">${button('Accept application', 'application-accepted', item.id)}${button('Decline', 'application-declined', item.id, 'secondary danger')}</div>` : '';
    return record(item.listing_title || item.title || `Application #${item.id}`, state,
      `${details([['Tenancy start', dateOnly(item.start_date)], ['Tenancy end', dateOnly(item.end_date)], ['Applicant', item.student_name || session.user.name], ['Submitted', timestamp(item.created_at || item.submitted_at)]])}${item.message ? `<p>${escape(item.message)}</p>` : ''}${controls}`);
  }).join('')}</div>`;
}

async function showTenancies() {
  const {tenancies = []} = await api('/api/tenancies');
  if (!tenancies.length) return noData('Accepted applications turn into tenancies here.');
  return `<div class="stack">${tenancies.map(item => record(item.listing_title || item.title || `Tenancy #${item.id}`, item.status,
    details([['Starts', dateOnly(item.start_date)], ['Ends', dateOnly(item.end_date)], ['Student', item.student_name || session.user.name], ['Landlord', item.landlord_name || '—']]))).join('')}</div>`;
}

function repairControls(item) {
  const {id, state, closed_at: closedAt} = item;
  if (session.user.role === 'landlord' && !session.user.suspended) {
    const schedule = button('Schedule visit', 'repair-schedule', id);
    if (state === 'reported') return button('Mark under review', 'repair-review', id, 'secondary') + schedule;
    if (state === 'landlord_review') return schedule + button('Reject request', 'repair-reject', id, 'secondary danger');
    if (state === 'scheduled') return button('Start repair', 'repair-start', id) + button('Reschedule visit', 'repair-schedule', id, 'secondary');
    if (state === 'in_repair' && !closedAt) return button('Close repair', 'repair-close', id);
  }
  if (session.user.role === 'student') {
    if (state === 'scheduled') return button('Withdraw request', 'repair-withdraw', id, 'secondary danger');
    if (state === 'in_repair' && closedAt) return button('Confirm fix', 'repair-confirm', id);
  }
  return '';
}

async function showRepairs() {
  const {repairs = []} = await api('/api/repairs');
  const controls = session.user.role === 'student' ? `<div class="inline">${button(`${icon('tool')} Report a repair`, 'new-repair')}</div>` : '';
  const records = repairs.map(item => {
    const actions = repairControls(item);
    const photo = imageSource(item.photo_url);
    return record(`${titleCase(item.category)} · #${item.id}`, item.state, `<div class="inline">${badge(item.urgency)}${photo ? `<a class="button secondary" href="${photo}" target="_blank" rel="noopener noreferrer">View photo ${icon('diagonal')}</a>` : ''}</div>
      <p>${escape(item.description)}</p>
      ${details([['Student', item.student_name || '—'], ['Landlord', item.landlord_name || '—'], ['Reported', timestamp(item.created_at)], ['Scheduling deadline', timestamp(item.deadline_at)], ['Visit', timestamp(item.scheduled_at)], ['Contractor', item.contractor || '—'], ...(item.escalated_at ? [['Escalated', timestamp(item.escalated_at)]] : [])])}
      ${item.close_note ? `<p><strong>Repair note</strong> ${escape(item.close_note)}</p>` : ''}${actions ? `<div class="inline">${actions}</div>` : ''}`, item.state === 'in_repair' && item.closed_at ? 'Awaiting tenant confirmation' : titleCase(item.state));
  });
  return `<div class="stack">${controls}${records.join('') || noData('No repairs have been reported.')}</div>`;
}

async function newRepairDialog() {
  const {tenancies = []} = await api('/api/tenancies');
  const active = tenancies.filter(item => item.start_date <= today() && item.end_date > today());
  if (!active.length) {
    showDialog('Report a repair', noData('You need an active tenancy to report a repair.'));
    return;
  }
  showDialog('Report a repair', `<form class="form-grid" data-submit="new-repair">
    <div class="full">${select('Tenancy', 'tenancy_id', active.map(item => [item.id, item.listing_title || item.title || `Tenancy #${item.id}`]))}</div>
    ${select('Category', 'category', [['', 'Choose a category'], ...['Plumbing', 'Electrical', 'Heating', 'Appliance', 'Safety', 'Other'].map(label => [label.toLowerCase(), label])])}
    ${select('Urgency', 'urgency', [['routine', 'Routine'], ['urgent', 'Urgent']], 'routine')}
    ${textarea('Describe the problem', 'description', {required: '', maxlength: 3000})}
    <div class="full">${field('Photo (optional)', 'photo', 'file', {accept: 'image/png,image/jpeg,image/webp'})}</div>
    ${formError}${submit('Submit repair request')}
  </form>`);
}

function repairActionDialog(action, id) {
  const labels = {review: 'Mark under review', reject: 'Reject request', schedule: 'Schedule repair visit', start: 'Start repair', close: 'Close repair', confirm: 'Confirm fix', withdraw: 'Withdraw request'};
  const messages = {review: 'The request will move to landlord review.', reject: 'The request will be marked rejected and the tenant will receive a notification.', start: 'The repair will be marked in progress.', confirm: 'Confirm that the repair has been fixed.', withdraw: 'The request will be withdrawn.'};
  let inputs = messages[action] ? `<p class="full">${messages[action]}</p>` : '';
  if (action === 'schedule') inputs = `${field('Visit date and time', 'scheduled_at', 'datetime-local', {required: ''})}${field('Contractor (optional)', 'contractor', 'text', {maxlength: 120})}`;
  if (action === 'close') inputs = textarea('Describe the completed work', 'note', {required: '', maxlength: 3000});
  showDialog(labels[action], `<form class="form-grid" data-submit="repair-action" data-action-name="${action}" data-id="${escape(id)}">${inputs}${formError}${submit(labels[action])}</form>`);
}

async function showNotifications() {
  const {notifications = []} = await api('/api/notifications');
  return notifications.length ? `<div class="stack">${notifications.map(item => record(item.subject || 'Notification', '', `<p>${escape(item.message)}</p><small class="muted">${escape(timestamp(item.created_at))}</small>`)).join('')}</div>` : noData('You are all caught up.');
}

async function showProperties() {
  const [{properties = []}, {listings: ownListings = []}] = await Promise.all([api('/api/properties'), api('/api/my-listings')]);
  const user = session.user;
  const controls = user.suspended ? '' : `<div class="inline">${button('Add property', 'new-property')}${properties.length && user.verified ? button('New listing', 'new-listing', '', 'secondary') : ''}</div>`;
  return `<div class="stack">${!user.verified ? '<p class="notice">Complete landlord verification before your listings go live.</p>' : ''}${controls}
    <section class="panel"><h3>Properties</h3>${properties.length ? `<div class="table-scroll"><table><thead><tr><th scope="col">Address</th><th scope="col">Area</th><th scope="col">Location</th></tr></thead><tbody>${properties.map(item => `<tr><td>${escape(item.address)}</td><td>${escape(item.area)}</td><td>${validCoordinates(item) ? `${escape(item.latitude)}, ${escape(item.longitude)}` : '—'}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Add a property before creating a listing.</p>'}</section>
    <section class="panel"><h3>My listings</h3>${ownListings.length ? `<div class="table-scroll"><table><thead><tr><th scope="col">Room</th><th scope="col">Rent</th><th scope="col">Status</th></tr></thead><tbody>${ownListings.map(item => `<tr><td>${escape(item.title)}</td><td>${money(item.rent)}</td><td>${badge(item.moderation_status || item.status || (item.published ? 'approved' : 'pending'))}${item.moderation_reason ? `<p>${escape(item.moderation_reason)}</p>` : ''}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Your listings will appear here.</p>'}</section>
  </div>`;
}

function propertyDialog() {
  showDialog('Add property', `<form class="form-grid" data-submit="new-property">
    <div class="full">${field('Street address', 'address', 'text', {required: '', maxlength: 240})}</div>
    <div class="full">${field('Area', 'area', 'text', {required: '', maxlength: 100})}</div>
    ${field('Latitude', 'latitude', 'number', {required: '', min: -90, max: 90, step: 'any', placeholder: 'e.g. 32.55'})}${field('Longitude', 'longitude', 'number', {required: '', min: -180, max: 180, step: 'any', placeholder: 'e.g. 35.85'})}
    ${formError}${submit('Save property')}
  </form>`);
}

async function newListingDialog() {
  const {properties = []} = await api('/api/properties');
  if (!properties.length) return propertyDialog();
  showDialog('Create listing', `<form class="form-grid" data-submit="new-listing">
    <div class="full">${select('Property', 'property_id', properties.map(item => [item.id, `${item.address} · ${item.area}`]))}</div>
    <div class="full">${field('Listing title', 'title', 'text', {required: '', maxlength: 140})}</div>
    ${field('Monthly rent (JOD)', 'rent', 'number', {required: '', min: '0.01', step: '0.01'})}${field('Capacity', 'capacity', 'number', {required: '', min: 1, max: 20})}
    ${select('Room type', 'room_type', optionsFor(roomTypes))}${field('Available from', 'available_from', 'date', {required: ''})}
    <div class="full">${field('Facilities (separate with commas)', 'facilities', 'text', {placeholder: 'Wi-Fi, kitchen, laundry', maxlength: 500})}</div>
    <label class="field checkbox full"><input type="checkbox" name="bills_included"> Bills included in rent</label>
    <div class="full">${field('Room photo (optional)', 'photo', 'file', {accept: 'image/png,image/jpeg,image/webp'})}</div>
    ${formError}${submit('Send for moderation')}
  </form>`);
}

async function showVerification() {
  const {verification: latest} = await api('/api/verification');
  if (session.user.verified) return `<div class="panel">${badge('approved', 'Verified')}<p>The Housing Office has verified your account.</p></div>`;
  if (session.user.suspended) return noData('Verification is unavailable while your account is suspended.');
  if (latest?.status === 'pending') return `<div class="panel">${badge('pending')}<p>The Housing Office is reviewing your documents.</p></div>`;
  return `<div class="stack">${latest?.status === 'rejected' ? `<p class="notice">${escape(latest.reason || 'The Housing Office rejected the last submission.')}</p>` : ''}<form class="panel form-grid" data-submit="verification">
    <p class="full">Upload a copy of your ID and proof of ownership for Housing Office review.</p>
    <div class="full">${field('Identity document', 'identity', 'file', {required: '', accept: 'application/pdf,image/png,image/jpeg,image/webp'})}</div>
    <div class="full">${field('Proof of ownership', 'ownership', 'file', {required: '', accept: 'application/pdf,image/png,image/jpeg,image/webp'})}</div>
    ${formError}${submit('Submit for verification')}
  </form></div>`;
}

async function showVerifications() {
  const {verifications = []} = await api('/api/verifications');
  if (!verifications.length) return noData('There are no verification submissions yet.');
  return `<div class="stack">${verifications.map(item => record(item.landlord_name, item.status,
    `${details([['Email', item.email], ['Submitted', timestamp(item.created_at)]])}${item.reason ? `<p>${escape(item.reason)}</p>` : ''}
     <div class="inline"><a class="button secondary" href="/api/verifications/${encode(item.id)}/file/identity" target="_blank" rel="noopener noreferrer">Identity document ${icon('diagonal')}</a>
     <a class="button secondary" href="/api/verifications/${encode(item.id)}/file/ownership" target="_blank" rel="noopener noreferrer">Ownership document ${icon('diagonal')}</a></div>
     ${item.status === 'pending' ? `<div class="inline">${button('Approve verification', 'verification-approve', item.id)}${button('Reject', 'verification-reject', item.id, 'secondary danger')}</div>` : ''}`)).join('')}</div>`;
}

async function showModeration() {
  const {listings: queue = []} = await api('/api/moderation');
  if (!queue.length) return noData('There are no listings awaiting review.');
  return `<div class="stack">${queue.map(item => {
    const photo = imageSource(item.photo_url);
    return record(item.title, item.status || 'pending', `${details([['Address', item.address], ['Monthly rent', money(item.rent)], ['Landlord', item.landlord_name], ['Capacity', item.capacity], ['Room type', titleCase(item.room_type)], ['Available from', dateOnly(item.available_from)], ['Facilities', (item.facilities || []).join(', ') || '—']])}
      ${item.moderation_reason ? `<p>${escape(item.moderation_reason)}</p>` : ''}<div class="inline">${photo ? `<a class="button secondary" href="${photo}" target="_blank" rel="noopener noreferrer">View room photo ${icon('diagonal')}</a>` : ''}${item.status !== 'approved' ? button('Approve listing', 'moderation-approve', item.id) : ''}${item.status !== 'rejected' ? button('Reject listing', 'moderation-reject', item.id, 'secondary danger') : ''}</div>`);
  }).join('')}</div>`;
}

async function showLandlords() {
  const {landlords = []} = await api('/api/landlords');
  if (!landlords.length) return noData('There are no registered landlords.');
  return `<div class="stack">${landlords.map(item => record(item.name, item.suspended ? 'suspended' : (item.verified ? 'approved' : 'pending'), `<p>${escape(item.email)}</p>${item.suspended ? `<p><strong>Suspension reason</strong> ${escape(item.suspension_reason)}</p>` : `<div class="inline">${button('Suspend landlord', 'suspend', item.id, 'secondary danger')}</div>`}`, item.suspended ? 'Suspended' : (item.verified ? 'Verified' : 'Unverified'))).join('')}</div>`;
}

function standardTable(columns, rows, caption) {
  return `<div class="table-scroll"><table aria-label="${escape(caption)}"><thead><tr>${columns.map(column => `<th scope="col">${escape(column)}</th>`).join('')}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${escape(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

let dashboardFilters = {};
async function showDashboard() {
  const query = new URLSearchParams(Object.entries(dashboardFilters).filter(([, value]) => value));
  const [result, {landlords = []}] = await Promise.all([api(`/api/dashboard${query.size ? `?${query}` : ''}`), api('/api/landlords')]);
  const rentRows = (result.average_rent_by_area || []).map(item => [item.area, money(item.average_rent)]);
  const repairRows = (result.by_landlord || []).map(item => [item.landlord_name, item.open, item.overdue, item.closed]);
  const metrics = [['Vacant rooms', result.vacant_rooms], ['Open repairs', result.repairs?.open], ['Overdue repairs', result.repairs?.overdue], ['Closed repairs', result.repairs?.closed]];
  return `<div class="stack"><form class="panel form-grid" data-submit="dashboard-filter">${field('Repairs reported in', 'month', 'month', {value: dashboardFilters.month || ''})}
      ${select('Landlord', 'landlord_id', [['', 'All landlords'], ...landlords.map(item => [item.id, item.name])], dashboardFilters.landlord_id, false)}${formError}${submit('Apply filters')}</form>
    <div class="stats">${metrics.map(([label, value]) => `<article class="panel"><div>${label}</div><strong class="stat-value">${escape(value ?? 0)}</strong></article>`).join('')}</div>
    ${record('Average monthly rent by area', '', rentRows.length ? standardTable(['Area', 'Average rent'], rentRows, 'Average monthly rent by area') : '<p class="muted">No published listings match these filters.</p>')}
    ${record('Repair performance by landlord', '', repairRows.length ? standardTable(['Landlord', 'Open', 'Overdue', 'Closed'], repairRows, 'Repair performance by landlord') : '<p class="muted">No repairs match these filters.</p>')}
  </div>`;
}

async function showAudit() {
  const {audit = []} = await api('/api/audit');
  return audit.length ? `<div class="panel">${standardTable(['Date', 'Actor', 'Action', 'Target', 'Details'], audit.map(item => [timestamp(item.created_at), item.actor_name, titleCase(item.action.replaceAll('.', '_')), item.target, item.detail || '—']), 'Audit entries')}</div>` : noData('The audit log is empty.');
}

const workspaceRenderers = {
  applications: showApplications, tenancies: showTenancies, repairs: showRepairs, notifications: showNotifications,
  properties: showProperties, verification: showVerification, verifications: showVerifications, moderation: showModeration,
  landlords: showLandlords, dashboard: showDashboard, audit: showAudit
};

async function render(refreshSession = false) {
  const version = ++renderVersion;
  const {page, subsection} = currentRoute();
  if (refreshSession) {
    try {
      const newSession = await api('/api/me');
      if (version !== renderVersion) return;
      session = newSession;
    } catch (error) {
      if (version === renderVersion) showToast(error.message, true);
    }
  }
  if (version !== renderVersion) return;
  updateHeader(page);
  if (page !== 'workspace') {
    main.innerHTML = browse(page);
    await loadListings();
    return;
  }
  main.innerHTML = workspace(subsection);
  const target = document.querySelector('#workspace-body');
  const renderer = workspaceRenderers[target?.parentElement.dataset.section];
  if (!renderer) return;
  try {
    const html = await renderer();
    if (version === renderVersion) target.innerHTML = html;
  } catch (error) {
    if (version === renderVersion) target.innerHTML = noData(error.message);
  }
}

function officeDecisionDialog(kind, approved, id) {
  const noun = kind === 'moderation' ? 'listing' : 'verification';
  const label = `${approved ? 'Approve' : 'Reject'} ${noun}`;
  const prompt = kind === 'moderation' ? 'The approved listing will appear in public search.' : 'The landlord will be able to submit listings for moderation.';
  const body = approved ? `<p class="full">${prompt}</p>` : textarea('Reason', 'reason', {required: '', minlength: 2, maxlength: 300});
  showDialog(label, `<form class="form-grid" data-submit="${kind === 'verification' ? 'verification-decision' : kind}" data-id="${escape(id)}" data-approved="${approved}">${body}${formError}${submit(label)}</form>`);
}

function applicationDecisionDialog(decision, id) {
  const accepted = decision === 'accepted';
  const label = accepted ? 'Accept application' : 'Decline application';
  showDialog(label, `<form class="form-grid" data-submit="application-decision" data-id="${escape(id)}" data-decision="${decision}">
    <p class="full">${accepted ? 'Accepting this application creates a tenancy if the room has capacity for the requested dates.' : 'The student will receive your decision.'}</p>${formError}${submit(label)}
  </form>`);
}

function suspendDialog(id) {
  showDialog('Suspend landlord', `<form class="form-grid" data-submit="suspend" data-id="${escape(id)}">
    <p class="full">Suspending this landlord hides their listings from public search.</p>${textarea('Reason for suspension', 'reason', {required: '', minlength: 2, maxlength: 300})}${formError}${submit('Suspend landlord')}
  </form>`);
}

function fileContents(file) {
  if (!file?.size) return Promise.resolve(undefined);
  if (file.size > 2_000_000) return Promise.reject(new Error('Choose a file of up to 2 MB.'));
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('The selected file could not be read.'));
    reader.readAsDataURL(file);
  });
}

const submissionHandlers = {
  async login(data) {
    const result = await api('/api/login', data);
    session.user = result.user;
    return {message: 'Signed in.', route: '#workspace'};
  },
  async register(data) {
    const result = await api('/api/register', data);
    session.user = result.user;
    return {message: 'Your landlord account was created.', route: '#workspace/verification'};
  },
  async apply(data, form) {
    if (data.end_date <= data.start_date) throw new Error('The end date must follow the start date.');
    await api('/api/applications', {...data, listing_id: Number(form.dataset.id)});
    return {message: 'Application sent.', route: '#workspace/applications'};
  },
  async 'application-decision'(data, form) {
    await api(`/api/applications/${encode(form.dataset.id)}/decision`, {decision: form.dataset.decision});
    return {message: form.dataset.decision === 'accepted' ? 'Application accepted and tenancy created.' : 'Application declined.'};
  },
  async 'new-repair'(data) {
    await api('/api/repairs', {...data, tenancy_id: Number(data.tenancy_id), photo: await fileContents(data.photo)});
    return {message: 'Repair request submitted.'};
  },
  async 'repair-action'(data, form) {
    if (data.scheduled_at) data.scheduled_at = new Date(data.scheduled_at).toISOString();
    await api(`/api/repairs/${encode(form.dataset.id)}/action`, {...data, action: form.dataset.actionName});
    return {message: 'Repair updated.'};
  },
  async 'new-property'(data) {
    await api('/api/properties', {...data, latitude: Number(data.latitude), longitude: Number(data.longitude)});
    return {message: 'Property added.'};
  },
  async 'new-listing'(data) {
    await api('/api/listings', {...data, property_id: Number(data.property_id), rent: Number(data.rent), capacity: Number(data.capacity), bills_included: data.bills_included === 'on', photo: await fileContents(data.photo)});
    return {message: 'Listing submitted for moderation.'};
  },
  async verification(data) {
    const [identity, ownership] = await Promise.all([fileContents(data.identity), fileContents(data.ownership)]);
    await api('/api/verification', {identity, ownership});
    return {message: 'Documents submitted to the Housing Office.'};
  },
  async 'verification-decision'(data, form) {
    await api(`/api/verifications/${encode(form.dataset.id)}/decision`, {...data, approved: form.dataset.approved === 'true'});
    return {message: 'Verification decision recorded.'};
  },
  async moderation(data, form) {
    await api(`/api/listings/${encode(form.dataset.id)}/moderate`, {...data, approved: form.dataset.approved === 'true'});
    return {message: 'Listing decision recorded.'};
  },
  async suspend(data, form) {
    await api(`/api/landlords/${encode(form.dataset.id)}/suspend`, data);
    return {message: 'Landlord suspended.'};
  },
  async 'dashboard-filter'(data) {
    dashboardFilters = data;
    return {};
  }
};

function finishSubmission({message, route}) {
  if (dialog.open) dialog.close();
  if (message) showToast(message);
  if (route && window.location.hash !== route) window.location.hash = route;
  else void render(true);
}

const actions = {
  signin: () => authDialog(),
  register: () => authDialog(true),
  'close-dialog': () => dialog.close(),
  async logout() {
    await api('/api/logout', {});
    session.user = null;
    finishSubmission({message: 'Signed out.', route: '#home'});
  },
  async demo(id) {
    finishSubmission(await submissionHandlers.login({email: `${id}@example.test`, password: 'RentEaseDemo2026!'}));
  },
  grid() {
    mode = 'grid';
    renderResults();
  },
  map() {
    mode = 'map';
    renderResults();
  },
  'street-map': loadStreetMap,
  reset() {
    Object.keys(filters).forEach(key => delete filters[key]);
    const form = document.querySelector('#filter-form');
    if (form) {
      form.querySelectorAll('input,select').forEach(input => { input.value = ''; });
      form.querySelector('input')?.focus();
    }
    return loadListings();
  },
  listing(id) {
    const listing = listings.find(item => String(item.id) === id);
    if (listing) listingDialog(listing);
  },
  apply(id) {
    const listing = listings.find(item => String(item.id) === id);
    if (listing) applicationDialog(listing);
  },
  'application-accepted': id => applicationDecisionDialog('accepted', id),
  'application-declined': id => applicationDecisionDialog('declined', id),
  'new-property': propertyDialog,
  'new-listing': newListingDialog,
  'new-repair': newRepairDialog,
  'verification-approve': id => officeDecisionDialog('verification', true, id),
  'verification-reject': id => officeDecisionDialog('verification', false, id),
  'moderation-approve': id => officeDecisionDialog('moderation', true, id),
  'moderation-reject': id => officeDecisionDialog('moderation', false, id),
  suspend: suspendDialog
};

for (const action of ['review', 'reject', 'schedule', 'start', 'close', 'confirm', 'withdraw']) {
  actions[`repair-${action}`] = id => repairActionDialog(action, id);
}

document.addEventListener('click', async event => {
  const target = event.target.closest('button[data-action]');
  if (!target) return;
  const action = actions[target.dataset.action];
  if (!action) return;
  const asyncButton = ['logout', 'demo', 'new-listing', 'new-repair'].includes(target.dataset.action);
  if (asyncButton) target.disabled = true;
  try {
    await action(target.dataset.id);
  } catch (error) {
    if (dialog.open) {
      let output = dialog.querySelector('.form-error');
      if (!output) {
        output = document.createElement('p');
        output.className = 'form-error';
        output.setAttribute('role', 'alert');
        dialog.querySelector('.dialog-box').append(output);
      }
      output.textContent = error.message;
    } else showToast(error.message, true);
  } finally {
    if (asyncButton) target.disabled = false;
  }
});

document.addEventListener('submit', async event => {
  const form = event.target;
  if (form.id === 'filter-form') {
    event.preventDefault();
    Object.assign(filters, formValues(form));
    await loadListings();
    return;
  }
  const handler = submissionHandlers[form.dataset.submit];
  if (!handler) return;
  event.preventDefault();
  if (form.getAttribute('aria-busy') === 'true') return;
  const output = form.querySelector('.form-error');
  const submitButton = form.querySelector('button[type="submit"]');
  if (output) output.textContent = '';
  if (submitButton) submitButton.disabled = true;
  form.setAttribute('aria-busy', 'true');
  try {
    finishSubmission(await handler(formValues(form), form));
  } catch (error) {
    if (output) output.textContent = error.message;
    else showToast(error.message, true);
  } finally {
    if (submitButton) submitButton.disabled = false;
    form.removeAttribute('aria-busy');
  }
});

window.addEventListener('hashchange', () => {
  if (dialog.open) dialog.close();
  window.scrollTo(0, 0);
  void render(currentRoute().page === 'workspace');
});

document.querySelector('.skip-link').addEventListener('click', event => {
  event.preventDefault();
  main.focus();
});

void render(true);
