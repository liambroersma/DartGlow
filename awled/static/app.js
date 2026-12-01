'use strict';
const $ = id => document.getElementById(id);
const clone = v => JSON.parse(JSON.stringify(v));
const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;
const IPV4 = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/;
let config = null, saved = null, revision = '', defaults = null, busy = false, selected = null, hsv = [0, 0, 100];

const colorNames = {
  GROEN: ['My turn', 'Your normal turn'], GEEL: ['Pick up darts', 'Takeout after your turn'],
  BLAUW: ['Opponent', 'Their turn'], ORANJE: ['Offline', 'Board stopped or not connected'],
  PAARS: ['Calibration', 'Board is calibrating']};
const effectNames = {score_0: 'No score (0)', score_26: 'Score 26', score_100_139: 'Score 100–139',
  score_140_179: 'Score 140–179', score_180: '180!', high_finish: 'High finish', bust: 'Bust',
  game_won: 'Game won', match_won: 'Match won'};
const effectLabel = key => effectNames[key] || 'Score ' + key.slice(6);
// key: [label, help, min, max, group]
const fields = {
  wled_ip: ['WLED address', 'The IP address of your light ring, e.g. 192.168.1.50', null, null, 'connection'],
  board_id: ['Board ID', 'Your Autodarts board. Pasting a link that contains it also works.', null, null, 'connection'],
  led_count: ['Number of LEDs', '0 = detect automatically', 0, 8192, 'connection'],
  boot_effect: ['Animation', 'WLED effect name', null, null, 'boot'],
  boot_speed: ['Speed', '0–255', 0, 255, 'boot'], boot_intensity: ['Intensity', '0–255', 0, 255, 'boot'],
  boot_ready_seconds: ['Ends after', 'Seconds of stable status before the animation stops', 1, 120, 'boot'],
  effect_duration: ['Effect duration', 'How long an effect plays', 1, 60, 'timers'],
  high_finish_min: ['High finish from', 'Lowest checkout that counts as a high finish', 1, 170, 'timers'],
  sync_interval: ['Cloud sync', '', 1, 300, 'timers'], fallback_interval: ['Fallback check', '', 1, 60, 'timers'],
  reconnect_interval: ['Reconnect after', '', 1, 120, 'timers'], watchdog_interval: ['Light watchdog', '', 1, 20, 'timers'],
  auth_confirm_seconds: ['Sign-in recheck delay', 'Between two failed checks', 1, 20, 'timers'],
  auth_cooldown: ['Sign-in recovery pause', 'Minimum time between recoveries', 60, 3600, 'timers'],
  auth_interval: ['Sign-in check every', '', 60, 3600, 'timers']};

