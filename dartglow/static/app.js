'use strict';
const $ = id => document.getElementById(id);
const clone = v => JSON.parse(JSON.stringify(v));
const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;
const IPV4 = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/;
let config = null, saved = null, revision = '', defaults = null, platform = 'linux', busy = false, selected = null, hsv = [0, 0, 100];
let lastStatus = null, lastHeadline = null, wledEffects = null, wledPresets = null, sheet = null, device = '';
function showDevice() { document.querySelectorAll('.devicename').forEach(el => { el.textContent = device ? t('Your Autodarts computer: {name}', {name: device}) : ''; }); }

// ---------- language ----------
let lang = localStorage.getItem('dartglow-lang') || localStorage.getItem('awled-lang') || 'en';
if (!['en', 'nl', 'de'].includes(lang)) lang = 'en';
function t(text, vars) {
  let r = (lang !== 'en' && I18N[lang] && I18N[lang][text]) || text;
  for (const [k, v] of Object.entries(vars || {})) r = r.split('{' + k + '}').join(v);
  return r;
}
function serverText(message) {
  const wait = /^Too many attempts\. Try again in (\d+) seconds\.$/.exec(message || '');
  return wait ? t('Too many attempts. Try again in {n} seconds.', {n: wait[1]}) : t(message);
}
function translatePage() {
  document.documentElement.lang = lang;
  $('lang').value = lang;
  document.querySelectorAll('[data-t]').forEach(el => {
    if (!el.dataset.key) el.dataset.key = el.textContent.trim();
    el.textContent = t(el.dataset.key);
  });
  if (config) render();
  if (lastStatus) renderStatus(lastStatus);
  else if (lastHeadline) headline(...lastHeadline);
  if (sheet) renderSheet();
  showDevice();
}
$('lang').onchange = () => { lang = $('lang').value; localStorage.setItem('dartglow-lang', lang); translatePage(); };

// ---------- names ----------
const colorNames = {
  GROEN: ['My turn', 'Your normal turn'], GEEL: ['Pick up darts', 'Takeout after your turn'],
  BLAUW: ['Opponent', 'Their turn'], ORANJE: ['Offline', 'Board stopped or not connected'],
  PAARS: ['Calibration', 'Board is calibrating']};
const momentNames = {score_0: 'No score (0)', score_26: 'Score 26', score_100_139: 'Score 100–139',
  score_140_179: 'Score 140–179', score_180: '180!', high_finish: 'High finish', bust: 'Bust',
  game_won: 'Game won', match_won: 'Match won'};
function fieldName(f) {
  if (f === 'miss') return t('Miss');
  if (f === 'd25') return t('Bullseye');
  if (f === 's25') return t('Outer bull');
  return t({t: 'Triple {n}', d: 'Double {n}', s: 'Single {n}'}[f[0]], {n: f.slice(1)});
}
const isDartMoment = key => /^(field|combo)_/.test(key);
const isMarksMoment = key => /^marks_\d$/.test(key);
function momentLabel(key) {
  if (key in momentNames) return t(momentNames[key]);
  if (key.startsWith('field_')) return fieldName(key.slice(6));
  if (isMarksMoment(key)) return t('Cricket: {n} marks', {n: key.slice(6)});
  if (key.startsWith('combo_')) return t('Combination: {fields}', {fields: key.slice(6).split('_').map(fieldName).join(' · ')});
  const span = /^range_(\d+)_(\d+)$/.exec(key);
  return span ? t('Score {low}–{high}', {low: span[1], high: span[2]}) : t('Score {n}', {n: key.slice(6)});
}
// WLED effect name (as written in effect codes) -> friendly name and preview style.
const ANIMS = [['off', 'No effect', 'off'], ['solid', 'Steady', 'solid'], ['breathe', 'Breathe', 'breathe'], ['blink', 'Blink', 'blink'],
  ['strobe', 'Strobe', 'strobe'], ['heartbeat', 'Heartbeat', 'heartbeat'], ['rainbow', 'Rainbow', 'rainbow'],
  ['colorloop', 'Color cycle', 'cycle'], ['dynamic', 'Random colors', 'dynamic'], ['running', 'Running light', 'running'],
  ['chase', 'Chase', 'running'], ['scan', 'Scanner', 'scan'], ['meteor', 'Meteor', 'scan'],
  ['lighthouse', 'Lighthouse', 'scan'], ['fire flicker', 'Fire', 'fire'], ['fireworks', 'Fireworks', 'sparkle'],
  ['twinkle', 'Twinkle', 'sparkle'], ['sparkle', 'Sparkle', 'sparkle'], ['lightning', 'Lightning', 'strobe'],
  ['fade', 'Fade', 'breathe']];
const animInfo = name => ANIMS.find(a => a[0] === String(name).toLowerCase());
const animName = name => { const a = animInfo(name); return a ? t(a[1]) : name; };
// Color names for effect codes (the X11 names Darts-WLED also used) with their RGB.
const COLORS = [['red1', 'Red', '#ff0000'], ['darkorange1', 'Orange', '#ff7f00'], ['orange', 'Amber', '#ffa500'],
  ['gold1', 'Gold', '#ffd700'], ['yellow1', 'Yellow', '#ffff00'], ['green1', 'Green', '#00ff00'],
  ['springgreen1', 'Mint', '#00ff7f'], ['dodgerblue1', 'Sky blue', '#1e90ff'], ['blue', 'Blue', '#0000ff'],
  ['purple1', 'Purple', '#9b30ff'], ['magenta', 'Magenta', '#ff00ff'], ['deeppink1', 'Pink', '#ff1493'],
  ['white', 'White', '#ffffff']];
const colorHex = name => (COLORS.find(c => c[0] === name) || [])[2];

// key: [label, help, min, max, group]
const fields = {
  wled_ip: ['WLED address', 'The IP address of your light ring, e.g. 192.168.1.50', null, null, 'connection'],
  board_id: ['Board ID', 'Your Autodarts board. Pasting a link that contains it also works.', null, null, 'connection'],
  led_count: ['Number of LEDs', '0 = detect automatically', 0, 8192, 'connection'],
  boot_ready_seconds: ['Start-up animation ends after', 'Seconds of stable status', 1, 120, 'timers'],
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
function controls() { document.querySelectorAll('button, input, select').forEach(el => { el.disabled = busy; }); }
async function api(action, body = {}) {
  const r = await fetch('/api/' + action, {method: 'POST', credentials: 'same-origin',
    headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  let d = {};
  try { d = await r.json(); } catch (e) { /* keep default message */ }
  if (r.status === 401 && d.signin) show('loginView');
  if (!r.ok) throw Error(serverText(d.error || 'Something went wrong. Please try again.'));
  return d;
}
async function operation(fn, waiting) {
  if (busy) return;
  busy = true; controls();
  if (waiting) notice(t(waiting));
  try { await fn(); } catch (e) { notice(e.message, true); } finally { busy = false; controls(); }
}
function isDirty() { return config && saved && JSON.stringify(config) !== JSON.stringify(saved); }
function updateSavebar() { $('savebar').hidden = $('app').hidden || !isDirty(); }
function changed() { updateSavebar(); }

// ---------- start ----------
// The tray icon on Windows opens #signin=<one-time token>, or #pair=<code> before a password exists.
const link = new URLSearchParams(location.hash.slice(1));
if (location.hash) history.replaceState(null, '', location.pathname + location.search);
// Clicking the tray icon again while DartGlow's window is open hands it a new link: sign in with it
// unless this window is already signed in. A pairing code means the password was reset: start over.
window.addEventListener('hashchange', () => {
  if (!/^#(signin|pair)=/.test(location.hash)) return;
  const signedIn = !$('app').hidden || !$('wizard').hidden;
  if (signedIn && location.hash.startsWith('#signin=')) history.replaceState(null, '', location.pathname + location.search);
  else location.reload();
});
async function start() {
  try {
    if (link.get('signin')) {
      const token = link.get('signin'); link.delete('signin');
      try { await api('local', {token}); } catch (e) { notice(e.message, true); }
    }
    if (link.get('pair')) { $('pairCode').value = link.get('pair'); link.delete('pair'); }
    const s = await api('session');
    device = s.device || ''; showDevice();
    $('forgotWindows').hidden = s.platform !== 'windows'; $('forgotLinux').hidden = s.platform === 'windows';
    if (!s.claimed) return show('pairView');
    if (!s.authenticated) return show('loginView');
    await loadConfig();
    if (config.wled_ip && config.board_id) { show('app'); openTab('overview'); }
    else { show('wizard'); wizardStep(1); }
  } catch (e) { show('loading'); notice(t('Cannot reach your Autodarts computer. Check that it is switched on and that you use the address shown after installation.'), true); }
}
async function loadConfig() {
  const d = await api('config');
  config = d.config; saved = clone(d.config); revision = d.revision; defaults = d.defaults; platform = d.platform || 'linux';
  render();
}
$('pairForm').onsubmit = e => { e.preventDefault();
  if ($('pairPassword').value !== $('pairPassword2').value) return notice(t('The two passwords are not the same.'), true);
  operation(async () => { await api('pair', {code: $('pairCode').value, password: $('pairPassword').value}); notice(''); await start(); });
};
$('loginForm').onsubmit = e => { e.preventDefault();
  operation(async () => { await api('login', {password: $('loginPassword').value}); $('loginPassword').value = ''; notice(''); await start(); });
};
$('signout').onclick = () => {
  if (isDirty() && !confirm(t('You have unsaved changes. Sign out anyway?'))) return;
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
    notice(d.devices.length ? t('Found {n} WLED device(s). Tap yours.', {n: d.devices.length}) :
      t('No WLED found. Is it switched on? You can also type its address (shown in the WLED app).'), !d.devices.length);
  }, 'Searching your network… this takes a few seconds.');
}
$('wizSearch').onclick = () => search($('wizFound'), ip => { $('wizIp').value = ip; });
$('wizNext1').onclick = () => {
  const ip = $('wizIp').value.trim();
  if (!IPV4.test(ip)) return notice(t('Choose a found device, or type an address like 192.168.1.50.'), true);
  config.wled_ip = ip; notice(''); wizardStep(2);
  if (!config.board_id) findBoard().then(id => { if (id) { $('wizBoard').value = id; $('wizBoardFound').hidden = false; } });
};
async function findBoard() {
  try { return (await api('board')).board_id; } catch (e) { return null; }
}
$('findBoard').onclick = () => operation(async () => {
  const id = await findBoard();
  if (!id) return notice(t('No board found. Is Autodarts running on this computer? Start it and search again, or paste the Board ID from Autodarts.'), true);
  config.board_id = id; $('field-board_id').value = id; changed(); notice(t('Board found. Choose Save & apply to use it.'));
});
$('wizFindBoard').onclick = () => operation(async () => {
  const id = await findBoard();
  $('wizBoardFound').hidden = !id;
  if (!id) return notice(t('No board found. Is Autodarts running on this computer? Start it and search again, or paste the Board ID from Autodarts.'), true);
  $('wizBoard').value = id; notice('');
});
$('wizBack2').onclick = () => wizardStep(1);
$('wizNext2').onclick = () => {
  const m = $('wizBoard').value.match(UUID);
  if (!m) return notice(t('That does not look like a Board ID. It looks like 1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f.'), true);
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
  show('app'); openTab('overview'); notice(serverText(d.message), !d.applied);
});

// ---------- tabs ----------
function openTab(name) {
  document.querySelectorAll('[role=tab]').forEach(tab => tab.setAttribute('aria-selected', String(tab.dataset.tab === name)));
  document.querySelectorAll('[data-panel]').forEach(p => { p.hidden = p.dataset.panel !== name; });
  if (name === 'overview') refreshStatus();
  if (name === 'caller' && !busy) loadVoices();
}
document.querySelectorAll('[role=tab]').forEach(tab => { tab.onclick = () => openTab(tab.dataset.tab); });

// ---------- overview ----------
function headline(title, text, action, fn) {
  lastHeadline = [title, text, action, fn];
  $('headTitle').textContent = t(title); $('headText').textContent = t(text);
  $('headAction').hidden = !action; $('headAction').textContent = action ? t(action) : ''; $('headAction').onclick = fn;
}
function renderStatus(s) {
  const running = Object.values(s.services).every(Boolean) && Object.keys(s.services).length > 0;
  const checks = [
    [s.wled, 'Lights', s.wled ? s.wled.name + (s.wled.leds ? ' · ' + s.wled.leds + ' LEDs' : '') : t('Not responding at {ip}', {ip: config.wled_ip})],
    [s.configured, 'Board', t(s.configured ? 'Board ID set' : 'Board ID missing')],
    [s.autodarts, 'Autodarts on this computer', t(s.autodarts ? 'Running' : 'Not reachable')],
    [true, 'Caller', callerDetail(s)],
    ...(s.extras || []).map((x, i) => [x, t('Extra lights {n}', {n: i + 1}),
      x ? x.name + (x.leds ? ' · ' + x.leds + ' LEDs' : '') : t('Not responding at {ip}', {ip: (config.extra_wled[i] || {}).ip || ''})]),
    [running || s.waiting, 'Light services', t(running ? 'Running' : s.waiting ? 'Waiting for Autodarts' : 'Paused or stopped')],
    [s.signed_in, 'Autodarts sign-in', t(s.signed_in ? 'Signed in' : 'Not signed in yet')]];
  if (config.dart_pulse) checks.push([s.darts, 'Pulse on every dart', t(s.darts ? 'Board reports darts' : 'Not seen yet; check during a game')]);
  $('stop').hidden = !running && !s.waiting;
  $('checks').replaceChildren(...checks.map(([ok, label, detail]) => {
    const li = element('li', '', ok ? 'ok' : 'bad'); li.append(element('strong', t(label)), element('span', detail)); return li;
  }));
  if (!s.configured) headline('Finish setup', 'Your lights or board are not set yet.', 'Start setup', () => { show('wizard'); wizardStep(1); });
  else if (!s.wled) headline('Your lights are not responding', 'Check that the ring is switched on and on the same network as your Autodarts computer. If its address changed, search for it again.', 'Check connection', () => openTab('settings'));
  else if (s.waiting) headline('Waiting for Autodarts', 'Your lights and the Caller start as soon as you open Autodarts on this computer.', null);
  else if (!running) headline('Your lights are paused', 'Start them to follow your game again.', 'Start lights', () => startLights());
  else if (!s.signed_in) headline('Sign in to Autodarts', 'Open the sign-in page, then follow the Autodarts device login. Your browser may warn about the computer\'s own certificate; that is expected for this page on your network.', 'Open sign-in page', () => openCallerPage(true));
  else headline('Your board is ready', 'Your lights follow your game automatically. Change colors and effects any time.', null);
  // Start next to Check again, unless the headline already offers it.
  $('start').hidden = running || s.waiting || lastHeadline[0] === 'Your lights are paused';
  renderPulseSupport();
}
// Darts-Caller's own page (Autodarts sign-in, voices). Opened once it answers: the Caller starts it a
// few seconds after starting. While signing in, DartGlow watches for the sign-in and then shows it;
// DartGlow's window on Windows then closes the sign-in window by itself.
let signinWatch = null;
function openCallerPage(signin) {
  return operation(async () => {
    await api('caller_page');
    notice('');
    window.open(callerAddress(), '_blank', 'noopener');
    if (signin) watchSignin();
  }, "Opening the Caller's page… this can take a few seconds.");
}
function watchSignin() {
  clearInterval(signinWatch);
  const until = Date.now() + 15 * 60 * 1000;
  signinWatch = setInterval(async () => {
    if (Date.now() > until) return clearInterval(signinWatch);
    try {
      if (!(await api('signin_state')).signed_in) return;
    } catch (e) { return; }
    clearInterval(signinWatch);
    if (window.chrome && window.chrome.webview) window.chrome.webview.postMessage('signed-in');
    notice(t('Signed in to Autodarts.'));
    refreshStatus();
  }, 3000);
}
function callerDetail(s) {
  // What the Caller does with the applied settings (saved), not with unsaved changes.
  if (!s.media) return t('Downloads a voice automatically on first start');
  const voice = !saved.caller_voice ? t('A different voice each game') : s.voice_installed ?
    t('{name} every game', {name: saved.caller_voice}) : t('{name} is not installed; a different voice each game', {name: saved.caller_voice});
  return saved.caller_speakers ? voice + ' · ' + t('on this computer\'s speakers') : voice;
}
function refreshStatus() {
  if (busy) { setTimeout(refreshStatus, 300); return; }  // runs once the current action is done
  if (!lastStatus) headline('Checking your board…', '', null);
  return operation(async () => { lastStatus = await api('status'); renderStatus(lastStatus); });
}
$('refresh').onclick = refreshStatus;
function startLights() {
  return operation(async () => { notice(serverText((await api('start')).message)); }, 'Starting your lights…')
    .then(() => { if (!$('app').hidden && !document.querySelector('[data-panel=overview]').hidden) refreshStatus(); });
}

// ---------- lights ----------
function renderPulseSupport() {
  const s = lastStatus;
  $('pulseSupport').textContent = !s || s.darts === undefined ? '' :
    t(s.darts ? 'Your board reports each dart, so the pulse can work.' : 'Your board did not report single darts yet. Check again during a game.');
}
function renderPlayers() {
  $('playerColors').replaceChildren(...Object.keys(config.player_colors).map(name => {
    const row = element('div', '', 'player');
    const swatch = button('', () => openPicker('player:' + name), 'swatch');
    swatch.id = 'swatch-player:' + name; swatch.style.backgroundColor = hex(config.player_colors[name]);
    swatch.setAttribute('aria-label', t('Choose {name} color', {name}));
    row.append(swatch, element('strong', name),
      button(t('Remove'), () => { delete config.player_colors[name]; renderPlayers(); changed(); }, 'link'));
    return row;
  }));
}
$('addPlayer').onclick = () => {
  const name = $('playerName').value.trim();
  if (!name) return notice(t('Type the player name first.'), true);
  if (Object.keys(config.player_colors).some(p => p.toLowerCase() === name.toLowerCase())) return notice(t('This player already has a color.'), true);
  if (Object.keys(config.player_colors).length >= 16) return notice(t('Up to 16 player colors'), true);
  config.player_colors[name] = clone(config.colors.GROEN); $('playerName').value = '';
  renderPlayers(); changed(); openPicker('player:' + name);
};
function renderLights() {
  renderPlayers();
  $('brightness').value = config.brightness; $('brightnessValue').textContent = Math.round(config.brightness / 2.55) + '%';
  $('colors').replaceChildren(...Object.entries(colorNames).map(([key, [name, help]]) => {
    const card = element('div', '', 'colorcard');
    const swatch = button('', () => openPicker(key), 'swatch');
    swatch.id = 'swatch-' + key; swatch.setAttribute('aria-label', t('Choose {name} color', {name: t(name)})); swatch.style.backgroundColor = hex(config.colors[key]);
    card.append(swatch, element('h3', t(name)), element('small', t(help)), button(t('Test'), () => test(key)));
    return card;
  }));
  $('pulseOn').checked = config.dart_pulse; $('pulseOptions').hidden = !config.dart_pulse;
  $('pulseDepth').value = config.dart_pulse_depth; $('pulseSpeed').value = config.dart_pulse_ms;
  renderPulseSupport();
}
$('brightness').oninput = () => { config.brightness = Number($('brightness').value); $('brightnessValue').textContent = Math.round(config.brightness / 2.55) + '%'; changed(); };
$('pulseOn').onchange = () => { config.dart_pulse = $('pulseOn').checked; $('pulseOptions').hidden = !config.dart_pulse; changed(); };
$('pulseDepth').oninput = () => { config.dart_pulse_depth = Number($('pulseDepth').value); changed(); };
$('pulseSpeed').oninput = () => { config.dart_pulse_ms = Number($('pulseSpeed').value); changed(); };
$('testPulse').onclick = () => operation(async () => { notice(serverText((await api('preview', {config, event: 'dart_pulse'})).message)); }, 'Watch your ring: three dart pulses…');
function test(event) {
  return operation(async () => { notice(serverText((await api('preview', {config, event})).message)); }, 'Testing on your board for three seconds…');
}

// ---------- effects: parse and build effect codes ----------
function parseCode(code) {
  const parts = String(code).split('|').map(s => s.trim());
  const name = parts.shift().toLowerCase();
  if (name === 'ps') {  // a WLED preset or playlist: ps|ID with an optional length
    if (!/^\d{1,3}$/.test(parts[0] || '')) return null;
    const r = {name, preset: Number(parts[0]), colors: [], s: null, i: null, p: null, d: null, extra: []};
    for (const part of parts.slice(1)) {
      const m = /^d?:?(\d{1,3})$/i.exec(part);
      if (!m) return null;
      r.d = Number(m[1]);
    }
    return r;
  }
  if (!name || name === 'x') return null;
  if (name === 'off') return {name, colors: [], s: null, i: null, p: null, d: null, extra: []};
  const r = {name, colors: [], s: null, i: null, p: null, d: null, extra: []};
  for (const part of parts) {
    const m = /^([sipd]):?(\d{1,3})$/i.exec(part);
    if (colorHex(part.toLowerCase())) r.colors.push(part.toLowerCase());
    else if (m) r[m[1].toLowerCase()] = Number(m[2]);
    else r.extra.push(part);
  }
  return r;
}
function buildCode(r) {
  if (r.name === 'off') return 'off';
  if (r.name === 'ps') return 'ps|' + r.preset + (r.d !== null ? '|d' + r.d : '');
  const out = [r.name, ...r.colors];
  for (const k of ['s', 'i', 'p', 'd']) if (r[k] !== null) out.push(k + r[k]);
  return [...out, ...r.extra].join('|');
}
function presetName(id) {
  const p = (wledPresets || []).find(x => x.id === id);
  return p ? t('WLED preset: {name}', {name: p.name}) : t('WLED preset {n}', {n: id});
}
const speedFactor = s => s === null || s === undefined ? 1 : s < 100 ? 0.55 : s > 170 ? 1.8 : 1;
function preview(name, colors, s) { return ledRing(name, colors.map(colorHex), speedFactor(s)); }
function momentRow(key, code, open) {
  const row = button('', open, 'moment');
  const r = parseCode(code), boot = key === 'boot';
  const name = r ? r.name : code;
  const detail = !r ? t('Advanced effect') : r.name === 'off' ? t('No effect') :
    r.name === 'ps' ? [presetName(r.preset), ...(r.d !== null ? [r.d + ' s'] : [])].join(' · ') :
    [animName(r.name), ...r.colors.map(c => t((COLORS.find(x => x[0] === c) || [])[1]))]
      .concat(r.d !== null ? [r.d + ' s'] : []).join(' · ');
  const text = element('span', '', 'mtext');
  text.append(element('strong', boot ? t('Start-up animation') : momentLabel(key)), element('small', detail));
  const ring = boot ? ledRing(name, [hex(config.boot_color)], speedFactor(config.boot_speed)) : preview(name, r ? r.colors : [], r && r.s);
  row.append(ring, text, element('span', '›', 'chev'));
  if (r && r.name === 'off') row.classList.add('muted');
  row.setAttribute('aria-label', (boot ? t('Start-up animation') : momentLabel(key)) + ': ' + detail);
  return row;
}
// The extra controllers that play their own effect for a moment instead of the main one.
const ownElsewhere = key => config.extra_wled.filter(x => x.effects && key in x.own).map(x => x.ip);
function renderEffects() {
  const durations = [[2, '2 s'], [3, '3 s'], [5, '5 s'], [8, '8 s']];
  if (!durations.some(([v]) => v === config.effect_duration)) durations.push([config.effect_duration, config.effect_duration + ' s']);
  segmented($('defaultDuration'), durations, config.effect_duration, v => { config.effect_duration = v; changed(); renderEffects(); });
  const entries = Object.entries(config.effects);
  const row = ([key, code]) => {
    const r = momentRow(key, code, () => openSheet(key));
    if (ownElsewhere(key).length) r.querySelector('.mtext').append(element('span', t('Own effect on other lights'), 'tag'));
    return r;
  };
  $('effects').replaceChildren(...entries.filter(([key]) => !isDartMoment(key) && !isMarksMoment(key)).map(row));
  $('cricketMoments').replaceChildren(...entries.filter(([key]) => isMarksMoment(key)).sort().reverse().map(row));
  $('fieldMoments').replaceChildren(...entries.filter(([key]) => isDartMoment(key)).map(row));
  for (const id of ['fieldPick', 'comboA', 'comboB', 'comboC']) fillFieldSelect($(id));
  $('bootMoment').replaceChildren(momentRow('boot', config.boot_effect, () => openSheet('boot')));
}
$('addScore').onclick = () => {
  const value = $('score').value, n = Number(value);
  if (!value || !Number.isInteger(n) || n < 0 || n > 180) return notice(t('Enter a score from 0 to 180.'), true);
  if ('score_' + n in config.effects) return notice(t('This score already has an effect.'), true);
  config.effects['score_' + n] = 'rainbow|d6'; $('score').value = ''; renderEffects(); changed(); openSheet('score_' + n);
};
function fillFieldSelect(select) {
  const keep = select.value || 't20';
  const group = (label, fields) => { const g = element('optgroup'); g.label = label;
    g.append(...fields.map(f => { const o = element('option', fieldName(f)); o.value = f; return o; })); return g; };
  const nums = Array.from({length: 20}, (_, i) => 20 - i);
  select.replaceChildren(group(t('Triples'), nums.map(n => 't' + n)), group(t('Doubles'), nums.map(n => 'd' + n)),
    group(t('Singles'), nums.map(n => 's' + n)), group(t('Bull'), ['d25', 's25']), group(t('Miss'), ['miss']));
  select.value = keep;
}
$('addMarks').onclick = () => {
  const key = 'marks_' + $('marksPick').value;
  if (key in config.effects) return notice(t('This number of marks already has an effect.'), true);
  config.effects[key] = 'rainbow|d3'; renderEffects(); changed(); openSheet(key);
};
$('addField').onclick = () => {
  const key = 'field_' + $('fieldPick').value;
  if (key in config.effects) return notice(t('This field already has an effect.'), true);
  config.effects[key] = 'solid|gold1|d1'; renderEffects(); changed(); openSheet(key);
};
$('addCombo').onclick = () => {
  const key = 'combo_' + ['comboA', 'comboB', 'comboC'].map(id => $(id).value).sort().join('_');
  if (key in config.effects) return notice(t('This combination already has an effect.'), true);
  config.effects[key] = 'rainbow|d3'; renderEffects(); changed(); openSheet(key);
};
$('addRange').onclick = () => {
  const low = Number($('rangeLow').value), high = Number($('rangeHigh').value);
  const ok = v => $(v).value !== '' && Number.isInteger(Number($(v).value)) && Number($(v).value) >= 0 && Number($(v).value) <= 180;
  if (!ok('rangeLow') || !ok('rangeHigh') || low > high) return notice(t('Enter two scores from 0 to 180, the first not higher than the second.'), true);
  const key = 'range_' + low + '_' + high;
  if (key in config.effects || (low === 100 && high === 139) || (low === 140 && high === 179)) return notice(t('This range already has an effect.'), true);
  config.effects[key] = 'running|blue'; $('rangeLow').value = $('rangeHigh').value = ''; renderEffects(); changed(); openSheet(key);
};

// ---------- effect sheet ----------
// sheet.extra: the index of an extra WLED controller whose own effect is edited, otherwise undefined.
const sheetOwn = () => sheet.extra === undefined ? null : config.extra_wled[sheet.extra].own;
function sheetCode() { return sheet.key === 'boot' ? config.boot_effect : sheetOwn() ? sheetOwn()[sheet.key] : config.effects[sheet.key]; }
function setSheetCode(code) {
  if (sheet.key === 'boot') config.boot_effect = code; else if (sheetOwn()) sheetOwn()[sheet.key] = code; else config.effects[sheet.key] = code;
  changed(); renderEffects(); renderExtras(); renderSheet();
}
function update(fn) { const r = parseCode(sheetCode()); if (!r) return; fn(r); setSheetCode(buildCode(r)); }
function segmented(target, options, current, choose) {
  target.replaceChildren(...options.map(([value, label]) => {
    const b = button(label, () => choose(value));
    b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', String(value === current));
    return b;
  }));
}
function chips(target, current, allowNone, choose) {
  const items = [[null, t(allowNone ? 'None' : 'Automatic'), null], ...COLORS.map(([n, label, h]) => [n, t(label), h])];
  target.replaceChildren(...items.map(([name, label, h]) => {
    const b = button('', () => choose(name), 'chip');
    b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', String(name === current)); b.setAttribute('aria-label', label); b.title = label;
    if (h) b.style.setProperty('--chip', h); else b.textContent = label;
    return b;
  }));
}
function renderSheet() {
  const boot = sheet.key === 'boot', own = !!sheetOwn(), code = sheetCode(), r = parseCode(code);
  $('sheetTitle').textContent = boot ? t('Start-up animation') : momentLabel(sheet.key) + (own ? ' · ' + config.extra_wled[sheet.extra].ip : '');
  $('sheetSimple').hidden = !r;
  $('sheetAdvancedNote').hidden = !!r && !r.extra.length;
  if (!r) $('codeBox').open = true;
  $('codeInput').value = code;
  $('sheetRemove').hidden = boot || own || sheet.key in momentNames;
  $('sheetFollow').hidden = !own;
  const elsewhere = boot || own ? [] : ownElsewhere(sheet.key);
  $('sheetOwnNote').hidden = !elsewhere.length;
  $('sheetOwnNote').textContent = elsewhere.length ? t('{ip} plays its own effect for this moment. Change that under Settings → More lights.', {ip: elsewhere.join(', ')}) : '';
  if (!r) return;
  const available = name => name === 'off' || !wledEffects || wledEffects.some(n => n.toLowerCase() === name);
  const offered = ([name]) => available(name) && (boot ? name !== 'off' : name !== 'lighthouse');
  $('animGrid').replaceChildren(...ANIMS.filter(offered).map(([name, label]) => {
    const pick = name === 'off' ? () => setSheetCode('off') : () => update(x => { x.name = name; });
    const b = button('', pick, 'anim');
    b.setAttribute('aria-pressed', String(r.name === name));
    b.append(boot ? ledRing(name, [hex(config.boot_color)], speedFactor(config.boot_speed)) : preview(name, r.name === 'off' ? [] : r.colors, r.s), element('span', t(label)));
    return b;
  }));
  const off = r.name === 'off';
  $('finishWrap').hidden = sheet.key !== 'high_finish' || off || own;  // one setting for every controller
  $('finishMin').value = config.high_finish_min; $('finishValue').textContent = config.high_finish_min;
  $('intensityWrap').hidden = !boot; $('bootColorWrap').hidden = !boot;
  $('swatch-boot').style.backgroundColor = hex(config.boot_color);
  $('sheetTest').hidden = off;
  const preset = r.name === 'ps';
  const presets = boot || own ? [] : (wledPresets || []);  // the main controller's presets
  $('presetWrap').hidden = !presets.length;
  $('presetList').replaceChildren(...presets.map(p => {
    const b = button('', () => update(x => { Object.assign(x, {name: 'ps', preset: p.id, colors: [], s: null, i: null, p: null, extra: []}); }), 'device');
    b.setAttribute('aria-pressed', String(preset && r.preset === p.id));
    b.append(element('strong', p.name), element('small', p.playlist ? t('Playlist') : t('Preset') + ' ' + p.id));
    return b;
  }));
  const others = (wledEffects || []).filter(n => !animInfo(n) && !n.startsWith('RSVD') && n !== '-');
  $('otherWrap').hidden = !others.length && (animInfo(r.name) || preset);
  const select = $('otherAnim');
  select.replaceChildren(element('option', t('Choose…')), ...others.map(n => { const o = element('option', n); o.value = n.toLowerCase(); return o; }));
  select.options[0].value = '';
  if (!animInfo(r.name) && !preset) {
    if (![...select.options].some(o => o.value === r.name)) { const o = element('option', r.name); o.value = r.name; select.append(o); }
    select.value = r.name;
  }
  $('colorWrap').hidden = boot || off || preset; $('durationWrap').hidden = boot || off; $('speedWrap').hidden = off || preset;
  if (off) return;
  if (boot) {
    const sp = config.boot_speed, ix = config.boot_intensity;
    segmented($('speedSeg'), [[80, t('Slow')], [150, t('Normal')], [220, t('Fast')]], sp < 115 ? 80 : sp > 185 ? 220 : 150,
      v => { config.boot_speed = v; changed(); renderEffects(); renderSheet(); });
    segmented($('intensitySeg'), [[64, t('Low')], [128, t('Medium')], [220, t('High')]], ix < 96 ? 64 : ix > 175 ? 220 : 128,
      v => { config.boot_intensity = v; changed(); renderSheet(); });
    return;
  }
  if (!preset) {
    chips($('color1'), r.colors[0] || null, false, n => update(x => { x.colors = n ? [n, ...x.colors.slice(1)] : []; }));
    $('color2Wrap').hidden = !r.colors[0];
    chips($('color2'), r.colors[1] || null, true, n => update(x => { x.colors = n ? [x.colors[0], n] : x.colors.slice(0, 1); }));
    const s = r.s === null ? null : r.s < 100 ? 60 : r.s > 170 ? 200 : 128;
    segmented($('speedSeg'), [[60, t('Slow')], [null, t('Normal')], [200, t('Fast')]], s, v => update(x => { x.s = v; }));
  }
  const durations = [[null, t('Standard')], [2, '2 s'], [3, '3 s'], [5, '5 s'], [8, '8 s']];
  if (r.d !== null && !durations.some(([v]) => v === r.d)) durations.push([r.d, r.d + ' s']);
  segmented($('durationSeg'), durations, r.d, v => update(x => { x.d = v; }));
}
async function openSheet(key, extra) {
  sheet = {key, extra}; renderSheet(); $('codeBox').open = !parseCode(sheetCode()); $('effectSheet').showModal();
  if (!wledEffects && config.wled_ip) {
    try { const d = await api('effects', {config}); wledEffects = d.effects; if (sheet) renderSheet(); } catch (e) { /* suggestions are optional */ }
  }
  if (!wledPresets && config.wled_ip && key !== 'boot') {
    try { wledPresets = (await api('presets', {config})).presets; } catch (e) { wledPresets = []; }
    if (sheet) renderSheet();
    renderEffects();
  }
}
$('otherAnim').onchange = () => { if ($('otherAnim').value) update(x => { x.name = $('otherAnim').value; }); };
$('codeInput').onchange = () => {
  const code = $('codeInput').value.trim();
  if (!code) return notice(t('The effect code cannot be empty.'), true);
  setSheetCode(code);
};
$('sheetTest').onclick = () => test(sheet.key);
$('sheetDone').onclick = () => $('effectSheet').close();
$('finishMin').oninput = () => { config.high_finish_min = Number($('finishMin').value); $('finishValue').textContent = config.high_finish_min; changed(); };
$('sheetRemove').onclick = () => {
  delete config.effects[sheet.key];
  for (const extra of config.extra_wled) delete extra.own[sheet.key];
  changed(); renderEffects(); renderExtras(); $('effectSheet').close();
};
$('sheetFollow').onclick = () => { delete sheetOwn()[sheet.key]; changed(); renderExtras(); $('effectSheet').close(); };
$('effectSheet').addEventListener('close', () => { sheet = null; });

// ---------- settings ----------
function addField(key) {
  const [name, help, min, max, group] = fields[key];
  const label = element('label'), input = element('input');
  label.append(element('span', t(name)));
  input.id = 'field-' + key; input.value = config[key];
  input.type = typeof config[key] === 'number' ? 'number' : 'text';
  if (min !== null) { input.min = min; input.max = max; input.step = 1; input.inputMode = 'numeric'; }
  if (key === 'wled_ip') input.inputMode = 'decimal';
  input.spellcheck = false;
  input.oninput = () => { config[key] = input.type === 'number' ? Number(input.value) : input.value.trim(); changed(); };
  if (key === 'board_id') input.onchange = () => { const m = input.value.match(UUID); if (m) { input.value = config.board_id = m[0].toLowerCase(); changed(); } };
  label.append(input); if (help) label.append(element('small', t(help)));
  $(group).append(label);
}
function renderExtras() {
  $('extras').replaceChildren(...config.extra_wled.map((extra, i) => {
    const row = element('div', '', 'player extra');
    const count = element('input'); count.type = 'number'; count.min = 0; count.max = 8192; count.step = 1;
    count.inputMode = 'numeric'; count.value = extra.led_count;
    count.oninput = () => { extra.led_count = Number(count.value); changed(); };
    const countLabel = element('label'); countLabel.append(element('span', t('LEDs (0 = detect)')), count);
    const role = element('select'); role.setAttribute('aria-label', t('What it shows'));
    for (const [value, text] of [['status', 'Status colors only'], ['effects', 'Status colors and effects']]) {
      const option = element('option', t(text)); option.value = value; role.append(option);
    }
    role.value = extra.effects ? 'effects' : 'status';
    role.onchange = () => { extra.effects = role.value === 'effects'; renderExtras(); changed(); };
    row.append(element('strong', extra.ip), countLabel, role,
      button(t('Remove'), () => { config.extra_wled.splice(i, 1); renderExtras(); changed(); }, 'link'));
    return extra.effects ? [row, ownEffects(extra, i)] : [row];
  }).flat());
}
function ownEffects(extra, i) {
  const block = element('div', '', 'extraown');
  block.append(element('p', t('Plays the same effects as your main lights, except the moments you give their own effect here.'), 'hint'));
  const list = element('div', '', 'moments');
  list.append(...Object.entries(extra.own).map(([key, code]) => momentRow(key, code, () => openSheet(key, i))));
  block.append(list);
  const free = Object.keys(config.effects).filter(key => !(key in extra.own));
  if (free.length) {
    const pick = element('select');
    pick.append(...free.map(key => { const o = element('option', momentLabel(key)); o.value = key; return o; }));
    const label = element('label'); label.append(element('span', t('Own effect for')), pick);
    const add = element('div', '', 'add');
    add.append(label, button(t('Add'), () => {
      const key = pick.value, main = config.effects[key];
      extra.own[key] = main.trim().toLowerCase() === 'off' ? 'rainbow|d3' : main;  // start from the main effect
      renderExtras(); changed(); openSheet(key, i);
    }));
    block.append(add);
  }
  return block;
}
function addExtra(ip) {
  ip = ip.trim();
  if (!IPV4.test(ip)) return notice(t('Choose a found device, or type an address like 192.168.1.50.'), true);
  if (ip === config.wled_ip || config.extra_wled.some(x => x.ip === ip)) return notice(t('This WLED controller is already in the list'), true);
  if (config.extra_wled.length >= 3) return notice(t('Up to 3 extra WLED controllers'), true);
  config.extra_wled.push({ip, led_count: 0, effects: true, own: {}});
  $('extraIp').value = ''; $('extraFound').replaceChildren(); notice('');
  renderExtras(); changed();
}
$('addExtra').onclick = () => addExtra($('extraIp').value);
$('searchExtra').onclick = () => search($('extraFound'), ip => { $('extraIp').value = ip; });
$('callerSpeakers').onchange = () => { config.caller_speakers = $('callerSpeakers').checked; renderOutputs(); renderCalls(); changed(); };
$('followAutodarts').onchange = () => { config.follow_autodarts = $('followAutodarts').checked; changed(); };
function render() {
  $('callerSpeakers').checked = config.caller_speakers;
  $('followAutodarts').checked = config.follow_autodarts;
  $('followCard').hidden = platform !== 'windows';
  renderVoiceChoice(); renderOutputs(); renderCalls();
  for (const id of ['connection', 'timers']) $(id).replaceChildren();
  for (const key of Object.keys(fields)) addField(key);
  renderLights(); renderEffects(); renderExtras(); updateSavebar();
}
$('search').onclick = () => search($('found'), ip => { config.wled_ip = ip; $('field-wled_ip').value = ip; changed(); });
$('detect').onclick = () => operation(async () => {
  const d = await api('leds', {config});
  $('ledResult').textContent = t('Your ring has {n} LEDs.', {n: d.count});
  notice(t('Detected {n} LEDs. Keep “Number of LEDs” at 0 to detect automatically.', {n: d.count}));
});

// ---------- save bar ----------
$('discard').onclick = () => { config = clone(saved); render(); notice(t('Changes discarded.')); };
$('apply').onclick = () => operation(async () => {
  const d = await api('apply', {config, revision});
  revision = d.revision; saved = clone(config); updateSavebar(); notice(serverText(d.message), !d.applied);
}, 'Saving and applying…');

// ---------- maintenance ----------
$('start').onclick = () => startLights();
$('stop').onclick = () => operation(async () => notice(serverText((await api('stop')).message))).then(refreshStatus);
$('diagnostics').onclick = () => operation(async () => { $('report').hidden = false; $('report').textContent = (await api('diagnostics')).message; notice(''); }, 'Running the system check…');
$('previous').onclick = () => operation(async () => {
  config = (await api('previous')).config; render(); notice(t('Previous settings loaded. Choose Save & apply to use them, or Discard.'));
});
$('defaults').onclick = () => {
  const keep = {wled_ip: config.wled_ip, board_id: config.board_id, led_count: config.led_count,
                player_colors: config.player_colors, extra_wled: config.extra_wled};
  config = Object.assign(clone(defaults), keep);
  for (const extra of config.extra_wled)  // own effects for moments that are gone now
    for (const key of Object.keys(extra.own)) if (!(key in config.effects)) delete extra.own[key];
  render();
  notice(t('Standard colors, effects and timing loaded; your connection is kept. Choose Save & apply to use them.'));
};
$('passwordForm').onsubmit = e => { e.preventDefault();
  operation(async () => { await api('password', {old: $('oldPassword').value, new: $('newPassword').value});
    $('oldPassword').value = $('newPassword').value = ''; notice(t('Password changed. Other browsers are signed out.')); });
};

// ---------- caller voices ----------
function renderVoices(d) {
  $('voices').replaceChildren(...(d.voices.length ? d.voices.map(v => {
    const row = element('div', '', 'player');
    const name = element('strong', v.name);
    if (v.name === saved.caller_voice) name.append(' ', element('span', t('Every game'), 'tag'));
    row.append(name, element('small', t('{n} sounds · {mb} MB', {n: v.sounds, mb: v.megabytes})),
      button(t('Remove'), () => {
        if (!confirm(t('Remove the voice {name}? Its sound files are deleted from your Autodarts computer.', {name: v.name}))) return;
        operation(async () => { notice(serverText((await api('voice_remove', {name: v.name})).message)); await loadVoices(true); });
      }, 'link'));
    return row;
  }) : [element('p', t('No voice yet. The Caller downloads an English voice when your lights start.'), 'hint')]));
  if (!$('voiceLanguage').options.length) {
    $('voiceLanguage').replaceChildren(...Object.entries(d.languages).map(([code, name]) => {
      const option = element('option', t(name)); option.value = code; return option;
    }));
    $('voiceLanguage').value = '1';
  }
  installedVoices = d.voices.map(v => v.name);
  outputs = d.outputs || [];
  renderVoiceChoice(); renderOutputs();
}
let installedVoices = [], outputs = [];
function renderOutputs() {
  const list = outputs.map(o => [o.id, o.name]);
  if (config.caller_output && !outputs.some(o => o.id === config.caller_output))
    list.push([config.caller_output, t('{name} (not connected)', {name: config.caller_output})]);
  $('callerOutput').replaceChildren(element('option', t('Standard output')), ...list.map(([id, name]) => {
    const option = element('option', name); option.value = id; return option;
  }));
  $('callerOutput').options[0].value = '';
  $('callerOutput').value = config.caller_output;
  // Only for the computer's own speakers, and only on Linux: Windows plays on its standard output.
  $('callerOutputRow').hidden = !config.caller_speakers || platform === 'windows';
}
$('callerOutput').onchange = () => { config.caller_output = $('callerOutput').value; changed(); };
function renderVoiceChoice() {
  const names = [...installedVoices];
  if (config.caller_voice && !names.includes(config.caller_voice)) names.push(config.caller_voice);
  $('callerVoice').replaceChildren(element('option', t('A different voice each game')), ...names.map(n => {
    const option = element('option', installedVoices.includes(n) ? n : t('{name} (not installed)', {name: n}));
    option.value = n; return option;
  }));
  $('callerVoice').options[0].value = '';
  $('callerVoice').value = config.caller_voice;
}
$('callerVoice').onchange = () => { config.caller_voice = $('callerVoice').value; changed(); renderCalls(); };
// ---------- what the Caller says (caller_calls) ----------
// Darts-Caller's start options with names that say what they do; the server turns them into its
// arguments (runtime.calls_arguments). English strings are the translation keys.
const CALLS = [
  {group: 'Every dart'},
  {key: 'every_dart', label: 'Call each dart', hint: 'Said right after every dart, on top of the usual calls.',
   options: [['off', 'Off'], ['score', 'Its points, for example "sixty"'], ['field', 'Its field, for example "triple twenty"'], ['effect', 'A sound effect']]},
  {key: 'turn_total', label: 'Also call the turn total', hint: 'After the third dart: the score of the whole turn.', show: c => c.every_dart !== 'off'},
  {group: 'Players'},
  {key: 'names', label: 'Say player names', hint: 'Key moments: when a player needs a checkout, and at the start and end of a leg or set.',
   options: [['off', 'Never'], ['events', 'At key moments'], ['turns', 'At key moments and every change of player']]},
  {key: 'bots', label: 'Call a bot opponent', hint: 'Also calls the throws of a bot you play against.'},
  {group: 'Checkouts'},
  {key: 'checkout', label: 'Announce a possible checkout', hint: 'From 170 down, for example "you require 40".',
   options: [[0, 'Off'], [1, 'Once per turn'], [2, 'Twice per turn'], [3, 'Three times per turn']]},
  {key: 'checkout_me_only', label: 'Only for me', hint: 'Announces checkouts only for the player on this board, not for opponents. Needs your board to be online in Autodarts.', show: c => c.checkout > 0},
  {group: 'Crowd sounds'},
  {key: 'ambient', label: 'Crowd and ambient sounds', hint: 'Cheers and other sounds after a call, if the voice has them. 0% is off.', range: [0, 100, 10]},
  {key: 'ambient_after', label: 'Wait until the call has finished', hint: 'Plays the crowd sounds after the call instead of at the same time.', show: c => c.ambient > 0},
  {group: 'Special'},
  {key: 'stage', label: 'Stage announcer (experimental)', hint: 'More lifelike announcements, as on stage, with player names at leg and set changes. Still being tested by Darts-Caller.'},
  {key: 'blind', label: 'Support for blind players', hint: 'Announces the target at the start of a turn and where every dart landed. Replaces the usual calls.'}];
const RANDOM_VOICE = [
  {key: 'random_per', label: 'Change the voice', options: [['match', 'Every match'], ['leg', 'Every leg']]},
  {key: 'random_language', label: 'Language of the voices', options: [['any', 'Any language'], ['en', 'English'], ['fr', 'French'], ['ru', 'Russian'], ['de', 'German'], ['es', 'Spanish'], ['nl', 'Dutch']]},
  {key: 'random_gender', label: 'Female or male voices', options: [['any', 'Both'], ['female', 'Female only'], ['male', 'Male only']]}];
const CALLER_VOLUME = {key: 'volume', label: 'Volume on this computer', hint: 'How loud the caller plays on these speakers, compared with the computer\'s own volume.', range: [10, 100, 5]};
function callControl(spec) {
  const calls = config.caller_calls, value = calls[spec.key];
  const set = v => { calls[spec.key] = v; changed(); };
  if (spec.options) {
    const label = element('label'), select = element('select');
    for (const [v, text] of spec.options) { const o = element('option', t(text)); o.value = String(v); select.append(o); }
    select.value = String(value);
    select.onchange = () => { set(typeof value === 'number' ? Number(select.value) : select.value); renderCalls(); };
    label.append(element('span', t(spec.label)), select);
    if (spec.hint) label.append(element('small', t(spec.hint)));
    return label;
  }
  if (spec.range) {
    const label = element('label'), row = element('span', '', 'inline'), input = element('input'), out = element('output');
    input.type = 'range'; [input.min, input.max, input.step] = spec.range.map(String); input.value = String(value);
    out.textContent = value + '%';
    input.oninput = () => { out.textContent = input.value + '%'; set(Number(input.value)); };
    input.onchange = () => renderCalls();
    row.append(input, out);
    label.append(element('span', t(spec.label)), row);
    if (spec.hint) label.append(element('small', t(spec.hint)));
    return label;
  }
  const row = element('div', '', 'switchrow'), text = element('div'), sw = element('label', '', 'switch'), input = element('input');
  text.append(element('strong', t(spec.label)), element('small', t(spec.hint)));
  input.type = 'checkbox'; input.setAttribute('role', 'switch'); input.checked = value;
  input.onchange = () => { set(input.checked); renderCalls(); };
  sw.append(input, element('span', '', 'slider'), element('span', t(spec.label), 'sr'));
  row.append(text, sw);
  return row;
}
function renderCalls() {
  const calls = config.caller_calls;
  $('callerCalls').replaceChildren(...CALLS.filter(s => !s.show || s.show(calls))
    .map(s => s.group ? element('h3', t(s.group)) : callControl(s)));
  // The random-voice choices only matter without one chosen voice.
  $('randomVoice').replaceChildren(...(config.caller_voice ? [] : RANDOM_VOICE.map(callControl)));
  $('callerVolume').replaceChildren(...(config.caller_speakers ? [callControl(CALLER_VOLUME)] : []));
}

async function loadVoices(inside) {
  const load = async () => renderVoices(await api('voices'));
  return inside ? load() : operation(load);
}
$('chooseVoice').onclick = () => openCallerPage(false);
// The web caller inside DartGlow: Darts-Caller's own page in a frame, made only when asked for (it
// plays sound) and removed again on close, so it stops. It keeps playing on the other tabs.
function callerAddress() { return 'https://' + location.hostname + ':8079'; }  // hostname keeps IPv6 brackets
$('webCallerOpen').onclick = () => operation(async () => {
  await api('caller_page');
  notice('');
  const frame = element('iframe');
  frame.title = t('Web caller'); frame.allow = 'autoplay'; frame.src = callerAddress();
  $('webCallerFrame').replaceChildren(frame);
  $('webCallerBox').hidden = false; $('webCallerOpen').hidden = true; $('webCallerClose').hidden = false;
}, "Opening the Caller's page… this can take a few seconds.");
$('webCallerClose').onclick = () => {
  $('webCallerFrame').replaceChildren();
  $('webCallerBox').hidden = true; $('webCallerOpen').hidden = false; $('webCallerClose').hidden = true;
};
$('webCallerOutside').onclick = () => window.open(callerAddress(), '_blank', 'noopener');
$('downloadVoices').onclick = () => operation(async () => {
  const d = await api('voice_download', {count: Number($('voiceCount').value), language: Number($('voiceLanguage').value)});
  notice(serverText(d.message));
});
$('uploadVoice').onclick = () => {
  const file = $('voiceFile').files[0];
  if (!file) return notice(t('Choose a .zip file first.'), true);
  operation(async () => {
    const r = await fetch('/api/voice_upload', {method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/zip', 'X-Filename': encodeURIComponent(file.name)}, body: file});
    let d = {};
    try { d = await r.json(); } catch (e) { /* keep default message */ }
    if (r.status === 401 && d.signin) show('loginView');
    if (!r.ok) throw Error(serverText(d.error || 'Something went wrong. Please try again.'));
    $('voiceFile').value = '';
    notice(serverText(d.message));
    await loadVoices(true);
  }, 'Uploading your voice pack…');
};

// ---------- updates ----------
function showUpdate(d) {
  $('updateStatus').hidden = false;
  $('updateStatus').textContent = d.blocked ? t('The downloaded DartGlow files were changed by hand, so updating here is not possible.')
    : d.available ? t('{n} update(s) available:', {n: d.available}) : t('DartGlow is up to date.');
  $('updateChanges').hidden = !d.available;
  $('updateChanges').replaceChildren(...(d.changes || []).map(c => element('li', c)));
  $('installUpdate').hidden = !d.available || d.blocked;
  $('rollbackWrap').hidden = !d.can_roll_back;
}
$('checkUpdates').onclick = () => operation(async () => { showUpdate(await api('updates')); notice(''); }, 'Checking for updates…');
async function watchJob() {
  // The web app restarts during an update or rollback; failed requests just mean "still busy".
  for (let i = 0; i < 300; i++) {
    await new Promise(r => setTimeout(r, 2000));
    try {
      const s = await api('update_status');
      $('updateStatus').hidden = false;
      $('updateStatus').textContent = s.last ? t('Working: {step}', {step: s.last}) : t('Working…');
      if (s.done && !s.running) {
        if (s.ok) { notice(t('Done. The page reloads now.')); setTimeout(() => location.reload(), 1500); }
        else notice(t('It did not finish. The version you had keeps running. Last message: {step}', {step: s.last}), true);
        return;
      }
    } catch (e) { /* restarting */ }
  }
}
function startJob(action) {
  if (isDirty()) return notice(t('Save or discard your changes first.'), true);
  $('installUpdate').hidden = true;
  return operation(async () => { notice(serverText((await api(action)).message)); }).then(watchJob);
}
$('installUpdate').onclick = () => startJob('update');
$('rollback').onclick = () => { if (confirm(t('Go back to the previous version of DartGlow?'))) startJob('rollback'); };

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
const playerOf = key => key.startsWith('player:') ? key.slice(7) : null;
const getColor = key => key === 'boot' ? config.boot_color : playerOf(key) !== null ? config.player_colors[playerOf(key)] : config.colors[key];
function setColor(key, rgb) {
  if (key === 'boot') config.boot_color = rgb;
  else if (playerOf(key) !== null) config.player_colors[playerOf(key)] = rgb;
  else config.colors[key] = rgb;
}
function syncPicker(mark = true) {
  if (mark) { setColor(selected, toRgb(...hsv)); changed(); } else hsv = toHsv(getColor(selected));
  const exact = getColor(selected);
  $('hue').value = hsv[0]; $('saturation').value = hsv[1]; $('value').value = hsv[2]; $('hex').value = hex(exact);
  ['red', 'green', 'blue'].forEach((id, i) => { $(id).value = exact[i]; });
  $('swatch-' + selected).style.backgroundColor = hex(exact); drawWheel();
}
function openPicker(key) {
  selected = key; hsv = toHsv(getColor(key));
  $('pickerTitle').textContent = key === 'boot' ? t('Start-up animation') : playerOf(key) !== null ? t('My turn: {name}', {name: playerOf(key)}) : t(colorNames[key][0]);
  syncPicker(false); $('picker').showModal();
}
$('swatch-boot').onclick = () => openPicker('boot');
$('picker').addEventListener('close', () => { if (selected === 'boot') { renderEffects(); if (sheet) renderSheet(); } });
['hue', 'saturation', 'value'].forEach((id, i) => { $(id).oninput = () => { hsv[i] = Number($(id).value); syncPicker(); }; });
$('hex').onchange = () => {
  if (!/^#[\da-f]{6}$/i.test($('hex').value)) return notice(t('Use a hex color such as #20dc00.'), true);
  setColor(selected, [1, 3, 5].map(i => parseInt($('hex').value.slice(i, i + 2), 16))); syncPicker(false); changed();
};
['red', 'green', 'blue'].forEach(id => { $(id).onchange = () => {
  const rgb = ['red', 'green', 'blue'].map(k => Number($(k).value));
  if (rgb.some(v => !Number.isInteger(v) || v < 0 || v > 255)) return;
  setColor(selected, rgb); syncPicker(false); changed();
}; });
const wheel = $('wheel');
function pick(e) { const rect = wheel.getBoundingClientRect(), x = (e.clientX - rect.left) * 240 / rect.width - 120, y = (e.clientY - rect.top) * 240 / rect.height - 120; hsv[0] = (Math.atan2(y, x) * 180 / Math.PI + 360) % 360; hsv[1] = Math.min(100, Math.hypot(x, y) / 118 * 100); syncPicker(); }
wheel.onpointerdown = e => { wheel.setPointerCapture(e.pointerId); pick(e); };
wheel.onpointermove = e => { if (wheel.hasPointerCapture(e.pointerId)) pick(e); };
wheel.onpointerup = e => { if (wheel.hasPointerCapture(e.pointerId)) wheel.releasePointerCapture(e.pointerId); };
$('testColor').onclick = () => {
  if (playerOf(selected) === null) return test(selected);
  // A player's color is shown as "my turn" with that color, without saving.
  const draft = clone(config); draft.colors.GROEN = getColor(selected);
  return operation(async () => { notice(serverText((await api('preview', {config: draft, event: 'GROEN'})).message)); }, 'Testing on your board for three seconds…');
};

window.addEventListener('beforeunload', e => { if (isDirty()) { e.preventDefault(); e.returnValue = ''; } });
translatePage();
start();