// ---------- basics ----------
let noticeTimer = 0;
function notice(message, error = false) {
  const n = $('notice'); n.textContent = message; n.hidden = !message; n.classList.toggle('error', error);
  clearTimeout(noticeTimer);
  if (message && !error) noticeTimer = setTimeout(() => { n.hidden = true; }, 8000);
}
function element(tag, text, cls) { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; }
function button(text, fn, cls) { const b = element('button', text, cls); b.type = 'button'; b.onclick = fn; return b; }
function hex(rgb) { return '#' + rgb.map(v => v.toString(16).padStart(2, '0')).join(''); }
function show(view) {
  for (const v of document.querySelectorAll('.view')) v.hidden = v.id !== view;
  $('signout').hidden = !['app', 'wizard'].includes(view);
  updateSavebar();
}
function controls() { document.querySelectorAll('button, input').forEach(el => { if (!el.closest('#notice')) el.disabled = busy; }); }
async function api(action, body = {}) {
  const r = await fetch('/api/' + action, {method: 'POST', credentials: 'same-origin',
    headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  let d = {};
  try { d = await r.json(); } catch (e) { /* keep default message */ }
  if (r.status === 401 && d.signin) show('loginView');
  if (!r.ok) throw Error(d.error || 'Something went wrong. Please try again.');
  return d;
}
async function operation(fn, waiting) {
  if (busy) return;
  busy = true; controls();
  if (waiting) notice(waiting);
  try { await fn(); } catch (e) { notice(e.message, true); } finally { busy = false; controls(); }
}
function isDirty() { return config && saved && JSON.stringify(config) !== JSON.stringify(saved); }
function updateSavebar() { $('savebar').hidden = $('app').hidden || !isDirty(); }
function changed() { updateSavebar(); }

// ---------- start ----------
async function start() {
  try {
    const s = await api('session');
    if (!s.claimed) return show('pairView');
    if (!s.authenticated) return show('loginView');
    await loadConfig();
    if (config.wled_ip && config.board_id) { show('app'); openTab('overview'); }
    else { show('wizard'); wizardStep(1); }
  } catch (e) { show('loading'); notice('Cannot reach your Pi. Check that it is switched on and that you use the address shown after installation.', true); }
}
async function loadConfig() {
  const d = await api('config');
  config = d.config; saved = clone(d.config); revision = d.revision; defaults = d.defaults;
  render();
}

$('pairForm').onsubmit = e => { e.preventDefault();
  if ($('pairPassword').value !== $('pairPassword2').value) return notice('The two passwords are not the same.', true);
  operation(async () => { await api('pair', {code: $('pairCode').value, password: $('pairPassword').value}); notice(''); await start(); });
};
$('loginForm').onsubmit = e => { e.preventDefault();
  operation(async () => { await api('login', {password: $('loginPassword').value}); $('loginPassword').value = ''; notice(''); await start(); });
};
$('signout').onclick = () => {
  if (isDirty() && !confirm('You have unsaved changes. Sign out anyway?')) return;
  operation(async () => { await api('logout'); saved = config = null; show('loginView'); });
};

// ---------- first setup ----------
function wizardStep(n) {
  document.querySelectorAll('#wizard [data-page]').forEach(p => { p.hidden = p.dataset.page !== String(n); });
  document.querySelectorAll('.progress li').forEach(li => li.classList.toggle('done', Number(li.dataset.step) <= n));
  if (n === 1) $('wizIp').value = config.wled_ip;
  if (n === 2) $('wizBoard').value = config.board_id;
  if (n === 3) { $('wizAsk').hidden = true; $('wizHelp').hidden = true; }
}
function deviceList(target, devices, choose) {
  target.replaceChildren(...devices.map(d => {
    const b = button('', () => { target.querySelectorAll('button').forEach(x => x.classList.remove('chosen')); b.classList.add('chosen'); choose(d.ip); }, 'device');
    b.append(element('strong', d.name), element('small', d.ip + (d.leds ? ' · ' + d.leds + ' LEDs' : '')));
    return b;
  }));
}
function search(target, choose) {
  return operation(async () => {
    const d = await api('discover');
    deviceList(target, d.devices, choose);
    if (d.devices.length === 1) target.querySelector('button').click();
    notice(d.devices.length ? 'Found ' + d.devices.length + ' WLED device' + (d.devices.length > 1 ? 's' : '') + '. Tap yours.' :
      'No WLED found. Is it switched on? You can also type its address (shown in the WLED app).', !d.devices.length);
  }, 'Searching your network… this takes a few seconds.');
}
$('wizSearch').onclick = () => search($('wizFound'), ip => { $('wizIp').value = ip; });
$('wizNext1').onclick = () => {
  const ip = $('wizIp').value.trim();
  if (!IPV4.test(ip)) return notice('Choose a found device, or type an address like 192.168.1.50.', true);
  config.wled_ip = ip; notice(''); wizardStep(2);
};
$('wizBack2').onclick = () => wizardStep(1);
$('wizNext2').onclick = () => {
  const m = $('wizBoard').value.match(UUID);
  if (!m) return notice('That does not look like a Board ID. It looks like 1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f.', true);
  config.board_id = m[0].toLowerCase(); notice(''); wizardStep(3);
};
$('wizBack3').onclick = () => wizardStep(2);
function wizardTest() {
  $('wizHelp').hidden = true; $('wizAsk').hidden = true;
  return operation(async () => {
    try { await api('preview', {config, event: 'GROEN'}); notice(''); $('wizAsk').hidden = false; }
    catch (e) { $('wizHelp').hidden = false; throw e; }
  }, 'Look at your board: green for three seconds…');
}
$('wizTest').onclick = wizardTest;
$('wizRetry').onclick = wizardTest;
$('wizNo').onclick = () => { $('wizAsk').hidden = true; $('wizHelp').hidden = false; };
$('wizRestart').onclick = () => wizardStep(1);
$('wizYes').onclick = () => operation(async () => {
  const d = await api('apply', {config, revision});
  revision = d.revision; saved = clone(config); render();
  show('app'); openTab('overview'); notice(d.message, !d.applied);
});

// ---------- tabs ----------
function openTab(name) {
  document.querySelectorAll('[role=tab]').forEach(t => t.setAttribute('aria-selected', String(t.dataset.tab === name)));
  document.querySelectorAll('[data-panel]').forEach(p => { p.hidden = p.dataset.panel !== name; });
  if (name === 'overview') refreshStatus();
}
document.querySelectorAll('[role=tab]').forEach(t => { t.onclick = () => openTab(t.dataset.tab); });

// ---------- overview ----------
function headline(title, text, action, fn) {
  $('headTitle').textContent = title; $('headText').textContent = text;
  $('headAction').hidden = !action; $('headAction').textContent = action || ''; $('headAction').onclick = fn;
}
function refreshStatus() {
  if (busy) { setTimeout(refreshStatus, 300); return; }  // runs once the current action is done
  return operation(async () => {
    const s = await api('status');
    const running = Object.values(s.services).every(Boolean);
    const checks = [
      [s.wled, 'Lights', s.wled ? s.wled.name + (s.wled.leds ? ' · ' + s.wled.leds + ' LEDs' : '') : 'Not responding at ' + config.wled_ip],
      [s.configured, 'Board', s.configured ? 'Board ID set' : 'Board ID missing'],
      [s.autodarts, 'Autodarts on this Pi', s.autodarts ? 'Running' : 'Not reachable'],
      [s.media, 'Caller voice pack', s.media ? 'Installed' : 'Missing'],
      [running, 'Light services', running ? 'Running' : 'Paused or stopped'],
      [s.signed_in, 'Autodarts sign-in', s.signed_in ? 'Signed in' : 'Not signed in yet']];
    $('checks').replaceChildren(...checks.map(([ok, label, detail]) => {
      const li = element('li', '', ok ? 'ok' : 'bad'); li.append(element('strong', label), element('span', detail)); return li;
    }));
    if (!s.configured) headline('Finish setup', 'Your lights or board are not set yet.', 'Start setup', () => { show('wizard'); wizardStep(1); });
    else if (!s.wled) headline('Your lights are not responding', 'Check that the ring is switched on and on the same Wi-Fi as the Pi. If its address changed, search for it again.', 'Check connection', () => openTab('settings'));
    else if (!s.media) headline('One more step: a voice pack', 'Autodarts WLED needs a Darts-Caller voice pack. On the Pi, run ~/.local/bin/autodarts-wled and choose 11 to import your voice pack folder.', null);
    else if (!running) headline('Your lights are paused', 'Start them to follow your game again.', 'Start lights', () => startLights());
    else if (!s.signed_in) headline('Sign in to Autodarts', 'Open the sign-in page, then follow the Autodarts device login. Your browser may warn about the Pi\'s own certificate; that is expected for this page on your network.', 'Open sign-in page', () => window.open('https://' + location.hostname + ':8079', '_blank', 'noopener'));
    else headline('Your board is ready', 'Your lights follow your game automatically. Change colors and effects any time.', null);
  });
}
$('refresh').onclick = refreshStatus;
function startLights() { return operation(async () => { notice((await api('start')).message); }, 'Starting your lights…').then(() => { if (!$('app').hidden && !document.querySelector('[data-panel=overview]').hidden) refreshStatus(); }); }

// ---------- editor rendering ----------
function addField(key) {
  const [name, help, min, max, group] = fields[key];
  const label = element('label', name), input = element('input');
  input.id = 'field-' + key; input.value = config[key];
  input.type = typeof config[key] === 'number' ? 'number' : 'text';
  if (min !== null) { input.min = min; input.max = max; input.step = 1; input.inputMode = 'numeric'; }
  if (key === 'boot_effect') input.setAttribute('list', 'effectNames');
  if (key === 'wled_ip') input.inputMode = 'decimal';
  input.spellcheck = false;
  input.oninput = () => { config[key] = input.type === 'number' ? Number(input.value) : input.value.trim(); changed(); };
  if (key === 'board_id') input.onchange = () => { const m = input.value.match(UUID); if (m) { input.value = config.board_id = m[0].toLowerCase(); changed(); } };
  label.append(input); if (help) label.append(element('small', help));
  $(group).append(label);
}
function render() {
  for (const id of ['connection', 'colors', 'effects', 'boot', 'timers']) $(id).replaceChildren();
  for (const key of Object.keys(fields)) addField(key);
  $('brightness').value = config.brightness; $('brightnessValue').textContent = Math.round(config.brightness / 2.55) + '%';
  for (const [key, [name, help]] of Object.entries(colorNames)) {
    const card = element('div', '', 'colorcard');
    const swatch = button('', () => openPicker(key), 'swatch');
    swatch.id = 'swatch-' + key; swatch.setAttribute('aria-label', 'Choose ' + name + ' color'); swatch.style.backgroundColor = hex(config.colors[key]);
    card.append(swatch, element('h3', name), element('small', help), button('Test', () => test(key)));
    $('colors').append(card);
  }
  renderEffects(); updateSavebar();
}
function renderEffects() {
  $('effects').replaceChildren(...Object.entries(config.effects).map(([key, value]) => {
    const card = element('div', '', 'effect'), label = element('label', effectLabel(key)), input = element('input');
    input.value = value; input.maxLength = 200; input.spellcheck = false; input.setAttribute('list', 'effectNames');
    input.oninput = () => { config.effects[key] = input.value; changed(); };
    label.append(input); card.append(label, button('Test', () => test(key)));
    if (!(key in effectNames)) card.append(button('Remove', () => { delete config.effects[key]; renderEffects(); changed(); }, 'link'));
    return card;
  }));
}
function test(event) {
  return operation(async () => { notice((await api('preview', {config, event})).message); }, 'Testing on your board for three seconds…');
}
$('brightness').oninput = () => { config.brightness = Number($('brightness').value); $('brightnessValue').textContent = Math.round(config.brightness / 2.55) + '%'; changed(); };
$('testBoot').onclick = () => test('boot');
$('addScore').onclick = () => {
  const value = $('score').value, n = Number(value);
  if (!value || !Number.isInteger(n) || n < 0 || n > 180) return notice('Enter a score from 0 to 180.', true);
  if ('score_' + n in config.effects) return notice('This score already has an effect.', true);
  config.effects['score_' + n] = 'rainbow|d6'; $('score').value = ''; renderEffects(); changed();
};
$('fetchEffects').onclick = () => operation(async () => {
  const d = await api('effects', {config});
  $('effectNames').replaceChildren(...d.effects.map(name => { const o = element('option'); o.value = name; return o; }));
  notice('Effect names loaded: start typing in an effect field to see them.');
});
$('search').onclick = () => search($('found'), ip => { config.wled_ip = ip; $('field-wled_ip').value = ip; changed(); });
$('detect').onclick = () => operation(async () => {
  const d = await api('leds', {config});
  $('ledResult').textContent = 'Your ring has ' + d.count + ' LEDs.';
  notice('Detected ' + d.count + ' LEDs. Keep “Number of LEDs” at 0 to detect automatically.');
});

// ---------- save bar ----------
$('discard').onclick = () => { config = clone(saved); render(); notice('Changes discarded.'); };
$('apply').onclick = () => operation(async () => {
  const d = await api('apply', {config, revision});
  revision = d.revision; saved = clone(config); updateSavebar(); notice(d.message, !d.applied);
}, 'Saving and applying…');

// ---------- maintenance ----------
$('start').onclick = () => startLights();
$('stop').onclick = () => operation(async () => notice((await api('stop')).message));
$('diagnostics').onclick = () => operation(async () => { $('report').hidden = false; $('report').textContent = (await api('diagnostics')).message; notice(''); }, 'Running the system check…');
$('previous').onclick = () => operation(async () => {
  config = (await api('previous')).config; render(); notice('Previous settings loaded. Choose Save & apply to use them, or Discard.');
});
$('defaults').onclick = () => {
  const keep = {wled_ip: config.wled_ip, board_id: config.board_id, led_count: config.led_count};
  config = Object.assign(clone(defaults), keep); render();
  notice('Standard colors, effects and timing loaded; your connection is kept. Choose Save & apply to use them.');
};
$('passwordForm').onsubmit = e => { e.preventDefault();
  operation(async () => { await api('password', {old: $('oldPassword').value, new: $('newPassword').value});
    $('oldPassword').value = $('newPassword').value = ''; notice('Password changed. Other browsers are signed out.'); });
};

// ---------- color picker ----------
function toRgb(h, s, v) { s /= 100; v /= 100; const f = n => { const k = (n + h / 60) % 6; return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1)))); }; return [f(5), f(3), f(1)]; }
function toHsv(rgb) { const [r, g, b] = rgb.map(v => v / 255), max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min; let h = 0; if (d) { h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4; h = (h * 60 + 360) % 360; } return [h, max ? d / max * 100 : 0, max * 100]; }
function drawWheel() {
  const c = $('wheel'), ctx = c.getContext('2d'), img = ctx.createImageData(240, 240);
  for (let y = 0; y < 240; y++) for (let x = 0; x < 240; x++) { const dx = x - 120, dy = y - 120, r = Math.hypot(dx, dy); if (r > 118) continue; const rgb = toRgb((Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360, r / 118 * 100, hsv[2]), i = (y * 240 + x) * 4; img.data.set([...rgb, 255], i); }
  ctx.putImageData(img, 0, 0);
  const a = hsv[0] * Math.PI / 180, r = hsv[1] / 100 * 118;
  ctx.beginPath(); ctx.arc(120 + Math.cos(a) * r, 120 + Math.sin(a) * r, 6, 0, Math.PI * 2); ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.stroke();
}
function syncPicker(mark = true) {
  if (mark) { config.colors[selected] = toRgb(...hsv); changed(); } else hsv = toHsv(config.colors[selected]);
  const exact = config.colors[selected];
  $('hue').value = hsv[0]; $('saturation').value = hsv[1]; $('value').value = hsv[2]; $('hex').value = hex(exact);
  ['red', 'green', 'blue'].forEach((id, i) => { $(id).value = exact[i]; });
  $('swatch-' + selected).style.backgroundColor = hex(exact); drawWheel();
}
function openPicker(key) { selected = key; hsv = toHsv(config.colors[key]); $('pickerTitle').textContent = colorNames[key][0]; syncPicker(false); $('picker').showModal(); }
['hue', 'saturation', 'value'].forEach((id, i) => { $(id).oninput = () => { hsv[i] = Number($(id).value); syncPicker(); }; });
$('hex').onchange = () => {
  if (!/^#[\da-f]{6}$/i.test($('hex').value)) return notice('Use a hex color such as #20dc00.', true);
  config.colors[selected] = [1, 3, 5].map(i => parseInt($('hex').value.slice(i, i + 2), 16)); syncPicker(false); changed();
};
['red', 'green', 'blue'].forEach(id => { $(id).onchange = () => {
  const rgb = ['red', 'green', 'blue'].map(k => Number($(k).value));
  if (rgb.some(v => !Number.isInteger(v) || v < 0 || v > 255)) return;
  config.colors[selected] = rgb; syncPicker(false); changed();
}; });
const wheel = $('wheel');
function pick(e) { const rect = wheel.getBoundingClientRect(), x = (e.clientX - rect.left) * 240 / rect.width - 120, y = (e.clientY - rect.top) * 240 / rect.height - 120; hsv[0] = (Math.atan2(y, x) * 180 / Math.PI + 360) % 360; hsv[1] = Math.min(100, Math.hypot(x, y) / 118 * 100); syncPicker(); }
wheel.onpointerdown = e => { wheel.setPointerCapture(e.pointerId); pick(e); };
wheel.onpointermove = e => { if (wheel.hasPointerCapture(e.pointerId)) pick(e); };
wheel.onpointerup = e => { if (wheel.hasPointerCapture(e.pointerId)) wheel.releasePointerCapture(e.pointerId); };
$('testColor').onclick = () => test(selected);

window.addEventListener('beforeunload', e => { if (isDirty()) { e.preventDefault(); e.returnValue = ''; } });
start();
