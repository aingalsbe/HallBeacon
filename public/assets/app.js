const DAYS_OF_WEEK = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const FALLBACK_THEME = {
  id: 'default',
  label: 'Room',
  bannerBg: '#334155',
  bannerText: '#ffffff',
  badgeBg: 'rgba(148, 163, 184, 0.2)',
  badgeText: '#e2e8f0'
};

let ageGroups = [];
let ageGroupsMap = {};
let roomsList = [];
let roomsMap = {};
let scheduleList = [];
let scheduleExceptions = [];
let roomNotices = [];
let displaySuspended = false;
let displayNotice = '';
let themesList = [];
let fontPresets = [
  { id: 'clean', label: 'Clean Sans (Default)', stack: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif' },
  { id: 'playful', label: 'Playful / VBS Rounded (Fredoka)', stack: '"HB Fredoka", "Arial Rounded MT Bold", "Segoe UI", sans-serif' },
  { id: 'bold', label: 'Bold Impact (Oswald)', stack: '"HB Oswald", "Arial Narrow", Impact, sans-serif' },
  { id: 'modern', label: 'Modern Geometric (Montserrat)', stack: '"HB Montserrat", "Segoe UI", Roboto, sans-serif' },
  { id: 'classic', label: 'Classic Serif (Merriweather)', stack: '"HB Merriweather", Georgia, "Times New Roman", serif' },
  { id: 'handcrafted', label: 'Handcrafted Display (Caveat)', stack: '"HB Caveat", "Brush Script MT", cursive' }
];
let graphicSlots = [
  { id: 'background', label: 'Background', defaultLabel: 'Background', hint: 'Full-bleed canvas behind class cards' },
  { id: 'logo', label: 'Event Logo', defaultLabel: 'Event Logo', hint: 'Lower-left footer alongside or replacing church logo' },
  { id: 'banner', label: 'Banner Header Art', defaultLabel: 'Banner Header Art', hint: 'Subtle artwork inside top room banner' },
  { id: 'corner', label: 'Corner Accent', defaultLabel: 'Corner Accent', hint: 'Decorative graphic in lower-right corner' },
  { id: 'custom', label: 'Custom Graphic', defaultLabel: 'Custom Graphic', hint: 'Saved in theme gallery for color extraction / reference' }
];
const DEFAULT_OVERNIGHT_DAYS = {
  Sunday: { enabled: true, start: '21:00', end: '08:00' },
  Monday: { enabled: true, start: '21:00', end: '08:00' },
  Tuesday: { enabled: true, start: '21:00', end: '08:00' },
  Wednesday: { enabled: true, start: '21:00', end: '08:00' },
  Thursday: { enabled: true, start: '21:00', end: '08:00' },
  Friday: { enabled: true, start: '21:00', end: '09:00' },
  Saturday: { enabled: true, start: '21:00', end: '07:30' }
};
let starterThemePresets = [];
let geminiThemesConfigured = false;
const PATH_DISPLAY_MATCH = window.location.pathname.match(/^\/d\/([^/]+)\/(.+)$/);
const PATH_ADMIN_MATCH = window.location.pathname.match(/^\/a\/([^/]+)(?:\/admin)?\/?$/);
const TENANT_SLUG = PATH_DISPLAY_MATCH
  ? decodeURIComponent(PATH_DISPLAY_MATCH[1])
  : (PATH_ADMIN_MATCH ? decodeURIComponent(PATH_ADMIN_MATCH[1]) : '');
const NEUTRAL_BRANDING = Boolean(TENANT_SLUG);
const HALLBEACON_LOGO_ON_DARK = '/assets/hallbeacon-mark-on-dark.svg';
const HALLBEACON_LOGO_ON_LIGHT = '/assets/hallbeacon-mark-on-light.svg';
// Organization marks for the door-display footer and theme preview.
// Tenants without an entry fall back to the HallBeacon mark.
const ORG_LOGOS = {
  lbc: { dark: '/assets/LBC-logo-white.png', light: '/assets/LBC-logo.png' }
};
const BRAND_PRODUCT_NAME = NEUTRAL_BRANDING ? 'HallBeacon' : 'LBC Classroom Signs';

function orgLogoPair() {
  if (!NEUTRAL_BRANDING) return ORG_LOGOS.lbc;
  return ORG_LOGOS[TENANT_SLUG.toLowerCase()] || null;
}

// Top-left product mark. Tenant routes always use HallBeacon (dark header bar).
// The light asset is used only if a light header surface is passed in.
function headerLogoSrc(isLightSurface) {
  if (NEUTRAL_BRANDING) {
    return isLightSurface ? HALLBEACON_LOGO_ON_LIGHT : HALLBEACON_LOGO_ON_DARK;
  }
  const pair = ORG_LOGOS.lbc;
  return isLightSurface ? pair.light : pair.dark;
}

// Bottom-left door display and the theme-settings preview of that footer.
function isOwnerRole(role) {
  return role === 'owner' || role === 'super_admin';
}

function roleLabel(role) {
  if (isOwnerRole(role)) return 'Owner';
  if (role === 'billing_contact') return 'Billing Contact';
  return 'Admin';
}

function doorLogoSrc(isLightSurface) {
  const pair = orgLogoPair();
  if (!pair) return isLightSurface ? HALLBEACON_LOGO_ON_LIGHT : HALLBEACON_LOGO_ON_DARK;
  return isLightSurface ? pair.light : pair.dark;
}

function applyNeutralBranding() {
  if (!NEUTRAL_BRANDING) return;
  document.documentElement.dataset.brand = 'hallbeacon';
  document.title = 'HallBeacon';
  const appleTitle = document.querySelector('meta[name="apple-mobile-web-app-title"]');
  if (appleTitle) appleTitle.setAttribute('content', 'HallBeacon');
  const headerLogo = document.getElementById('headerLogo');
  if (headerLogo) {
    headerLogo.setAttribute('src', headerLogoSrc(false));
    headerLogo.alt = 'HallBeacon';
  }
  const plate = document.getElementById('headerLogoPlate');
  if (plate) plate.title = 'HallBeacon';
  const displayLogo = document.getElementById('displayLogo');
  if (displayLogo) {
    displayLogo.setAttribute('src', doorLogoSrc(false));
    displayLogo.alt = 'HallBeacon';
  }
  const mini = document.getElementById('themeMiniLogo');
  if (mini) {
    mini.setAttribute('src', doorLogoSrc(false));
    mini.alt = 'HallBeacon';
  }
  const showLogoLabel = document.getElementById('showLogoLabel');
  if (showLogoLabel) showLogoLabel.textContent = 'Show Organization Logo on door displays';
  const replaceLabel = document.getElementById('replaceChurchLogoLabel');
  if (replaceLabel) {
    replaceLabel.textContent = 'Replace organization logo with Event Logo when an Event Logo graphic is uploaded';
  }
  const tzLabel = document.getElementById('churchTzLabel');
  if (tzLabel) tzLabel.textContent = 'Timezone';
  const chicago = document.querySelector('#churchTzSelect option[value="America/Chicago"]');
  if (chicago) chicago.textContent = 'America/Chicago (Central)';
  const touchIcon = document.querySelector('link[rel="apple-touch-icon"]');
  if (touchIcon) touchIcon.setAttribute('href', '/assets/hallbeacon-touch.png');
  const manifest = document.querySelector('link[rel="manifest"]');
  if (manifest) manifest.setAttribute('href', '/manifest.hallbeacon.webmanifest');
}

async function loadTenantBrand() {
  if (!TENANT_SLUG) return;
  try {
    const res = await fetch(`/api/tenants/${encodeURIComponent(TENANT_SLUG)}`);
    if (!res.ok) return;
    const data = await res.json();
    const name = String((data && data.name) || '').trim();
    if (!name) return;
    const nameEl = document.getElementById('headerOrgName');
    if (nameEl) {
      nameEl.textContent = name;
      nameEl.classList.remove('hidden');
    }
    const plate = document.getElementById('headerLogoPlate');
    if (plate) plate.title = `${name} — HallBeacon`;
    document.title = `${name} · HallBeacon`;
    const headerLogo = document.getElementById('headerLogo');
    if (headerLogo) headerLogo.alt = 'HallBeacon';
    const displayLogo = document.getElementById('displayLogo');
    if (displayLogo) displayLogo.alt = name;
    const mini = document.getElementById('themeMiniLogo');
    if (mini) mini.alt = name;
  } catch (err) {}
}
const STATE_CACHE_KEY = TENANT_SLUG
  ? `hallbeacon_cached_state_${TENANT_SLUG}_v1`
  : 'lbc_signs_cached_state_v1';

function apiUrl(path) {
  if (!TENANT_SLUG || typeof path !== 'string' || !path.startsWith('/api/')) return path;
  if (path.startsWith('/api/t/') || path.startsWith('/api/tenants/') || path === '/api/pair') return path;
  return `/api/t/${encodeURIComponent(TENANT_SLUG)}/${path.slice(5)}`;
}

if (TENANT_SLUG && typeof window !== 'undefined' && typeof window.fetch === 'function') {
  const _origFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    if (typeof input === 'string' && input.startsWith('/api/')) {
      return _origFetch(apiUrl(input), init);
    }
    return _origFetch(input, init);
  };
}

let appSettings = { theme: 'dark', timezone: 'America/Chicago', showLogo: true, overnight: null };
let lastStateEtag = null;
let knownBuildId = null;
let serverClockOffsetMs = 0;
let isOffline = false;
let lastSyncedAt = null;
let requestedUrlRoom = PATH_DISPLAY_MATCH
  ? decodeURIComponent(PATH_DISPLAY_MATCH[2])
  : new URLSearchParams(window.location.search).get('room');
let isUrlKiosk = Boolean(PATH_DISPLAY_MATCH) || new URLSearchParams(window.location.search).get('kiosk') === '1';
let isKioskMode = false;
let isOvernightBlackoutRendered = false;
let lastRenderedBannerBg = '#1e293b';

let useLiveClock = false;
let isAdminUnlocked = false;
let currentUser = null;
let csrfToken = '';
let pendingAdminTab = 'admin';
let currentTab = 'display';

let toastTimer = null;
let activeUndoAction = null;
const debounceTimers = new Map();

// Pure DOM helper — never interpolates dynamic data into innerHTML
function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, val] of Object.entries(attrs)) {
    if (val === undefined || val === null || val === false) continue;
    if (key === 'className') node.className = val;
    else if (key === 'text') node.textContent = String(val);
    else if (key === 'value') node.value = String(val);
    else if (key === 'selected') node.selected = Boolean(val);
    else if (key === 'style' && typeof val === 'object') Object.assign(node.style, val);
    else if (key === 'dataset' && typeof val === 'object') {
      for (const [dk, dv] of Object.entries(val)) node.dataset[dk] = String(dv);
    } else {
      node.setAttribute(key, String(val));
    }
  }
  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
  }
  return node;
}

function getTheme(ageGroupId) {
  if (ageGroupId && ageGroupsMap[ageGroupId]) return ageGroupsMap[ageGroupId];
  const def = ageGroups.find(ag => ag.isDefault);
  return def || ageGroups[0] || FALLBACK_THEME;
}

function resolveAgeGroupIdByName(rawName) {
  const needle = String(rawName || '').trim().toLowerCase();
  if (!needle) return (ageGroups.find(ag => ag.isDefault) || ageGroups[0] || FALLBACK_THEME).id;
  const direct = ageGroups.find(ag => ag.id.toLowerCase() === needle || ag.label.toLowerCase() === needle);
  if (direct) return direct.id;
  const aliased = ageGroups.find(ag => (ag.aliases || []).some(a => String(a).trim().toLowerCase() === needle));
  if (aliased) return aliased.id;
  return (ageGroups.find(ag => ag.isDefault) || ageGroups[0] || FALLBACK_THEME).id;
}

async function apiFetch(url, options = {}, _retriedCsrf = false) {
  const method = (options.method || 'GET').toUpperCase();
  const headers = new Headers(options.headers || {});
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    if (!csrfToken) await checkAuthStatus();
    if (csrfToken) headers.set('X-CSRF-Token', csrfToken);
  }
  const res = await fetch(url, { ...options, method, headers });
  if (res.status === 403) {
    const clone = res.clone();
    const body = await clone.json().catch(() => ({}));
    if (body.code === 'CSRF_ERROR' && !_retriedCsrf) {
      await checkAuthStatus();
      return apiFetch(url, options, true);
    }
    if (body.code === 'PASSWORD_CHANGE_REQUIRED') {
      openPasswordModal(true);
    }
  }
  return res;
}

function setSaveStatus(state, text) {
  const badge = document.getElementById('adminSaveStatus');
  if (!badge) return;
  if (!state) {
    badge.classList.add('hidden');
    return;
  }
  badge.textContent = text;
  badge.classList.remove('hidden');
  if (state === 'saving') {
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-amber-500/15 text-amber-300 border-amber-500/30';
  } else if (state === 'saved') {
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
  } else {
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-rose-500/15 text-rose-300 border-rose-500/30';
  }
}

function saveStateToCache(data) {
  try {
    localStorage.setItem(STATE_CACHE_KEY, JSON.stringify({ savedAt: Date.now(), data }));
  } catch (err) {}
}

function loadStateFromCache() {
  try {
    const raw = localStorage.getItem(STATE_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && parsed.data ? parsed : null;
  } catch (err) {
    return null;
  }
}

function updateDisplayFooter() {
  const offBadge = document.getElementById('offlineBadge');
  const updText = document.getElementById('lastUpdatedText');
  if (offBadge) offBadge.classList.toggle('hidden', !isOffline);
  if (updText) {
    if (lastSyncedAt) {
      const timeStr = new Date(lastSyncedAt).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
      updText.textContent = isOffline ? `Last synced ${timeStr}` : `Updated ${timeStr}`;
    } else {
      updText.textContent = '';
    }
  }
}

function applyStatePayload(data, fromCache = false) {
  if (!fromCache && knownBuildId && data.buildId && data.buildId !== knownBuildId) {
    window.location.reload();
    return;
  }
  if (!fromCache && data.buildId) knownBuildId = data.buildId;
  if (!fromCache && data.serverNow) {
    const parsedServer = Date.parse(data.serverNow);
    if (!Number.isNaN(parsedServer)) {
      serverClockOffsetMs = parsedServer - Date.now();
    }
  }
  appSettings = { theme: 'dark', timezone: 'America/Chicago', showLogo: true, overnight: null, ...(data.settings || {}) };
  ageGroups = data.ageGroups || [];
  ageGroupsMap = data.ageGroupsMap || {};
  roomsList = data.rooms || [];
  roomsMap = data.roomsMap || {};
  scheduleList = data.scheduleList || [];
  scheduleExceptions = data.scheduleExceptions || [];
  roomNotices = data.roomNotices || [];
  displaySuspended = Boolean(data.displaySuspended);
  displayNotice = data.displayNotice || '';
  themesList = data.themes || [];
  if (Array.isArray(data.fontPresets) && data.fontPresets.length) fontPresets = data.fontPresets;
  if (Array.isArray(data.graphicSlots) && data.graphicSlots.length) graphicSlots = data.graphicSlots;
  if (!fromCache) {
    isOffline = false;
    lastSyncedAt = Date.now();
    saveStateToCache(data);
  }
  populateSelectors();
  renderScheduleTable();
  if (currentTab === 'admin') {
    renderAdminPanel();
    if (activeAdminSubTab === 'dates') renderDatesAndNoticesPanel();
  }
  renderDisplay();
  updateDisplayFooter();
}

async function fetchServerState(force = false) {
  try {
    const headers = {};
    if (!force && lastStateEtag) headers['If-None-Match'] = lastStateEtag;
    const res = await fetch('/api/state', { headers });
    if (res.status === 304) {
      isOffline = false;
      lastSyncedAt = Date.now();
      updateDisplayFooter();
      return;
    }
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const etag = res.headers.get('ETag');
    if (etag) lastStateEtag = etag;
    const data = await res.json();
    applyStatePayload(data, false);
  } catch (err) {
    console.error('Sync error:', err);
    isOffline = true;
    if (!roomsList.length) {
      const cached = loadStateFromCache();
      if (cached) {
        lastSyncedAt = cached.savedAt || null;
        applyStatePayload(cached.data, true);
      }
    }
    updateDisplayFooter();
  }
}

function handleAuthExpired() {
  isAdminUnlocked = false;
  currentUser = null;
  updateAuthUI();
  switchTab('admin');
}

async function patchRoom(roomId, changes) {
  const room = roomsMap[roomId];
  if (!room) return null;
  setSaveStatus('saving', 'Saving...');
  try {
    const res = await apiFetch(`/api/rooms/${encodeURIComponent(roomId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...changes, version: room.version })
    });
    if (res.status === 401) { handleAuthExpired(); return null; }
    const data = await res.json().catch(() => ({}));
    if (res.status === 409) {
      setSaveStatus('error', 'Conflict — refreshed');
      showAdminToast(data.error || 'Room changed in another tab; refreshed latest data.', { isError: true });
      await fetchServerState(true);
      return null;
    }
    if (!res.ok) {
      setSaveStatus('error', 'Save failed');
      showAdminToast(data.error || 'Could not save room changes.', { isError: true });
      return null;
    }
    roomsMap[roomId] = data.room;
    const idx = roomsList.findIndex(r => r.id === roomId);
    if (idx >= 0) roomsList[idx] = data.room;
    lastStateEtag = null;
    setSaveStatus('saved', 'Saved');
    return data.room;
  } catch (err) {
    console.error('Room save error:', err);
    setSaveStatus('error', 'Network error');
    return null;
  }
}

async function patchClass(classId, changes) {
  const item = scheduleList.find(c => c.id === classId);
  if (!item) return null;
  setSaveStatus('saving', 'Saving...');
  try {
    const res = await apiFetch(`/api/classes/${classId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...changes, version: item.version })
    });
    if (res.status === 401) { handleAuthExpired(); return null; }
    const data = await res.json().catch(() => ({}));
    if (res.status === 409) {
      setSaveStatus('error', data.code === 'SCHEDULE_OVERLAP' ? 'Time overlap' : 'Conflict — refreshed');
      showAdminToast(data.error || 'Class changed in another tab; refreshed latest data.', { isError: true });
      await fetchServerState(true);
      return null;
    }
    if (!res.ok) {
      setSaveStatus('error', 'Save failed');
      showAdminToast(data.error || 'Could not save class changes.', { isError: true });
      return null;
    }
    const idx = scheduleList.findIndex(c => c.id === classId);
    if (idx >= 0) scheduleList[idx] = data.class;
    lastStateEtag = null;
    setSaveStatus('saved', 'Saved');
    return data.class;
  } catch (err) {
    console.error('Class save error:', err);
    setSaveStatus('error', 'Network error');
    return null;
  }
}

function scheduleDebounced(key, fn, delayMs = 450) {
  if (debounceTimers.has(key)) clearTimeout(debounceTimers.get(key));
  debounceTimers.set(key, setTimeout(() => {
    debounceTimers.delete(key);
    fn();
  }, delayMs));
}

function flushDebounced(key, fn) {
  if (debounceTimers.has(key)) {
    clearTimeout(debounceTimers.get(key));
    debounceTimers.delete(key);
    fn();
  }
}

async function checkAuthStatus() {
  try {
    const res = await fetch('/api/auth');
    if (!res.ok) return;
    const data = await res.json();
    csrfToken = data.csrfToken || '';
    isAdminUnlocked = Boolean(data.authenticated);
    currentUser = data.user || null;
    updateAuthUI();
    if (isAdminUnlocked && currentUser && currentUser.mustChangePassword && !isKioskMode) {
      openPasswordModal(true);
    }
  } catch (err) {}
}

function formatTime12h(hhmm) {
  if (!hhmm || !hhmm.includes(':')) return hhmm || '';
  const [hStr, mStr] = hhmm.split(':');
  let h = parseInt(hStr, 10);
  const ampm = h >= 12 ? 'PM' : 'AM';
  h = h % 12 || 12;
  return `${h}:${mStr} ${ampm}`;
}

function formatTimestampShort(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function normalizeTime(val) {
  if (typeof val === 'number') {
    const totalMinutes = Math.round(val * 24 * 60);
    const h = String(Math.floor(totalMinutes / 60) % 24).padStart(2, '0');
    const m = String(totalMinutes % 60).padStart(2, '0');
    return `${h}:${m}`;
  }
  const str = String(val || '').trim().toUpperCase();
  const match = str.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)?$/);
  if (!match) return '09:00';
  let h = parseInt(match[1], 10);
  const m = match[2];
  const ampm = match[3];
  if (ampm === 'PM' && h < 12) h += 12;
  if (ampm === 'AM' && h === 12) h = 0;
  return `${String(h).padStart(2, '0')}:${m}`;
}

function hhmmToMinutes(hhmm) {
  if (!hhmm || !hhmm.includes(':')) return 0;
  const [h, m] = hhmm.split(':').map(n => parseInt(n, 10));
  return (h || 0) * 60 + (m || 0);
}

function getChurchTodayStr() {
  const correctedNow = new Date(Date.now() + serverClockOffsetMs);
  const tz = (appSettings && appSettings.timezone) || 'America/Chicago';
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: tz,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit'
    }).formatToParts(correctedNow);
    const y = (parts.find(p => p.type === 'year') || {}).value;
    const m = (parts.find(p => p.type === 'month') || {}).value;
    const d = (parts.find(p => p.type === 'day') || {}).value;
    if (y && m && d) return `${y}-${m}-${d}`;
  } catch (err) {}
  return `${correctedNow.getFullYear()}-${String(correctedNow.getMonth() + 1).padStart(2, '0')}-${String(correctedNow.getDate()).padStart(2, '0')}`;
}

function addDaysDateStr(yyyyMmDd, days) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(yyyyMmDd || '').trim());
  if (!m) return yyyyMmDd;
  const dt = new Date(Date.UTC(parseInt(m[1], 10), parseInt(m[2], 10) - 1, parseInt(m[3], 10)));
  dt.setUTCDate(dt.getUTCDate() + days);
  return `${dt.getUTCFullYear()}-${String(dt.getUTCMonth() + 1).padStart(2, '0')}-${String(dt.getUTCDate()).padStart(2, '0')}`;
}

function hexToRgba(hex, alpha = 1) {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(String(hex || '').trim());
  if (!m) return `rgba(15, 23, 42, ${alpha})`;
  return `rgba(${parseInt(m[1], 16)}, ${parseInt(m[2], 16)}, ${parseInt(m[3], 16)}, ${alpha})`;
}

function getFontStack(presetId) {
  const found = fontPresets.find(f => f.id === presetId);
  return found ? found.stack : fontPresets[0].stack;
}

function isThemeArchived(theme, todayStr = getChurchTodayStr()) {
  if (!theme) return false;
  if (theme.archived) return true;
  if (theme.endDate && todayStr && todayStr > theme.endDate) return true;
  return false;
}

function getActiveThemeForRoom(roomId, activeDate = getChurchTodayStr()) {
  if (!roomId || !themesList.length) return null;
  const matching = themesList.filter(t => {
    if (isThemeArchived(t, activeDate)) return false;
    if (t.startDate && activeDate && activeDate < t.startDate) return false;
    if (t.endDate && activeDate && activeDate > t.endDate) return false;
    return Boolean(t.applyAllRooms) || (Array.isArray(t.roomIds) && t.roomIds.includes(roomId));
  });
  if (!matching.length) return null;
  // Room-specific themes take precedence over All-Rooms themes; newest ID breaks ties
  matching.sort((a, b) => {
    const specDiff = Number(Boolean(a.applyAllRooms)) - Number(Boolean(b.applyAllRooms));
    if (specDiff !== 0) return specDiff;
    return (b.id || 0) - (a.id || 0);
  });
  return matching[0];
}

function addMonthsDateStr(yyyyMmDd, months) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(yyyyMmDd || '').trim());
  if (!m) return yyyyMmDd;
  const origYear = parseInt(m[1], 10);
  const origMonth = parseInt(m[2], 10) - 1;
  const origDay = parseInt(m[3], 10);
  const totalMonths = origYear * 12 + origMonth + months;
  const year = Math.floor(totalMonths / 12);
  const month = totalMonths % 12;
  const daysInMonth = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const day = Math.min(origDay, daysInMonth);
  return `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

function computeDefaultEndDate(startDateStr, classDay) {
  const sixMoStr = addMonthsDateStr(startDateStr || getChurchTodayStr(), 6);
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(sixMoStr);
  if (!m) return sixMoStr;
  const dt = new Date(Date.UTC(parseInt(m[1], 10), parseInt(m[2], 10) - 1, parseInt(m[3], 10)));
  const targetDow = DAYS_OF_WEEK.indexOf(classDay);
  const rawDow = dt.getUTCDay();
  const offset = targetDow >= 0 ? (targetDow - rawDow + 7) % 7 : 0;
  dt.setUTCDate(dt.getUTCDate() + offset);
  return `${dt.getUTCFullYear()}-${String(dt.getUTCMonth() + 1).padStart(2, '0')}-${String(dt.getUTCDate()).padStart(2, '0')}`;
}

function isClassArchived(item, todayStr = getChurchTodayStr()) {
  if (!item) return false;
  if (item.archived) return true;
  if (item.endDate && todayStr && todayStr > item.endDate) return true;
  return false;
}

function isClassVisibleOnDate(item, dateStr = getChurchTodayStr()) {
  if (!item || isClassArchived(item, dateStr)) return false;
  if (item.startDate && dateStr && dateStr < item.startDate) return false;
  if (item.endDate && dateStr && dateStr > item.endDate) return false;
  return true;
}

function weekdayForDateStr(dateStr) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dateStr || '').trim());
  if (!m) return '';
  const dt = new Date(Date.UTC(parseInt(m[1], 10), parseInt(m[2], 10) - 1, parseInt(m[3], 10)));
  return DAYS_OF_WEEK[dt.getUTCDay()] || '';
}

function resolveRoomException(roomId, dateStr) {
  let roomMatch = null;
  let orgMatch = null;
  (scheduleExceptions || []).forEach(item => {
    if (!item || item.date !== dateStr) return;
    if (item.scope === 'room' && item.roomId === roomId) roomMatch = item;
    else if (item.scope === 'org') orgMatch = item;
  });
  return roomMatch || orgMatch;
}

function exceptionAppliesToDisplay(exception, dateStr, displayedDay) {
  if (!exception || exception.date !== dateStr) return false;
  const exceptionDay = weekdayForDateStr(exception.date);
  return !displayedDay || !exceptionDay || displayedDay === exceptionDay;
}

function overrideSlotsAsClasses(exception, roomId, dayName) {
  return (exception && exception.slots ? exception.slots : []).map(slot => ({
    id: `exc-${exception.id}-${slot.id}`,
    room: roomId,
    roomId,
    ageGroupId: slot.ageGroupId,
    day: dayName,
    date: exception.date,
    start: slot.start,
    end: slot.end,
    title: slot.title,
    topic: slot.topic || '',
    leader: slot.leader || '',
    cancelled: Boolean(slot.cancelled),
    archived: false,
    isArchived: false
  }));
}

function isNoticeCurrentlyActive(notice, nowMs = Date.now() + serverClockOffsetMs) {
  if (!notice || !notice.expiresAt) return false;
  const expiresMs = Date.parse(notice.expiresAt);
  return !Number.isNaN(expiresMs) && nowMs < expiresMs;
}

function activeNoticesForRoom(roomId, nowMs = Date.now() + serverClockOffsetMs) {
  return (roomNotices || [])
    .filter(notice => isNoticeCurrentlyActive(notice, nowMs))
    .filter(notice => notice.scope === 'org' || (notice.scope === 'room' && notice.roomId === roomId))
    .sort((a, b) => {
      if (a.scope !== b.scope) return a.scope === 'room' ? -1 : 1;
      return (a.id || 0) - (b.id || 0);
    });
}

function formatNoticeExpiry(expiresAt) {
  const ms = Date.parse(expiresAt);
  if (Number.isNaN(ms)) return expiresAt || '—';
  const tz = (appSettings && appSettings.timezone) || 'America/Chicago';
  try {
    return new Date(ms).toLocaleString(undefined, {
      timeZone: tz,
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit'
    });
  } catch (err) {
    return new Date(ms).toLocaleString();
  }
}

function dateRangesOverlap(startA, endA, startB, endB) {
  if (startA && endB && startA > endB) return false;
  if (startB && endA && startB > endA) return false;
  return true;
}

function formatDateShort(yyyyMmDd) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(yyyyMmDd || '').trim());
  if (!m) return yyyyMmDd || '—';
  const dt = new Date(Date.UTC(parseInt(m[1], 10), parseInt(m[2], 10) - 1, parseInt(m[3], 10)));
  return dt.toLocaleDateString(undefined, { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' });
}

function formatClassDateRange(item) {
  const startTxt = item.startDate ? formatDateShort(item.startDate) : null;
  const endTxt = item.endDate ? formatDateShort(item.endDate) : 'Continuous';
  return startTxt ? `${startTxt} – ${endTxt}` : endTxt;
}

function getLiveChurchDayAndTime() {
  const correctedNow = new Date(Date.now() + serverClockOffsetMs);
  const tz = (appSettings && appSettings.timezone) || 'America/Chicago';
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: tz,
      weekday: 'long',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23'
    }).formatToParts(correctedNow);
    const weekday = (parts.find(p => p.type === 'weekday') || {}).value || DAYS_OF_WEEK[correctedNow.getDay()];
    let hour = (parts.find(p => p.type === 'hour') || {}).value || '00';
    if (hour === '24') hour = '00';
    const minute = (parts.find(p => p.type === 'minute') || {}).value || '00';
    return { day: weekday, time: `${hour.padStart(2, '0')}:${minute.padStart(2, '0')}` };
  } catch (err) {
    return {
      day: DAYS_OF_WEEK[correctedNow.getDay()],
      time: `${String(correctedNow.getHours()).padStart(2, '0')}:${String(correctedNow.getMinutes()).padStart(2, '0')}`
    };
  }
}

function getOvernightConfig() {
  const raw = (appSettings && appSettings.overnight) || {};
  const days = {};
  DAYS_OF_WEEK.forEach(d => {
    const def = DEFAULT_OVERNIGHT_DAYS[d];
    const entry = (raw.days && raw.days[d]) || {};
    days[d] = {
      enabled: entry.enabled !== undefined ? Boolean(entry.enabled) : def.enabled,
      start: entry.start || def.start,
      end: entry.end || def.end
    };
  });
  return {
    enabled: Boolean(raw.enabled),
    overrideMode: raw.overrideMode || 'auto',
    overrideUntil: raw.overrideUntil || null,
    days
  };
}

function isOvernightBlackoutActive(overnightCfg, dayName, hhmm, nowMs = Date.now() + serverClockOffsetMs) {
  const cfg = overnightCfg || getOvernightConfig();
  const mode = cfg.overrideMode || 'auto';
  let overrideActive = mode === 'force_awake' || mode === 'force_blackout';
  if (overrideActive && cfg.overrideUntil) {
    const untilMs = Date.parse(cfg.overrideUntil);
    if (!Number.isNaN(untilMs) && nowMs >= untilMs) {
      overrideActive = false;
    }
  }
  if (overrideActive) {
    return {
      active: mode === 'force_blackout',
      reason: mode === 'force_blackout' ? 'override_blackout' : 'override_awake'
    };
  }
  if (!cfg.enabled) {
    return { active: false, reason: 'disabled' };
  }
  const idx = DAYS_OF_WEEK.indexOf(dayName);
  if (idx < 0 || !hhmm) {
    return { active: false, reason: 'invalid_time' };
  }
  const todayRule = cfg.days && cfg.days[dayName];
  if (todayRule && todayRule.enabled) {
    const s = todayRule.start;
    const e = todayRule.end;
    if (s === e) return { active: true, reason: 'schedule_all_day' };
    if (s < e && hhmm >= s && hhmm < e) return { active: true, reason: 'schedule_same_day' };
    if (s > e && hhmm >= s) return { active: true, reason: 'schedule_tonight' };
  }
  const prevDay = DAYS_OF_WEEK[(idx + 6) % 7];
  const prevRule = cfg.days && cfg.days[prevDay];
  if (prevRule && prevRule.enabled) {
    const ps = prevRule.start;
    const pe = prevRule.end;
    if (ps > pe && hhmm < pe) return { active: true, reason: 'schedule_overnight_wrap' };
  }
  return { active: false, reason: 'awake' };
}

function formatOvernightWindowLabel(dayName, enabled, start, end) {
  if (!enabled) return 'Disabled (stays awake)';
  const idx = DAYS_OF_WEEK.indexOf(dayName);
  const shortDay = dayName.slice(0, 3);
  const nextShort = DAYS_OF_WEEK[(idx + 1) % 7].slice(0, 3);
  if (start === end) return `${shortDay} all day (24 hrs)`;
  if (start > end) return `${shortDay} ${formatTime12h(start)} → ${nextShort} ${formatTime12h(end)}`;
  return `${shortDay} ${formatTime12h(start)} – ${formatTime12h(end)}`;
}

function getActiveDayAndTime() {
  const activeDate = getChurchTodayStr();
  if (useLiveClock) {
    const live = getLiveChurchDayAndTime();
    return { day: live.day, time: live.time, date: activeDate };
  }
  return {
    day: document.getElementById('daySelect').value,
    time: document.getElementById('timeSelect').value || '09:30',
    date: activeDate
  };
}

function populateSelectors() {
  const roomSelect = document.getElementById('roomSelect');
  const adminRoomFilter = document.getElementById('adminRoomFilter');
  const adminAgeFilter = document.getElementById('adminAgeFilter');
  const newRoomDefaultAge = document.getElementById('newRoomDefaultAge');
  const newClassAgeGroup = document.getElementById('newClassAgeGroup');
  const newClassRoom = document.getElementById('newClassRoom');
  const exceptionRoom = document.getElementById('exceptionRoom');
  const noticeRoom = document.getElementById('noticeRoom');

  const prevRoom = roomSelect.value || requestedUrlRoom;
  const prevAdminFilter = adminRoomFilter.value;
  const prevAgeFilter = adminAgeFilter ? adminAgeFilter.value : 'ALL';

  roomSelect.replaceChildren();
  adminRoomFilter.replaceChildren(
    el('option', { value: 'ALL', text: 'All Rooms' }),
    el('option', { value: 'UNASSIGNED', text: 'Unassigned Classes' })
  );
  if (newClassRoom) {
    newClassRoom.replaceChildren(el('option', { value: '', text: 'Unassigned (Assign Later)' }));
  }
  const prevExceptionRoom = exceptionRoom ? exceptionRoom.value : '';
  const prevNoticeRoom = noticeRoom ? noticeRoom.value : '';
  if (exceptionRoom) exceptionRoom.replaceChildren();
  if (noticeRoom) noticeRoom.replaceChildren();

  roomsList.forEach(room => {
    const shortName = room.name.replace(/^Room\s+\S+\s*—\s*/i, '');
    const label = shortName === room.name ? room.name : `${room.id} — ${shortName}`;
    roomSelect.appendChild(el('option', { value: room.id, text: label }));
    adminRoomFilter.appendChild(el('option', { value: room.id, text: label }));
    if (newClassRoom) newClassRoom.appendChild(el('option', { value: room.id, text: label }));
    if (exceptionRoom) exceptionRoom.appendChild(el('option', { value: room.id, text: label }));
    if (noticeRoom) noticeRoom.appendChild(el('option', { value: room.id, text: label }));
  });
  if (exceptionRoom && prevExceptionRoom && roomsMap[prevExceptionRoom]) exceptionRoom.value = prevExceptionRoom;
  if (noticeRoom && prevNoticeRoom && roomsMap[prevNoticeRoom]) noticeRoom.value = prevNoticeRoom;

  if (adminAgeFilter) {
    adminAgeFilter.replaceChildren(el('option', { value: 'ALL', text: 'All Age Groups' }));
    ageGroups.forEach(ag => adminAgeFilter.appendChild(el('option', { value: ag.id, text: ag.label })));
    if (prevAgeFilter === 'ALL' || ageGroupsMap[prevAgeFilter]) adminAgeFilter.value = prevAgeFilter || 'ALL';
  }

  if (newRoomDefaultAge) {
    const prevDef = newRoomDefaultAge.value;
    newRoomDefaultAge.replaceChildren(el('option', { value: '', text: 'None (Neutral when empty)' }));
    ageGroups.forEach(ag => newRoomDefaultAge.appendChild(el('option', { value: ag.id, text: ag.label })));
    if (prevDef && ageGroupsMap[prevDef]) newRoomDefaultAge.value = prevDef;
  }

  if (newClassAgeGroup) {
    const prevAg = newClassAgeGroup.value;
    newClassAgeGroup.replaceChildren();
    ageGroups.forEach(ag => newClassAgeGroup.appendChild(el('option', { value: ag.id, text: ag.label, selected: ag.isDefault })));
    if (prevAg && ageGroupsMap[prevAg]) newClassAgeGroup.value = prevAg;
  }

  if (prevRoom && roomsMap[prevRoom]) roomSelect.value = prevRoom;
  if (prevAdminFilter === 'ALL' || prevAdminFilter === 'UNASSIGNED' || roomsMap[prevAdminFilter]) {
    adminRoomFilter.value = prevAdminFilter || 'ALL';
  }

  const daySelect = document.getElementById('daySelect');
  const prevDay = daySelect.value;
  const today = getChurchTodayStr();
  const activeSchedule = scheduleList.filter(s => !isClassArchived(s, today));
  const days = [...new Set(activeSchedule.map(s => s.day))];
  daySelect.replaceChildren();
  (days.length ? days : ['Sunday']).forEach(d => {
    daySelect.appendChild(el('option', { value: d, text: d }));
  });
  if (days.includes(prevDay)) daySelect.value = prevDay;

  const archivedCount = scheduleList.length - activeSchedule.length;
  document.getElementById('datasetBadge').textContent = archivedCount > 0
    ? `${roomsList.length} rooms · ${activeSchedule.length} active (${archivedCount} archived)`
    : `${roomsList.length} rooms · ${activeSchedule.length} classes`;
  syncCreateClassDateDefaults(false);
}

function applyDisplayTheme(activeRoomTheme = null) {
  const isLight = (appSettings && appSettings.theme) === 'light';
  const view = document.getElementById('viewDisplay');
  const frame = document.getElementById('ipadFrame');
  const body = document.getElementById('displayBody');
  const bgOverlay = document.getElementById('displayBgOverlay');
  const card = document.getElementById('currentClassCard');
  const nextCard = document.getElementById('upNextCard');
  const headingEl = document.getElementById('currentClassHeading');
  const timeLbl = document.getElementById('currentTimeLabel');
  const leaderLbl = document.getElementById('currentLeaderLabel');
  const windowEl = document.getElementById('currentWindow');
  const leaderEl = document.getElementById('currentLeader');
  const upNextLbl = document.getElementById('upNextLabel');
  const nextClassEl = document.getElementById('nextClass');
  const nextWinEl = document.getElementById('nextWindow');
  const displayFooter = document.getElementById('displayFooter');

  if (activeRoomTheme) {
    const isLightSurface = activeRoomTheme.cardSurface === 'light';
    const cardAlpha = typeof activeRoomTheme.cardOpacity === 'number' ? activeRoomTheme.cardOpacity : 0.84;
    const overlayAlpha = typeof activeRoomTheme.bgOverlayOpacity === 'number' ? activeRoomTheme.bgOverlayOpacity : 0.45;
    const cardRgba = hexToRgba(activeRoomTheme.cardBg || (isLightSurface ? '#ffffff' : '#1e293b'), cardAlpha);
    const nextCardRgba = hexToRgba(activeRoomTheme.cardBg || (isLightSurface ? '#ffffff' : '#1e293b'), Math.max(0.55, cardAlpha - 0.08));
    const pageBg = activeRoomTheme.pageBg || '#0f172a';
    const borderCls = isLightSurface ? 'border-stone-200/80' : 'border-white/15';

    view.style.backgroundColor = pageBg;
    document.body.style.backgroundColor = isKioskMode ? pageBg : '';

    frame.className = `has-room-theme w-full max-w-4xl rounded-3xl overflow-hidden shadow-2xl border ${isLightSurface ? 'border-stone-200' : 'border-slate-800'} transition-colors duration-300`;
    frame.style.setProperty('--theme-font-heading', activeRoomTheme.fontHeadingStack || getFontStack(activeRoomTheme.fontHeading));
    frame.style.setProperty('--theme-font-body', activeRoomTheme.fontBodyStack || getFontStack(activeRoomTheme.fontBody));
    frame.style.backgroundColor = pageBg;

    body.className = 'relative overflow-hidden p-6 sm:p-10 space-y-6 transition-colors duration-300';
    body.style.backgroundColor = pageBg;
    if (activeRoomTheme.bgImageUrl) {
      body.style.backgroundImage = `url("${activeRoomTheme.bgImageUrl}")`;
      body.style.backgroundSize = 'cover';
      body.style.backgroundPosition = 'center';
      if (bgOverlay) {
        bgOverlay.classList.remove('hidden');
        bgOverlay.style.backgroundColor = hexToRgba(activeRoomTheme.bgOverlayColor || pageBg, overlayAlpha);
      }
    } else {
      body.style.backgroundImage = '';
      if (bgOverlay) {
        bgOverlay.classList.add('hidden');
        bgOverlay.style.backgroundColor = '';
      }
    }

    card.className = `relative z-10 rounded-2xl border ${borderCls} p-6 sm:p-8 shadow-lg backdrop-blur-md transition-colors duration-300`;
    card.style.backgroundColor = cardRgba;
    nextCard.className = `relative z-10 rounded-2xl border ${borderCls} px-6 py-4 flex flex-wrap items-center justify-between gap-3 shadow-md backdrop-blur-md transition-colors duration-300`;
    nextCard.style.backgroundColor = nextCardRgba;

    const txt = activeRoomTheme.cardText || (isLightSurface ? '#1c1f24' : '#ffffff');
    const muted = activeRoomTheme.cardMutedText || (isLightSurface ? '#5b6270' : '#cbd5e1');
    headingEl.className = 'text-xs font-semibold uppercase tracking-widest';
    headingEl.style.color = muted;
    timeLbl.className = '';
    timeLbl.style.color = muted;
    leaderLbl.className = '';
    leaderLbl.style.color = muted;
    windowEl.className = 'font-semibold';
    windowEl.style.color = txt;
    leaderEl.className = 'font-semibold';
    leaderEl.style.color = txt;
    upNextLbl.className = 'text-xs font-bold uppercase tracking-wider';
    upNextLbl.style.color = muted;
    nextClassEl.className = 'text-base sm:text-lg font-semibold';
    nextClassEl.style.color = txt;
    nextWinEl.className = 'text-sm font-medium';
    nextWinEl.style.color = muted;

    const canvasHex = activeRoomTheme.bgImageUrl ? (activeRoomTheme.bgOverlayColor || pageBg) : pageBg;
    const isLightCanvas = hexToLuminance(canvasHex) > 0.42;
    if (displayFooter) {
      displayFooter.style.color = isLightCanvas ? '#475569' : '#cbd5e1';
    }
    const showLogo = appSettings.showLogo !== false;
    const hasEventLogo = Boolean(activeRoomTheme.logoImageUrl);
    const hideChurchLogo = !showLogo || (hasEventLogo && Boolean(activeRoomTheme.replaceChurchLogo));
    const displayLogo = document.getElementById('displayLogo');
    if (displayLogo) {
      const desiredSrc = doorLogoSrc(isLightCanvas);
      if (displayLogo.getAttribute('src') !== desiredSrc) {
        displayLogo.setAttribute('src', desiredSrc);
      }
      displayLogo.classList.toggle('hidden', hideChurchLogo);
    }
    const eventLogoEl = document.getElementById('themeEventLogo');
    if (eventLogoEl) {
      if (hasEventLogo) {
        eventLogoEl.setAttribute('src', activeRoomTheme.logoImageUrl);
        eventLogoEl.setAttribute('alt', activeRoomTheme.name || 'Event Logo');
        eventLogoEl.classList.remove('hidden');
      } else {
        eventLogoEl.classList.add('hidden');
        eventLogoEl.removeAttribute('src');
      }
    }
    const bannerArtEl = document.getElementById('bannerBgArt');
    if (bannerArtEl) {
      if (activeRoomTheme.bannerImageUrl) {
        bannerArtEl.style.backgroundImage = `url("${activeRoomTheme.bannerImageUrl}")`;
        bannerArtEl.classList.remove('hidden');
      } else {
        bannerArtEl.style.backgroundImage = '';
        bannerArtEl.classList.add('hidden');
      }
    }
    const cornerEl = document.getElementById('themeCornerGraphic');
    if (cornerEl) {
      if (activeRoomTheme.cornerImageUrl) {
        cornerEl.setAttribute('src', activeRoomTheme.cornerImageUrl);
        cornerEl.setAttribute('alt', '');
        cornerEl.classList.remove('hidden');
      } else {
        cornerEl.classList.add('hidden');
        cornerEl.removeAttribute('src');
      }
    }
  } else {
    frame.style.removeProperty('--theme-font-heading');
    frame.style.removeProperty('--theme-font-body');
    frame.style.backgroundColor = '';
    body.style.backgroundColor = '';
    body.style.backgroundImage = '';
    body.style.backgroundSize = '';
    body.style.backgroundPosition = '';
    if (bgOverlay) {
      bgOverlay.classList.add('hidden');
      bgOverlay.style.backgroundColor = '';
    }
    const bannerArtEl = document.getElementById('bannerBgArt');
    if (bannerArtEl) {
      bannerArtEl.style.backgroundImage = '';
      bannerArtEl.classList.add('hidden');
    }
    const cornerEl = document.getElementById('themeCornerGraphic');
    if (cornerEl) {
      cornerEl.classList.add('hidden');
      cornerEl.removeAttribute('src');
    }
    const eventLogoEl = document.getElementById('themeEventLogo');
    if (eventLogoEl) {
      eventLogoEl.classList.add('hidden');
      eventLogoEl.removeAttribute('src');
    }
    card.style.backgroundColor = '';
    nextCard.style.backgroundColor = '';
    [headingEl, timeLbl, leaderLbl, windowEl, leaderEl, upNextLbl, nextClassEl, nextWinEl].forEach(n => {
      if (n) n.style.color = '';
    });
    if (displayFooter) displayFooter.style.color = '';

    view.style.backgroundColor = isLight ? '#FAF8F4' : '';
    document.body.style.backgroundColor = (isLight && isKioskMode) ? '#FAF8F4' : '';
    frame.className = isLight
      ? 'w-full max-w-4xl rounded-3xl overflow-hidden shadow-xl border border-stone-200 transition-colors duration-300 bg-white'
      : 'w-full max-w-4xl rounded-3xl overflow-hidden shadow-2xl border border-slate-800 transition-colors duration-300 bg-slate-900';
    body.className = isLight
      ? 'relative overflow-hidden p-6 sm:p-10 space-y-6 bg-[#FAF8F4] transition-colors duration-300'
      : 'relative overflow-hidden p-6 sm:p-10 space-y-6 bg-slate-900 transition-colors duration-300';
    card.className = isLight
      ? 'relative z-10 rounded-2xl bg-white border border-stone-200 p-6 sm:p-8 shadow-sm transition-colors duration-300'
      : 'relative z-10 rounded-2xl bg-slate-800/70 border border-slate-700/70 p-6 sm:p-8 transition-colors duration-300';
    nextCard.className = isLight
      ? 'relative z-10 rounded-2xl bg-white border border-stone-200 px-6 py-4 flex flex-wrap items-center justify-between gap-3 shadow-sm transition-colors duration-300'
      : 'relative z-10 rounded-2xl bg-slate-800/40 border border-slate-800 px-6 py-4 flex flex-wrap items-center justify-between gap-3 transition-colors duration-300';

    headingEl.className = isLight
      ? 'text-xs font-semibold uppercase tracking-widest text-[#5B6270]'
      : 'text-xs font-semibold uppercase tracking-widest text-slate-400';
    timeLbl.className = isLight ? 'text-[#5B6270]' : 'text-slate-400';
    leaderLbl.className = isLight ? 'text-[#5B6270]' : 'text-slate-400';
    windowEl.className = isLight ? 'font-semibold text-[#1C1F24]' : 'font-semibold text-white';
    leaderEl.className = isLight ? 'font-semibold text-[#1C1F24]' : 'font-semibold text-white';
    upNextLbl.className = isLight
      ? 'text-xs font-bold uppercase tracking-wider text-[#5B6270]'
      : 'text-xs font-bold uppercase tracking-wider text-slate-400';
    nextClassEl.className = isLight
      ? 'text-base sm:text-lg font-semibold text-[#1C1F24]'
      : 'text-base sm:text-lg font-semibold text-slate-200';
    nextWinEl.className = isLight
      ? 'text-sm font-medium text-[#5B6270]'
      : 'text-sm font-medium text-slate-400';

    const showLogo = appSettings.showLogo !== false;
    const displayLogo = document.getElementById('displayLogo');
    if (displayLogo) {
      const desiredSrc = doorLogoSrc(isLight);
      if (displayLogo.getAttribute('src') !== desiredSrc) {
        displayLogo.setAttribute('src', desiredSrc);
      }
      displayLogo.classList.toggle('hidden', !showLogo);
    }
  }

  const useLightNote = activeRoomTheme ? (activeRoomTheme.cardSurface === 'light') : isLight;
  const noteBanner = document.getElementById('roomNoteBanner');
  noteBanner.className = noteBanner.classList.contains('hidden')
    ? (useLightNote
        ? 'hidden px-6 sm:px-10 py-3 bg-amber-100 border-b border-amber-300 text-amber-950 text-sm sm:text-base font-medium flex items-center gap-2'
        : 'hidden px-6 sm:px-10 py-3 bg-amber-500/15 border-b border-amber-500/30 text-amber-200 text-sm sm:text-base font-medium flex items-center gap-2')
    : (useLightNote
        ? 'px-6 sm:px-10 py-3 bg-amber-100 border-b border-amber-300 text-amber-950 text-sm sm:text-base font-medium flex items-center gap-2'
        : 'px-6 sm:px-10 py-3 bg-amber-500/15 border-b border-amber-500/30 text-amber-200 text-sm sm:text-base font-medium flex items-center gap-2');
}

function renderDisplay() {
  const isLight = (appSettings && appSettings.theme) === 'light';
  const showLogo = appSettings.showLogo !== false;
  const logoPlate = document.getElementById('headerLogoPlate');
  // Tenant routes always keep the HallBeacon mark beside the organization name.
  // showLogo only hides that product mark on the legacy single-tenant shell.
  if (logoPlate) logoPlate.classList.toggle('hidden', !NEUTRAL_BRANDING && !showLogo);

  const { day, time, date: activeDate } = getActiveDayAndTime();
  const overnightState = isOvernightBlackoutActive(getOvernightConfig(), day, time);
  isOvernightBlackoutRendered = Boolean(isKioskMode && overnightState.active);
  const overnightOverlay = document.getElementById('overnightOverlay');
  if (overnightOverlay) {
    overnightOverlay.classList.toggle('hidden', !isOvernightBlackoutRendered);
  }
  const simBadge = document.getElementById('overnightSimBadge');
  if (simBadge) {
    simBadge.classList.toggle('hidden', isKioskMode || !overnightState.active);
    if (overnightState.active) {
      simBadge.textContent = overnightState.reason === 'override_blackout'
        ? 'Overnight Blackout (Admin Override)'
        : 'Overnight Blackout';
    }
  }

  const ipadFrame = document.getElementById('ipadFrame');
  const unknownCard = document.getElementById('unknownRoomCard');

  if (displaySuspended) {
    applyDisplayTheme(null);
    ipadFrame.classList.add('hidden');
    unknownCard.classList.remove('hidden');
    document.getElementById('unknownRoomHeading').textContent = 'Display paused';
    document.getElementById('unknownRoomMessage').textContent =
      displayNotice || 'This organization\'s hallway displays are temporarily paused.';
    updateThemeColorMeta();
    return;
  }

  if (isUrlKiosk && requestedUrlRoom && roomsList.length && !roomsMap[requestedUrlRoom]) {
    applyDisplayTheme(null);
    ipadFrame.classList.add('hidden');
    unknownCard.classList.remove('hidden');
    document.getElementById('unknownRoomHeading').textContent = `Room "${requestedUrlRoom}" Not Found`;
    document.getElementById('unknownRoomMessage').textContent =
      `No room with ID "${requestedUrlRoom}" is in the current schedule. This screen will load automatically as soon as it is added.`;
    updateThemeColorMeta();
    return;
  }
  unknownCard.classList.add('hidden');
  ipadFrame.classList.remove('hidden');

  const roomId = document.getElementById('roomSelect').value;
  const activeRoomTheme = getActiveThemeForRoom(roomId, activeDate);
  applyDisplayTheme(activeRoomTheme);

  const room = roomsMap[roomId];
  if (!room) return;

  const dateException = resolveRoomException(roomId, activeDate);
  const exceptionActive = exceptionAppliesToDisplay(dateException, activeDate, day);
  const isClosedException = Boolean(exceptionActive && dateException && dateException.kind === 'closed');
  const isOverrideException = Boolean(exceptionActive && dateException && dateException.kind === 'override');

  const dayClasses = (isClosedException
    ? []
    : (isOverrideException
      ? overrideSlotsAsClasses(dateException, roomId, day)
      : scheduleList.filter(item => item.room === roomId && item.day === day && isClassVisibleOnDate(item, activeDate)))
  ).sort((a, b) => a.start.localeCompare(b.start));

  const matchingNow = dayClasses.filter(c => time >= c.start && time < c.end);
  const current = matchingNow.find(c => !c.cancelled) || matchingNow[0] || null;
  const next = dayClasses.find(c => c.start > time && !c.cancelled) || null;

  const isForcedUnoccupied = Boolean(room.forceUnoccupied);
  const nowMins = hhmmToMinutes(time);
  const minsUntilNext = next ? (hhmmToMinutes(next.start) - nowMins) : Infinity;
  const showUpNextHero = !isForcedUnoccupied && !isClosedException && !current && next && minsUntilNext > 0 && minsUntilNext <= 30;
  const afterNext = showUpNextHero
    ? (dayClasses.find(c => c.id !== next.id && c.start >= next.end && !c.cancelled) || null)
    : next;

  const effectiveAgeId =
    room.overrideAgeGroupId ||
    (current && current.ageGroupId) ||
    (next && next.ageGroupId) ||
    room.defaultAgeGroupId ||
    null;
  const theme = effectiveAgeId ? getTheme(effectiveAgeId) : FALLBACK_THEME;

  const useThemeBanner = Boolean(activeRoomTheme && activeRoomTheme.overrideAgeBanner);
  const effectiveBannerBg = useThemeBanner ? activeRoomTheme.bannerBg : theme.bannerBg;
  const effectiveBannerText = useThemeBanner ? activeRoomTheme.bannerText : theme.bannerText;
  const effectiveBadgeLabel = (activeRoomTheme && activeRoomTheme.customBadge) ? activeRoomTheme.customBadge : theme.label;
  const effectiveAccentBg = (activeRoomTheme && activeRoomTheme.accentColor) ? activeRoomTheme.accentColor : theme.bannerBg;
  const useLightCard = activeRoomTheme ? (activeRoomTheme.cardSurface === 'light') : isLight;

  const bannerEl = document.getElementById('ageBanner');
  bannerEl.className = 'relative overflow-hidden px-6 sm:px-10 py-6 sm:py-8 flex flex-wrap items-center justify-between gap-4 transition-colors duration-300';
  bannerEl.style.backgroundColor = effectiveBannerBg;
  bannerEl.style.color = effectiveBannerText;
  lastRenderedBannerBg = effectiveBannerBg || '#1e293b';
  updateThemeColorMeta();

  document.getElementById('ageBadge').textContent = effectiveBadgeLabel;
  document.getElementById('roomTitle').textContent = room.name;
  document.getElementById('displayTime').textContent = formatTime12h(time);
  document.getElementById('displayDay').textContent = day || '—';

  const expiringBanner = document.getElementById('expiringNoticeBanner');
  const expiringText = document.getElementById('expiringNoticeText');
  const liveNotices = activeNoticesForRoom(roomId);
  if (expiringBanner && expiringText) {
    if (liveNotices.length) {
      expiringText.textContent = liveNotices.map(n => n.message).join(' · ');
      expiringBanner.classList.remove('hidden');
    } else {
      expiringText.textContent = '';
      expiringBanner.classList.add('hidden');
    }
  }

  const noteBanner = document.getElementById('roomNoteBanner');
  if (room.note && room.note.trim()) {
    document.getElementById('roomNoteText').textContent = room.note.trim();
    noteBanner.classList.remove('hidden');
  } else {
    noteBanner.classList.add('hidden');
  }

  const statusText = document.getElementById('statusText');
  const statusIndicator = document.getElementById('statusIndicator');
  const cancelledPill = document.getElementById('cancelledPill');
  const upNextCountdown = document.getElementById('upNextCountdown');
  const currentClassContent = document.getElementById('currentClassContent');
  const unoccupiedStateBox = document.getElementById('unoccupiedStateBox');
  const unoccupiedIconWrap = document.getElementById('unoccupiedIconWrap');
  const unoccupiedTitle = document.getElementById('unoccupiedTitle');
  const unoccupiedSubtitle = document.getElementById('unoccupiedSubtitle');
  const currentHeading = document.getElementById('currentClassHeading');
  const currentClassEl = document.getElementById('currentClass');
  const progressWrap = document.getElementById('classProgressWrap');
  const progressTrack = document.getElementById('classProgressTrack');
  const progressBar = document.getElementById('classProgressBar');
  const progressText = document.getElementById('classProgressText');

  const showUnoccupiedState = isClosedException || isForcedUnoccupied || (!current && !showUpNextHero);

  if (isClosedException) {
    statusText.textContent = 'Closed';
    statusIndicator.className = 'w-2.5 h-2.5 rounded-full bg-rose-400';
    if (currentClassContent) currentClassContent.classList.add('hidden');
    if (unoccupiedStateBox) unoccupiedStateBox.classList.remove('hidden');
    if (cancelledPill) cancelledPill.classList.add('hidden');
    if (upNextCountdown) upNextCountdown.classList.add('hidden');
    if (progressWrap) progressWrap.classList.add('hidden');
    if (unoccupiedTitle) {
      unoccupiedTitle.className = useLightCard
        ? 'text-3xl sm:text-5xl font-extrabold tracking-tight text-[#1C1F24]'
        : 'text-3xl sm:text-5xl font-extrabold tracking-tight text-white';
      unoccupiedTitle.style.color = activeRoomTheme ? (activeRoomTheme.cardText || '') : '';
      unoccupiedTitle.textContent = 'Closed';
    }
    if (unoccupiedSubtitle) {
      unoccupiedSubtitle.className = useLightCard
        ? 'text-sm sm:text-base font-medium text-[#5B6270]'
        : 'text-sm sm:text-base font-medium text-slate-400';
      unoccupiedSubtitle.style.color = activeRoomTheme ? (activeRoomTheme.cardMutedText || '') : '';
      unoccupiedSubtitle.textContent = (dateException && dateException.label) ? dateException.label : 'No classes today';
    }
  } else if (showUnoccupiedState) {
    statusText.textContent = 'Unoccupied';
    statusIndicator.className = 'w-2.5 h-2.5 rounded-full bg-slate-300';
    if (currentClassContent) currentClassContent.classList.add('hidden');
    if (unoccupiedStateBox) unoccupiedStateBox.classList.remove('hidden');
    if (unoccupiedTitle) unoccupiedTitle.textContent = 'Unoccupied';

    if (unoccupiedIconWrap) {
      unoccupiedIconWrap.className = useLightCard
        ? 'inline-flex items-center justify-center w-16 h-16 sm:w-20 sm:h-20 rounded-2xl border border-stone-300/80 bg-stone-200/70 text-[#475569]'
        : 'inline-flex items-center justify-center w-16 h-16 sm:w-20 sm:h-20 rounded-2xl border border-white/15 bg-white/10 text-slate-200';
      if (activeRoomTheme && activeRoomTheme.accentColor) {
        unoccupiedIconWrap.style.backgroundColor = hexToRgba(activeRoomTheme.accentColor, useLightCard ? 0.14 : 0.2);
        unoccupiedIconWrap.style.borderColor = hexToRgba(activeRoomTheme.accentColor, 0.4);
        unoccupiedIconWrap.style.color = activeRoomTheme.cardText || (useLightCard ? '#1c1f24' : '#ffffff');
      } else {
        unoccupiedIconWrap.style.backgroundColor = '';
        unoccupiedIconWrap.style.borderColor = '';
        unoccupiedIconWrap.style.color = '';
      }
    }
    if (unoccupiedTitle) {
      unoccupiedTitle.className = useLightCard
        ? 'text-3xl sm:text-5xl font-extrabold tracking-tight text-[#1C1F24]'
        : 'text-3xl sm:text-5xl font-extrabold tracking-tight text-white';
      unoccupiedTitle.style.color = activeRoomTheme ? (activeRoomTheme.cardText || '') : '';
    }
    if (unoccupiedSubtitle) {
      unoccupiedSubtitle.className = useLightCard
        ? 'text-sm sm:text-base font-medium text-[#5B6270]'
        : 'text-sm sm:text-base font-medium text-slate-400';
      unoccupiedSubtitle.style.color = activeRoomTheme ? (activeRoomTheme.cardMutedText || '') : '';
      unoccupiedSubtitle.textContent = isOverrideException && dateException.label
        ? dateException.label
        : 'No class in session right now';
    }
  } else if (current && current.cancelled) {
    if (currentClassContent) currentClassContent.classList.remove('hidden');
    if (unoccupiedStateBox) unoccupiedStateBox.classList.add('hidden');
    currentHeading.textContent = 'Current Class';
    statusText.textContent = 'Cancelled';
    statusIndicator.className = 'w-2.5 h-2.5 rounded-full bg-rose-400';
    cancelledPill.classList.remove('hidden');
    upNextCountdown.classList.add('hidden');
    progressWrap.classList.add('hidden');
    currentClassEl.textContent = current.title;
    currentClassEl.style.color = '';
    currentClassEl.className = useLightCard
      ? 'text-2xl sm:text-4xl font-bold text-rose-700 line-through mb-3'
      : 'text-2xl sm:text-4xl font-bold text-rose-300 line-through mb-3';
    document.getElementById('currentWindow').textContent = `${formatTime12h(current.start)} – ${formatTime12h(current.end)}`;
    document.getElementById('currentLeader').textContent = current.leader || '—';
  } else if (current) {
    if (currentClassContent) currentClassContent.classList.remove('hidden');
    if (unoccupiedStateBox) unoccupiedStateBox.classList.add('hidden');
    currentHeading.textContent = 'Current Class';
    statusText.textContent = 'In Session';
    statusIndicator.className = 'w-2.5 h-2.5 rounded-full bg-emerald-300 animate-pulse';
    cancelledPill.classList.add('hidden');
    upNextCountdown.classList.add('hidden');
    currentClassEl.textContent = current.title;
    currentClassEl.className = useLightCard
      ? 'text-2xl sm:text-4xl font-bold text-[#1C1F24] mb-3'
      : 'text-2xl sm:text-4xl font-bold text-white mb-3';
    currentClassEl.style.color = activeRoomTheme ? (activeRoomTheme.cardText || '') : '';
    document.getElementById('currentWindow').textContent = `${formatTime12h(current.start)} – ${formatTime12h(current.end)}`;
    document.getElementById('currentLeader').textContent = current.leader || '—';

    const startM = hhmmToMinutes(current.start);
    const endM = hhmmToMinutes(current.end);
    const totalM = Math.max(1, endM - startM);
    const elapsedM = Math.max(0, Math.min(totalM, nowMins - startM));
    const remainM = Math.max(0, endM - nowMins);
    const pct = Math.round((elapsedM / totalM) * 100);
    progressWrap.classList.remove('hidden');
    progressTrack.className = useLightCard
      ? 'w-full h-3 rounded-full bg-[#E7E3DC] overflow-hidden'
      : 'w-full h-3 rounded-full bg-slate-700/80 overflow-hidden';
    progressBar.style.width = `${pct}%`;
    progressBar.style.backgroundColor = effectiveAccentBg;
    progressText.className = useLightCard
      ? 'text-xs sm:text-sm font-semibold text-[#5B6270] tabular-nums'
      : 'text-xs sm:text-sm font-semibold text-slate-400 tabular-nums';
    progressText.style.color = activeRoomTheme ? (activeRoomTheme.cardMutedText || '') : '';
    progressText.textContent = remainM <= 5 ? 'Ending soon' : `${remainM} min left`;
  } else {
    if (currentClassContent) currentClassContent.classList.remove('hidden');
    if (unoccupiedStateBox) unoccupiedStateBox.classList.add('hidden');
    currentHeading.textContent = 'Starting Soon';
    statusText.textContent = 'Up Next';
    statusIndicator.className = 'w-2.5 h-2.5 rounded-full bg-amber-300 animate-pulse';
    cancelledPill.classList.add('hidden');
    upNextCountdown.textContent = `Starts in ${minsUntilNext} min`;
    upNextCountdown.classList.remove('hidden');
    progressWrap.classList.add('hidden');
    currentClassEl.textContent = next.title;
    currentClassEl.className = useLightCard
      ? 'text-2xl sm:text-4xl font-bold text-[#1C1F24] mb-3'
      : 'text-2xl sm:text-4xl font-bold text-white mb-3';
    currentClassEl.style.color = activeRoomTheme ? (activeRoomTheme.cardText || '') : '';
    document.getElementById('currentWindow').textContent = `${formatTime12h(next.start)} – ${formatTime12h(next.end)}`;
    document.getElementById('currentLeader').textContent = next.leader || '—';
  }

  if (afterNext) {
    document.getElementById('nextClass').textContent = afterNext.title;
    document.getElementById('nextWindow').textContent = `${formatTime12h(afterNext.start)} – ${formatTime12h(afterNext.end)}`;
  } else {
    document.getElementById('nextClass').textContent = isClosedException
      ? 'Closed today'
      : (showUpNextHero ? 'Last class today' : 'No more classes today');
    document.getElementById('nextWindow').textContent = '';
  }
  updateDisplayFooter();
}

function renderScheduleTable() {
  const tbody = document.getElementById('scheduleTableBody');
  tbody.replaceChildren();
  const today = getChurchTodayStr();
  const activeRows = scheduleList.filter(item => !isClassArchived(item, today));
  const archivedCount = scheduleList.length - activeRows.length;
  document.getElementById('tableCount').textContent = archivedCount > 0
    ? `${activeRows.length} active (${archivedCount} archived)`
    : `${activeRows.length} rows`;
  activeRows.forEach(item => {
    const room = item.room ? (roomsMap[item.room] || { name: `Room ${item.room}` }) : { name: 'Unassigned' };
    const theme = getTheme(item.ageGroupId);
    const tr = el('tr', { className: 'hover:bg-slate-800/40' }, [
      el('td', { className: 'px-4 py-3 font-medium text-white', text: room.name }),
      el('td', { className: 'px-4 py-3' }, [
        el('span', {
          className: 'px-2 py-0.5 rounded-full text-xs font-semibold',
          style: { backgroundColor: theme.badgeBg, color: theme.badgeText },
          text: theme.label
        })
      ]),
      el('td', { className: 'px-4 py-3', text: item.day }),
      el('td', { className: 'px-4 py-3 whitespace-nowrap', text: `${formatTime12h(item.start)} – ${formatTime12h(item.end)}` }),
      el('td', { className: 'px-4 py-3 whitespace-nowrap text-xs text-slate-400', text: formatClassDateRange(item) }),
      el('td', { className: 'px-4 py-3 font-medium text-slate-100', text: item.title }),
      el('td', { className: 'px-4 py-3', text: item.leader || '—' })
    ]);
    tbody.appendChild(tr);
  });
}

function showAdminToast(msg, opts = {}) {
  const toast = document.getElementById('adminToast');
  const textEl = document.getElementById('adminToastText');
  const undoBtn = document.getElementById('adminUndoBtn');
  textEl.textContent = msg;
  activeUndoAction = opts.onUndo || null;
  undoBtn.classList.toggle('hidden', !activeUndoAction);

  toast.className = opts.isError
    ? 'rounded-xl px-4 py-2.5 text-sm font-medium bg-rose-500/15 text-rose-300 border border-rose-500/30 flex items-center justify-between gap-3'
    : 'rounded-xl px-4 py-2.5 text-sm font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 flex items-center justify-between gap-3';
  toast.classList.remove('hidden');

  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toast.classList.add('hidden');
    activeUndoAction = null;
  }, opts.onUndo ? 8000 : 3500);
}

let activeAdminSubTab = 'rooms';
let activeClassListTab = 'active';
let ageGroupsWithUsage = [];
let curatedPalette = [
  { name: 'Indigo', hex: '#4338ca' },
  { name: 'Teal', hex: '#0f766e' },
  { name: 'Sky Blue', hex: '#0369a1' },
  { name: 'Emerald', hex: '#047857' },
  { name: 'Amber', hex: '#b45309' },
  { name: 'Purple', hex: '#7e22ce' },
  { name: 'Raspberry', hex: '#be185d' },
  { name: 'Royal Blue', hex: '#1d4ed8' },
  { name: 'Crimson', hex: '#b91c1c' },
  { name: 'Slate', hex: '#475569' }
];
let agPreviewLight = false;
let activeSwapClassId = null;
let activeArchiveClassId = null;
let activeUnarchiveClassId = null;
let activeRecoveryUserId = null;
let activeResetToken = null;
let pendingDeleteAgeGroupId = null;
let adminUsersCache = [];
let smtpConfigured = false;
let emailProvider = null;
let resetTtlMinutes = 60;
let lastCreatedUserHandoff = '';
let createEndDateManuallyEdited = false;

function generateStrongTempPassword() {
  const words = [
    'Cedar', 'River', 'Olive', 'Grace', 'Harbor', 'Maple',
    'Summit', 'Creek', 'Meadow', 'Anchor', 'Beacon', 'Valley',
    'Timber', 'Bridge', 'Garden', 'Brook', 'Pine', 'Stone'
  ];
  const symbols = ['!', '#', '@', '$', '%', '&'];
  const buf = new Uint32Array(4);
  if (window.crypto && window.crypto.getRandomValues) {
    window.crypto.getRandomValues(buf);
  } else {
    for (let i = 0; i < 4; i++) buf[i] = Math.floor(Math.random() * 1e9);
  }
  const w1 = words[buf[0] % words.length];
  let w2 = words[buf[1] % words.length];
  if (w2 === w1) w2 = words[(buf[1] + 1) % words.length];
  const digits = String(1000 + (buf[2] % 9000));
  const sym = symbols[buf[3] % symbols.length];
  return `${w1}-${w2}-${digits}${sym}`;
}

function syncCreateClassDateDefaults(force = false) {
  const startEl = document.getElementById('newClassStartDate');
  const endEl = document.getElementById('newClassEndDate');
  const contEl = document.getElementById('newClassContinuous');
  const dayEl = document.getElementById('newClassDay');
  if (!startEl || !endEl || !contEl || !dayEl) return;

  const today = getChurchTodayStr();
  if (force || !startEl.value) {
    startEl.value = today;
  }
  if (force) {
    createEndDateManuallyEdited = false;
    contEl.checked = false;
  }
  if (contEl.checked) {
    endEl.value = '';
    endEl.disabled = true;
  } else {
    endEl.disabled = false;
    if (force || !createEndDateManuallyEdited || !endEl.value) {
      endEl.value = computeDefaultEndDate(startEl.value || today, dayEl.value || 'Sunday');
    }
  }
}

function resetNoAutofillInputs(container) {
  if (!container) return;
  container.querySelectorAll('[data-no-autofill]').forEach(inp => {
    inp.value = '';
    inp.setAttribute('readonly', 'readonly');
  });
}

function setupNoAutofillGuards() {
  document.querySelectorAll('[data-no-autofill]').forEach(inp => {
    const unlockInput = () => {
      if (inp.hasAttribute('readonly')) inp.removeAttribute('readonly');
    };
    inp.addEventListener('focus', unlockInput);
    inp.addEventListener('pointerdown', unlockInput);
  });
}

function hexToLuminance(hex) {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(String(hex || '').trim());
  if (!m) return 0;
  const rgb = [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)].map(v => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
}

function calcContrastRatio(hex1, hex2) {
  const l1 = hexToLuminance(hex1);
  const l2 = hexToLuminance(hex2);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return Math.round(((lighter + 0.05) / (darker + 0.05)) * 100) / 100;
}

function pickAutoTextColor(bgHex) {
  return calcContrastRatio(bgHex, '#ffffff') >= calcContrastRatio(bgHex, '#0f172a') ? '#ffffff' : '#0f172a';
}

function switchAdminSubTab(subTab) {
  activeAdminSubTab = subTab;
  document.getElementById('adminSubRooms').classList.toggle('hidden', subTab !== 'rooms');
  document.getElementById('adminSubClasses').classList.toggle('hidden', subTab !== 'classes');
  document.getElementById('adminSubThemes').classList.toggle('hidden', subTab !== 'themes');
  document.getElementById('adminSubDates').classList.toggle('hidden', subTab !== 'dates');
  document.getElementById('adminSubAgeGroups').classList.toggle('hidden', subTab !== 'agegroups');
  document.getElementById('adminSubSettings').classList.toggle('hidden', subTab !== 'settings');

  const map = {
    rooms: 'subTabRooms',
    classes: 'subTabClasses',
    themes: 'subTabThemes',
    dates: 'subTabDates',
    agegroups: 'subTabAgeGroups',
    settings: 'subTabSettings'
  };
  for (const [k, btnId] of Object.entries(map)) {
    const btn = document.getElementById(btnId);
    if (!btn) continue;
    btn.className = k === subTab
      ? 'px-3.5 py-1.5 rounded-lg text-xs sm:text-sm font-semibold bg-indigo-600 text-white transition'
      : 'px-3.5 py-1.5 rounded-lg text-xs sm:text-sm font-semibold bg-slate-800 text-slate-300 hover:text-white border border-slate-700 transition';
  }

  if (subTab === 'agegroups') fetchAgeGroupsDetailed();
  if (subTab === 'classes') syncCreateClassDateDefaults(false);
  if (subTab === 'themes') fetchThemesDetailed();
  if (subTab === 'dates') {
    syncExceptionFormDefaults();
    renderDatesAndNoticesPanel();
  }
  if (subTab === 'settings') {
    renderSettingsControls();
    resetNoAutofillInputs(document.getElementById('createUserForm'));
    fetchAdminUsers();
    fetchAuditLog();
  }
}

function renderSettingsControls() {
  const isLight = (appSettings && appSettings.theme) === 'light';
  const darkBtn = document.getElementById('themeDarkBtn');
  const lightBtn = document.getElementById('themeLightBtn');
  if (darkBtn && lightBtn) {
    darkBtn.className = !isLight
      ? 'px-4 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 text-white transition'
      : 'px-4 py-1.5 rounded-lg text-xs font-semibold text-slate-300 hover:text-white transition';
    lightBtn.className = isLight
      ? 'px-4 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 text-white transition'
      : 'px-4 py-1.5 rounded-lg text-xs font-semibold text-slate-300 hover:text-white transition';
  }
  const tzSel = document.getElementById('churchTzSelect');
  if (tzSel && appSettings && appSettings.timezone) {
    if ([...tzSel.options].some(o => o.value === appSettings.timezone)) {
      tzSel.value = appSettings.timezone;
    }
  }
  const logoChk = document.getElementById('showLogoCheck');
  if (logoChk) logoChk.checked = appSettings.showLogo !== false;
  renderOvernightControls();
}

function updateOvernightLiveStatusUI() {
  const badge = document.getElementById('overnightLiveStatusBadge');
  const info = document.getElementById('overnightOverrideInfo');
  const resumeBtn = document.getElementById('overnightResumeBtn');
  if (!badge || !info || !resumeBtn) return;

  const cfg = getOvernightConfig();
  const live = getLiveChurchDayAndTime();
  const state = isOvernightBlackoutActive(cfg, live.day, live.time);
  const overrideActive = state.reason === 'override_awake' || state.reason === 'override_blackout';

  resumeBtn.classList.toggle('hidden', !overrideActive);
  if (overrideActive) {
    const untilTxt = cfg.overrideUntil ? `until ${formatTimestampShort(cfg.overrideUntil)}` : 'until cleared';
    if (state.reason === 'override_awake') {
      badge.textContent = 'Override: Screens Awake';
      badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
      info.textContent = `Admin override active — all screens kept awake ${untilTxt}.`;
    } else {
      badge.textContent = 'Override: Screens Blanked';
      badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-amber-500/20 text-amber-300 border-amber-500/40';
      info.textContent = `Admin override active — all kiosk screens blanked ${untilTxt}.`;
    }
  } else if (!cfg.enabled) {
    badge.textContent = 'Schedule Off';
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-slate-800 text-slate-300 border-slate-700';
    info.textContent = 'Overnight schedule is off. Use immediate override anytime to wake or blank screens.';
  } else if (state.active) {
    badge.textContent = 'Blackout Active Now';
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-amber-500/20 text-amber-300 border-amber-500/40';
    info.textContent = `Following weekly schedule (${live.day} ${formatTime12h(live.time)}). Kiosk screens are currently black.`;
  } else {
    badge.textContent = 'Screens Awake (Scheduled)';
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
    info.textContent = `Following weekly schedule (${live.day} ${formatTime12h(live.time)}). Kiosk screens are currently displaying.`;
  }
}

function renderOvernightControls() {
  const cfg = getOvernightConfig();
  const enabledCheck = document.getElementById('overnightEnabledCheck');
  if (enabledCheck) enabledCheck.checked = Boolean(cfg.enabled);

  const tbody = document.getElementById('overnightDaysBody');
  if (tbody) {
    tbody.replaceChildren();
    DAYS_OF_WEEK.forEach(day => {
      const entry = cfg.days[day] || DEFAULT_OVERNIGHT_DAYS[day];
      const chk = el('input', {
        type: 'checkbox',
        'data-overnight-day-enabled': day,
        className: 'accent-indigo-500'
      });
      chk.checked = Boolean(entry.enabled);

      const startInput = el('input', {
        type: 'time',
        value: entry.start,
        'data-overnight-day-start': day,
        className: 'bg-slate-800 text-slate-100 text-xs sm:text-sm rounded-lg px-2.5 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-40'
      });
      const endInput = el('input', {
        type: 'time',
        value: entry.end,
        'data-overnight-day-end': day,
        className: 'bg-slate-800 text-slate-100 text-xs sm:text-sm rounded-lg px-2.5 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-40'
      });
      if (!entry.enabled) {
        startInput.disabled = true;
        endInput.disabled = true;
      }

      const windowSpan = el('span', {
        'data-overnight-day-window': day,
        className: entry.enabled ? 'text-xs text-slate-300 font-medium' : 'text-xs text-slate-500',
        text: formatOvernightWindowLabel(day, entry.enabled, entry.start, entry.end)
      });

      tbody.appendChild(
        el('tr', { className: 'hover:bg-slate-800/35' }, [
          el('td', { className: 'px-3 py-2.5 whitespace-nowrap' }, [
            el('label', { className: 'inline-flex items-center gap-2 font-semibold text-white cursor-pointer' }, [
              chk,
              el('span', { text: day })
            ])
          ]),
          el('td', { className: 'px-3 py-2 whitespace-nowrap' }, [startInput]),
          el('td', { className: 'px-3 py-2 whitespace-nowrap' }, [endInput]),
          el('td', { className: 'px-3 py-2.5 whitespace-nowrap' }, [windowSpan])
        ])
      );
    });
  }
  updateOvernightLiveStatusUI();
}

function renderAgeGroupPreview() {
  const label = document.getElementById('agLabelInput').value.trim() || 'Age Group';
  const bgRaw = document.getElementById('agColorHex').value.trim();
  const bg = /^#[0-9a-f]{6}$/i.test(bgRaw) ? bgRaw : '#4338ca';
  const autoText = document.getElementById('agAutoTextCheck').checked;
  document.getElementById('agCustomTextWrap').classList.toggle('hidden', autoText);
  const customText = document.getElementById('agTextHex').value.trim();
  const fg = autoText ? pickAutoTextColor(bg) : (/^#[0-9a-f]{6}$/i.test(customText) ? customText : '#ffffff');

  const ratio = calcContrastRatio(bg, fg);
  const badge = document.getElementById('agContrastBadge');
  if (ratio >= 7.0) {
    badge.textContent = `Contrast ${ratio}:1 · WCAG AAA`;
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
  } else if (ratio >= 4.5) {
    badge.textContent = `Contrast ${ratio}:1 · WCAG AA`;
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
  } else {
    badge.textContent = `Contrast ${ratio}:1 · Low Contrast (< 4.5:1)`;
    badge.className = 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-amber-500/15 text-amber-300 border-amber-500/30';
  }

  const miniBanner = document.getElementById('agMiniBanner');
  miniBanner.style.backgroundColor = bg;
  miniBanner.style.color = fg;
  document.getElementById('agMiniBadge').textContent = label;

  const miniBody = document.getElementById('agMiniBody');
  const miniFrame = document.getElementById('agMiniFrame');
  if (agPreviewLight) {
    miniFrame.className = 'rounded-2xl overflow-hidden border border-stone-300 shadow-lg bg-[#FAF8F4]';
    miniBody.className = 'p-4 space-y-2 bg-[#FAF8F4] text-[#1C1F24]';
  } else {
    miniFrame.className = 'rounded-2xl overflow-hidden border border-slate-700 shadow-lg bg-slate-900';
    miniBody.className = 'p-4 space-y-2 bg-slate-900 text-white';
  }
}

function renderPaletteSwatches() {
  const container = document.getElementById('agPaletteSwatches');
  if (!container) return;
  container.replaceChildren();
  curatedPalette.forEach(p => {
    const btn = el('button', {
      type: 'button',
      title: `${p.name} (${p.hex})`,
      'data-palette-hex': p.hex,
      className: 'w-7 h-7 rounded-full border-2 border-white/30 hover:scale-110 transition cursor-pointer',
      style: { backgroundColor: p.hex }
    });
    container.appendChild(btn);
  });
}

function resetAgeGroupForm() {
  document.getElementById('agEditId').value = '';
  document.getElementById('agFormHeading').textContent = 'Create Age Group';
  document.getElementById('agSubmitBtn').textContent = 'Create Age Group';
  document.getElementById('agResetFormBtn').classList.add('hidden');
  document.getElementById('agLabelInput').value = '';
  document.getElementById('agColorPicker').value = '#4338ca';
  document.getElementById('agColorHex').value = '#4338ca';
  document.getElementById('agAutoTextCheck').checked = true;
  document.getElementById('agTextPicker').value = '#ffffff';
  document.getElementById('agTextHex').value = '#ffffff';
  document.getElementById('agIsDefaultCheck').checked = false;
  document.getElementById('agAliasesInput').value = '';
  renderAgeGroupPreview();
}

function populateAgeGroupFormForEdit(ag) {
  document.getElementById('agEditId').value = ag.id;
  document.getElementById('agFormHeading').textContent = `Edit Age Group — ${ag.label}`;
  document.getElementById('agSubmitBtn').textContent = 'Save Age Group';
  document.getElementById('agResetFormBtn').classList.remove('hidden');
  document.getElementById('agLabelInput').value = ag.label;
  document.getElementById('agColorPicker').value = ag.bannerBg;
  document.getElementById('agColorHex').value = ag.bannerBg;
  const autoText = ag.bannerText.toLowerCase() === pickAutoTextColor(ag.bannerBg).toLowerCase();
  document.getElementById('agAutoTextCheck').checked = autoText;
  document.getElementById('agTextPicker').value = ag.bannerText;
  document.getElementById('agTextHex').value = ag.bannerText;
  document.getElementById('agIsDefaultCheck').checked = Boolean(ag.isDefault);
  document.getElementById('agAliasesInput').value = (ag.aliases || []).join(', ');
  renderAgeGroupPreview();
}

async function fetchAgeGroupsDetailed() {
  try {
    const res = await fetch('/api/age-groups');
    if (!res.ok) return;
    const data = await res.json();
    ageGroupsWithUsage = data.ageGroups || [];
    if (data.palette && data.palette.length) curatedPalette = data.palette;
    renderPaletteSwatches();
    renderAgeGroupsTable();
    renderAgeGroupPreview();
  } catch (err) {}
}

function renderAgeGroupsTable() {
  const tbody = document.getElementById('adminAgeGroupsBody');
  if (!tbody) return;
  tbody.replaceChildren();
  const list = ageGroupsWithUsage.length ? ageGroupsWithUsage : ageGroups;
  list.forEach((ag, idx) => {
    const ratio = ag.contrastRatio || calcContrastRatio(ag.bannerBg, ag.bannerText);
    const upBtn = el('button', {
      type: 'button',
      'data-ag-move': ag.id,
      'data-ag-dir': '-1',
      className: 'px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-30 text-xs border border-slate-700',
      text: '↑'
    });
    if (idx === 0) upBtn.disabled = true;

    const downBtn = el('button', {
      type: 'button',
      'data-ag-move': ag.id,
      'data-ag-dir': '1',
      className: 'px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-30 text-xs border border-slate-700',
      text: '↓'
    });
    if (idx === list.length - 1) downBtn.disabled = true;

    const labelNodes = [
      el('span', { className: 'w-4 h-4 rounded-full border border-white/25 inline-block', style: { backgroundColor: ag.bannerBg } }),
      el('span', { className: 'font-semibold text-white', text: ag.label }),
      el('span', { className: 'font-mono text-xs text-slate-400', text: ag.bannerBg })
    ];
    if (ag.isDefault) {
      labelNodes.push(el('span', { className: 'px-1.5 py-0.5 rounded text-[10px] font-bold uppercase bg-indigo-500/20 text-indigo-300', text: 'Default' }));
    }

    const tr = el('tr', { className: 'hover:bg-slate-800/40' }, [
      el('td', { className: 'px-4 py-3 whitespace-nowrap' }, [
        el('div', { className: 'flex items-center gap-1' }, [upBtn, downBtn])
      ]),
      el('td', { className: 'px-4 py-3 whitespace-nowrap' }, [
        el('div', { className: 'flex items-center gap-2' }, labelNodes)
      ]),
      el('td', { className: 'px-4 py-3 whitespace-nowrap text-xs' }, [
        el('span', {
          className: `px-2 py-0.5 rounded font-semibold ${ratio >= 4.5 ? 'bg-emerald-500/15 text-emerald-300' : 'bg-amber-500/15 text-amber-300'}`,
          text: `${ratio}:1`
        })
      ]),
      el('td', { className: 'px-4 py-3 text-xs text-slate-400', text: (ag.aliases || []).join(', ') || '—' }),
      el('td', { className: 'px-4 py-3 whitespace-nowrap text-xs text-slate-300', text: `${ag.classCount ?? 0} classes · ${ag.roomCount ?? 0} rooms` }),
      el('td', { className: 'px-4 py-3 text-right whitespace-nowrap' }, [
        el('div', { className: 'inline-flex items-center gap-1.5' }, [
          el('button', {
            type: 'button',
            'data-ag-edit': ag.id,
            className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-indigo-600 text-slate-200 hover:text-white border border-slate-700 transition',
            text: 'Edit'
          }),
          el('button', {
            type: 'button',
            'data-ag-delete': ag.id,
            className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-rose-600/15 hover:bg-rose-600/30 text-rose-300 border border-rose-500/30 transition',
            text: 'Delete'
          })
        ])
      ])
    ]);
    tbody.appendChild(tr);
  });
}

function openSwapModal(classId) {
  const item = scheduleList.find(c => c.id === classId);
  if (!item) return;
  const today = getChurchTodayStr();
  activeSwapClassId = classId;
  document.getElementById('swapError').classList.add('hidden');
  document.getElementById('swapClassSummary').textContent =
    `${item.title} · ${item.day} ${formatTime12h(item.start)}–${formatTime12h(item.end)} (Currently: ${item.room ? `Room ${item.room}` : 'Unassigned'})`;

  const roomSel = document.getElementById('swapTargetRoomSelect');
  roomSel.replaceChildren(el('option', { value: '', text: 'Unassigned (No Room)' }));
  roomsList.forEach(r => {
    if (r.id === item.room) return;
    const busy = scheduleList.find(
      c => c.id !== item.id && !c.cancelled && !isClassArchived(c, today) && c.room === r.id && c.day === item.day && c.start < item.end && c.end > item.start && dateRangesOverlap(c.startDate, c.endDate, item.startDate, item.endDate)
    );
    const status = busy ? `Busy: ${busy.title}` : 'Free';
    roomSel.appendChild(el('option', { value: r.id, text: `${r.name} (${status})` }));
  });

  const exSel = document.getElementById('swapExchangeClassSelect');
  exSel.replaceChildren();
  scheduleList.filter(c => c.id !== item.id && !isClassArchived(c, today) && c.room !== item.room).forEach(c => {
    exSel.appendChild(el('option', {
      value: String(c.id),
      text: `${c.room ? `Room ${c.room}` : 'Unassigned'} — ${c.title} (${c.day} ${formatTime12h(c.start)})`
    }));
  });

  document.querySelector('input[name="swapAction"][value="move"]').checked = true;
  document.getElementById('swapTargetRoomWrap').classList.remove('hidden');
  document.getElementById('swapExchangeWrap').classList.add('hidden');
  document.getElementById('swapModal').classList.remove('hidden');
}

function openArchiveModal(classId) {
  const item = scheduleList.find(c => c.id === classId);
  if (!item) return;
  activeArchiveClassId = classId;
  document.getElementById('archiveClassError').classList.add('hidden');
  document.getElementById('archiveClassSummary').textContent =
    `${item.title} · ${item.room ? `Room ${item.room}` : 'Unassigned'} · ${item.day} ${formatTime12h(item.start)}–${formatTime12h(item.end)}`;
  document.getElementById('archiveEndDateInput').value = getChurchTodayStr();
  document.getElementById('archiveClassModal').classList.remove('hidden');
}

function openUnarchiveModal(classId) {
  const item = scheduleList.find(c => c.id === classId);
  if (!item) return;
  activeUnarchiveClassId = classId;
  const today = getChurchTodayStr();
  document.getElementById('unarchiveClassError').classList.add('hidden');
  document.getElementById('unarchiveClassSummary').textContent =
    `${item.title} · ${item.room ? `Room ${item.room}` : 'Unassigned'} · ${item.day} ${formatTime12h(item.start)}–${formatTime12h(item.end)}`;
  const contCheck = document.getElementById('unarchiveContinuousCheck');
  const endInput = document.getElementById('unarchiveEndDateInput');
  contCheck.checked = false;
  endInput.disabled = false;
  endInput.value = (item.endDate && item.endDate >= today)
    ? item.endDate
    : computeDefaultEndDate(today, item.day);
  document.getElementById('unarchiveClassModal').classList.remove('hidden');
}

function openRecoveryLinkModal(userId) {
  const u = adminUsersCache.find(item => item.id === userId);
  if (!u) return;
  activeRecoveryUserId = userId;
  document.getElementById('recoveryError').classList.add('hidden');
  document.getElementById('recoveryResultBox').classList.add('hidden');
  document.getElementById('recoveryUserSummary').textContent =
    `${u.displayName} (@${u.username}) · ${roleLabel(u.role)}`;
  document.getElementById('recoveryTtlText').textContent = String(resetTtlMinutes || 60);

  const lockNotice = document.getElementById('recoveryLockoutNotice');
  if (u.isLockedOut) {
    const mins = Math.max(1, Math.ceil((u.retryAfterSeconds || 60) / 60));
    lockNotice.textContent = `Account is currently locked out (${mins} min remaining after ${u.failedAttempts || 0} failed attempts). Generating a recovery link will unlock it immediately.`;
    lockNotice.classList.remove('hidden');
  } else {
    lockNotice.classList.add('hidden');
  }

  const emailInput = document.getElementById('recoveryEmailInput');
  emailInput.value = u.email || '';

  const sendCheck = document.getElementById('recoverySendEmailCheck');
  const sendLabel = document.getElementById('recoverySendEmailLabel');
  if (smtpConfigured) {
    sendCheck.checked = Boolean(u.email);
    const viaLabel = emailProvider === 'resend' ? 'Resend email' : 'SMTP email';
    sendLabel.textContent = `Send one-time recovery link via ${viaLabel}`;
  } else {
    sendCheck.checked = false;
    sendLabel.textContent = 'Send via email (not configured in .env — link will be copyable)';
  }

  document.getElementById('recoverySubmitBtn').textContent = u.isLockedOut
    ? 'Unlock & Generate Recovery Link'
    : 'Generate Recovery Link';
  document.getElementById('recoveryLinkModal').classList.remove('hidden');
}

async function startPasswordRecoveryFlow(token) {
  activeResetToken = token;
  document.getElementById('viewDisplay').classList.add('hidden');
  document.getElementById('viewUpload').classList.add('hidden');
  document.getElementById('viewAdmin').classList.add('hidden');
  document.getElementById('viewLogin').classList.add('hidden');
  document.getElementById('simulatorControls').classList.add('hidden');
  document.getElementById('viewResetPassword').classList.remove('hidden');

  const subtitle = document.getElementById('resetTokenSubtitle');
  const invalidBox = document.getElementById('resetTokenInvalidBox');
  const invalidMsg = document.getElementById('resetTokenInvalidMsg');
  const form = document.getElementById('completeResetForm');
  const errEl = document.getElementById('completeResetError');

  subtitle.textContent = 'Validating your one-time recovery link...';
  invalidBox.classList.add('hidden');
  form.classList.add('hidden');
  errEl.classList.add('hidden');

  try {
    const res = await fetch(`/api/auth/reset-token/${encodeURIComponent(token)}`);
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.valid) {
      subtitle.textContent = 'Recovery link unavailable';
      invalidMsg.textContent = data.error || 'This recovery link is invalid or has expired.';
      invalidBox.classList.remove('hidden');
      return;
    }
    subtitle.textContent = `Account: ${data.displayName} (@${data.username}). Choose a new password to complete recovery.`;
    document.getElementById('resetNewPwdInput').value = '';
    document.getElementById('resetConfirmPwdInput').value = '';
    form.classList.remove('hidden');
  } catch (err) {
    subtitle.textContent = 'Could not validate recovery link';
    invalidMsg.textContent = 'Network error while validating recovery link. Please try again.';
    invalidBox.classList.remove('hidden');
  }
}

function openDeleteAgeModal(groupId, classCount, roomCount) {
  const ag = ageGroupsMap[groupId];
  if (!ag) return;
  pendingDeleteAgeGroupId = groupId;
  document.getElementById('deleteAgeSummary').textContent =
    `"${ag.label}" is currently used by ${classCount} class(es) and ${roomCount} room(s). Select another age group to reassign them atomically before deleting.`;
  const sel = document.getElementById('deleteAgeReassignSelect');
  sel.replaceChildren();
  ageGroups.filter(g => g.id !== groupId).forEach(g => {
    sel.appendChild(el('option', { value: g.id, text: g.label }));
  });
  document.getElementById('deleteAgeModal').classList.remove('hidden');
}

const selectedAdminRoomIds = new Set();

function updateRoomOccupancyBar() {
  for (const rid of [...selectedAdminRoomIds]) {
    if (!roomsMap[rid]) selectedAdminRoomIds.delete(rid);
  }
  const total = roomsList.length;
  const unoccCount = roomsList.filter(r => r.forceUnoccupied).length;
  const selCount = selectedAdminRoomIds.size;

  const roomsCountBadge = document.getElementById('configuredRoomsCountBadge');
  if (roomsCountBadge) {
    roomsCountBadge.textContent = `${total} room${total === 1 ? '' : 's'}`;
  }

  const countBadge = document.getElementById('unoccupiedCountBadge');
  if (countBadge) {
    countBadge.textContent = `${unoccCount} of ${total} Forced Unoccupied`;
    countBadge.className = unoccCount > 0
      ? 'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-500/20 text-amber-300 border border-amber-500/40'
      : 'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-800 text-slate-300 border border-slate-700';
  }
  const selText = document.getElementById('selectedRoomsCountText');
  if (selText) selText.textContent = selCount > 0 ? `${selCount} selected` : '';

  const clearBtn = document.getElementById('clearSelectedRoomsBtn');
  if (clearBtn) clearBtn.classList.toggle('hidden', selCount === 0);

  const markSelBtn = document.getElementById('markSelectedUnoccupiedBtn');
  const resumeSelBtn = document.getElementById('resumeSelectedRoomsBtn');
  if (markSelBtn) markSelBtn.disabled = selCount === 0;
  if (resumeSelBtn) resumeSelBtn.disabled = selCount === 0;

  const resumeAllBtn = document.getElementById('resumeAllRoomsBtn');
  if (resumeAllBtn) {
    resumeAllBtn.className = unoccCount > 0
      ? 'px-3 py-1.5 rounded-xl text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white transition'
      : 'px-3 py-1.5 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-emerald-600/30 text-slate-200 hover:text-emerald-200 border border-slate-700 transition';
  }
}

function renderAdminPanel() {
  const query = (document.getElementById('adminSearch').value || '').trim().toLowerCase();
  const grid = document.getElementById('adminRoomsGrid');
  grid.replaceChildren();
  updateRoomOccupancyBar();

  const today = getChurchTodayStr();
  roomsList.forEach(room => {
    const id = room.id;
    if (query && !id.toLowerCase().includes(query) && !room.name.toLowerCase().includes(query)) return;
    const displayTheme = getTheme(room.overrideAgeGroupId || room.defaultAgeGroupId);
    const classCount = scheduleList.filter(c => c.room === id && !isClassArchived(c, today)).length;
    const isUnocc = Boolean(room.forceUnoccupied);

    const selectCheck = el('input', {
      type: 'checkbox',
      'data-select-room': id,
      title: `Select ${room.name} for bulk occupancy action`,
      className: 'accent-indigo-500 shrink-0 cursor-pointer'
    });
    selectCheck.checked = selectedAdminRoomIds.has(id);

    const nameInput = el('input', {
      type: 'text',
      'data-name-room': id,
      value: room.name,
      className: 'flex-1 min-w-[130px] bg-slate-800/70 text-white font-bold text-sm rounded-lg px-2.5 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500'
    });

    const ageSelect = el('select', {
      'data-age-room': id,
      className: 'w-full bg-slate-800 text-slate-100 text-sm rounded-lg px-2.5 py-1.5 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500'
    }, [
      el('option', { value: '', text: 'Auto (Use Active Class Age Group)', selected: !room.overrideAgeGroupId }),
      ...ageGroups.map(ag => el('option', {
        value: ag.id,
        text: `Override: ${ag.label}`,
        selected: room.overrideAgeGroupId === ag.id
      }))
    ]);

    const noteInput = el('input', {
      type: 'text',
      'data-note-room': id,
      value: room.note || '',
      placeholder: 'e.g. Moved to Hall B',
      className: 'w-full bg-slate-800 text-slate-100 text-sm rounded-lg px-2.5 py-1.5 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500'
    });

    const headerMetaNodes = [
      selectCheck,
      el('span', { className: 'w-3 h-3 rounded-full shrink-0', style: { backgroundColor: displayTheme.bannerBg } }),
      nameInput,
      el('span', { className: 'text-xs text-slate-400 shrink-0', text: `${classCount} cls` })
    ];
    if (isUnocc) {
      headerMetaNodes.push(
        el('span', {
          className: 'px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wide bg-amber-500/20 text-amber-300 border border-amber-500/40 shrink-0',
          text: 'Unoccupied'
        })
      );
    }

    const card = el('div', {
      className: isUnocc
        ? 'rounded-2xl bg-slate-900 border border-amber-500/45 p-5 space-y-4'
        : 'rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-4'
    }, [
      el('div', { className: 'flex flex-wrap items-center justify-between gap-2' }, [
        el('div', { className: 'flex items-center gap-2 flex-1 min-w-0' }, headerMetaNodes),
        el('div', { className: 'flex flex-wrap items-center gap-1.5' }, [
          el('button', {
            type: 'button',
            'data-toggle-unoccupied': id,
            className: isUnocc
              ? 'text-xs font-semibold px-2.5 py-1.5 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/35 text-emerald-300 border border-emerald-500/40 transition'
              : 'text-xs font-semibold px-2.5 py-1.5 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/30 transition',
            text: isUnocc ? 'Resume' : 'Unoccupied'
          }),
          el('button', {
            type: 'button',
            'data-copy-link': id,
            className: 'text-xs font-semibold px-2 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white border border-slate-700 transition',
            text: 'Copy Link'
          }),
          el('button', {
            type: 'button',
            'data-preview-room': id,
            className: 'text-xs font-semibold px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-indigo-600 text-slate-200 hover:text-white border border-slate-700 transition',
            text: 'Preview'
          }),
          el('button', {
            type: 'button',
            'data-delete-room': id,
            className: 'text-xs font-semibold px-2 py-1.5 rounded-lg bg-rose-600/15 hover:bg-rose-600/30 text-rose-300 border border-rose-500/30 transition',
            text: 'Delete'
          })
        ])
      ]),
      el('div', { className: 'grid grid-cols-1 sm:grid-cols-2 gap-3' }, [
        el('label', { className: 'block text-xs text-slate-400' }, [
          el('span', { className: 'block mb-1', text: 'Age Color Override' }),
          ageSelect
        ]),
        el('label', { className: 'block text-xs text-slate-400' }, [
          el('span', { className: 'block mb-1', text: 'Door Notice (Optional)' }),
          noteInput
        ])
      ])
    ]);
    grid.appendChild(card);
  });

  const activeCount = scheduleList.filter(c => !isClassArchived(c, today)).length;
  const archivedCount = scheduleList.length - activeCount;
  const activeTabBtn = document.getElementById('classViewActiveBtn');
  const archivedTabBtn = document.getElementById('classViewArchivedBtn');
  if (activeTabBtn && archivedTabBtn) {
    activeTabBtn.textContent = `Active (${activeCount})`;
    archivedTabBtn.textContent = `Archived (${archivedCount})`;
    activeTabBtn.className = activeClassListTab === 'active'
      ? 'px-3 py-1 rounded-md text-xs font-semibold bg-indigo-600 text-white transition'
      : 'px-3 py-1 rounded-md text-xs font-semibold text-slate-300 hover:text-white transition';
    archivedTabBtn.className = activeClassListTab === 'archived'
      ? 'px-3 py-1 rounded-md text-xs font-semibold bg-amber-600 text-white transition'
      : 'px-3 py-1 rounded-md text-xs font-semibold text-slate-300 hover:text-white transition';
  }

  const roomFilter = document.getElementById('adminRoomFilter').value;
  const ageFilterEl = document.getElementById('adminAgeFilter');
  const ageFilter = ageFilterEl ? ageFilterEl.value : 'ALL';
  const tbody = document.getElementById('adminClassesBody');
  tbody.replaceChildren();
  const visibleClasses = scheduleList.filter(item => {
    const itemArchived = isClassArchived(item, today);
    if (activeClassListTab === 'active' && itemArchived) return false;
    if (activeClassListTab === 'archived' && !itemArchived) return false;
    if (roomFilter === 'UNASSIGNED' && item.room) return false;
    if (roomFilter !== 'ALL' && roomFilter !== 'UNASSIGNED' && item.room !== roomFilter) return false;
    if (ageFilter !== 'ALL' && item.ageGroupId !== ageFilter) return false;
    return true;
  });

  if (!visibleClasses.length) {
    tbody.appendChild(el('tr', {}, [
      el('td', {
        colspan: '7',
        className: 'px-4 py-6 text-center text-xs text-slate-500',
        text: activeClassListTab === 'archived'
          ? 'No archived classes match the current filter.'
          : 'No active classes match the current filter.'
      })
    ]));
    renderSettingsControls();
    return;
  }

  visibleClasses.forEach(item => {
    const itemArchived = isClassArchived(item, today);
    const isFuture = !itemArchived && item.startDate && item.startDate > today;

    if (itemArchived) {
      const theme = getTheme(item.ageGroupId);
      const statusBadge = item.archived
        ? el('span', { className: 'px-1.5 py-0.5 rounded text-[10px] font-bold uppercase bg-amber-500/20 text-amber-300', text: 'Archived' })
        : el('span', { className: 'px-1.5 py-0.5 rounded text-[10px] font-bold uppercase bg-slate-700 text-slate-300', text: 'Ended' });

      const restoreBtn = el('button', {
        type: 'button',
        'data-open-unarchive': String(item.id),
        className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-600/20 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-600/30 transition',
        text: 'Restore'
      });
      const delBtn = el('button', {
        type: 'button',
        'data-delete-class': String(item.id),
        className: 'px-2 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-rose-600/30 text-slate-400 hover:text-rose-200 border border-slate-700 transition',
        text: 'Del'
      });

      const tr = el('tr', { className: 'bg-slate-900/60 text-slate-400 hover:bg-slate-800/40' }, [
        el('td', { className: 'px-3 py-3 whitespace-nowrap text-xs font-medium text-slate-300', text: item.room || 'Unassigned' }),
        el('td', { className: 'px-3 py-3 whitespace-nowrap' }, [
          el('span', {
            className: 'px-2 py-0.5 rounded-full text-xs font-semibold opacity-80',
            style: { backgroundColor: theme.badgeBg, color: theme.badgeText },
            text: theme.label
          })
        ]),
        el('td', { className: 'px-3 py-3 whitespace-nowrap text-xs' }, [
          el('div', { className: 'font-medium text-slate-300', text: item.day }),
          el('div', { className: 'text-slate-500', text: `${formatTime12h(item.start)} – ${formatTime12h(item.end)}` })
        ]),
        el('td', { className: 'px-3 py-3 whitespace-nowrap text-xs space-y-1' }, [
          el('div', { className: 'text-slate-300', text: formatClassDateRange(item) }),
          el('div', {}, [statusBadge])
        ]),
        el('td', { className: 'px-3 py-3 font-medium text-slate-200', text: item.title }),
        el('td', { className: 'px-3 py-3 text-slate-400', text: item.leader || '—' }),
        el('td', { className: 'px-3 py-3 text-right whitespace-nowrap' }, [
          el('div', { className: 'inline-flex items-center gap-1' }, [restoreBtn, delBtn])
        ])
      ]);
      tbody.appendChild(tr);
      return;
    }

    const roomSelectInline = el('select', {
      'data-edit-room': String(item.id),
      className: 'bg-slate-800/80 text-white text-xs rounded-lg px-2 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500'
    }, [
      el('option', { value: '', text: 'Unassigned', selected: !item.room }),
      ...roomsList.map(r => el('option', { value: r.id, text: r.id, selected: item.room === r.id }))
    ]);

    const classAgeSelect = el('select', {
      'data-edit-age': String(item.id),
      className: 'bg-slate-800/80 text-slate-100 text-xs rounded-lg px-2 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500'
    }, ageGroups.map(ag => el('option', {
      value: ag.id,
      text: ag.label,
      selected: item.ageGroupId === ag.id
    })));

    const isContinuous = !item.endDate;
    const startDateInput = el('input', {
      type: 'date',
      'data-edit-start-date': String(item.id),
      value: item.startDate || '',
      title: 'Start Date',
      className: 'bg-slate-800/80 text-slate-200 text-xs rounded px-1.5 py-0.5 border border-slate-700 focus:outline-none focus:ring-1 focus:ring-indigo-500'
    });
    const endDateInput = el('input', {
      type: 'date',
      'data-edit-end-date': String(item.id),
      value: item.endDate || '',
      title: 'End Date',
      className: 'bg-slate-800/80 text-slate-200 text-xs rounded px-1.5 py-0.5 border border-slate-700 focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:opacity-40'
    });
    if (isContinuous) endDateInput.disabled = true;

    const contCheckbox = el('input', {
      type: 'checkbox',
      'data-edit-continuous': String(item.id),
      className: 'accent-indigo-500'
    });
    contCheckbox.checked = isContinuous;

    const dateCellChildren = [
      el('div', { className: 'flex items-center gap-1' }, [
        el('span', { className: 'text-[10px] text-slate-500 w-7', text: 'Start' }),
        startDateInput
      ]),
      el('div', { className: 'flex items-center gap-1' }, [
        el('span', { className: 'text-[10px] text-slate-500 w-7', text: 'End' }),
        endDateInput
      ]),
      el('label', { className: 'inline-flex items-center gap-1 text-[11px] text-slate-400 cursor-pointer' }, [
        contCheckbox,
        el('span', { text: 'Continuous' })
      ])
    ];
    if (isFuture) {
      dateCellChildren.push(
        el('div', {}, [
          el('span', {
            className: 'inline-block px-1.5 py-0.5 rounded text-[10px] font-semibold bg-indigo-500/20 text-indigo-300',
            text: `Starts ${formatDateShort(item.startDate)}`
          })
        ])
      );
    }

    const titleInput = el('input', {
      type: 'text',
      'data-edit-title': String(item.id),
      value: item.title,
      className: `w-full min-w-[140px] bg-slate-800/80 text-sm rounded-lg px-2.5 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 ${item.cancelled ? 'line-through text-rose-300' : 'text-white'}`
    });

    const leaderInput = el('input', {
      type: 'text',
      'data-edit-leader': String(item.id),
      value: item.leader || '',
      className: 'w-full min-w-[110px] bg-slate-800/80 text-slate-200 text-sm rounded-lg px-2.5 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500'
    });

    const swapBtn = el('button', {
      type: 'button',
      'data-open-swap': String(item.id),
      className: 'px-2 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-indigo-600 text-slate-200 hover:text-white border border-slate-700 transition',
      text: 'Swap'
    });

    const cancelBtn = el('button', {
      type: 'button',
      'data-toggle-cancel': String(item.id),
      className: `px-2 py-1 rounded-lg text-xs font-semibold transition ${item.cancelled ? 'bg-emerald-600/20 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-600/30' : 'bg-rose-600/20 text-rose-300 border border-rose-500/40 hover:bg-rose-600/30'}`,
      text: item.cancelled ? 'Uncancel' : 'Cancel'
    });

    const archiveBtn = el('button', {
      type: 'button',
      'data-open-archive': String(item.id),
      className: 'px-2 py-1 rounded-lg text-xs font-semibold bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/30 transition',
      text: 'Archive'
    });

    const delBtn = el('button', {
      type: 'button',
      'data-delete-class': String(item.id),
      className: 'px-2 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-rose-600/30 text-slate-400 hover:text-rose-200 border border-slate-700 transition',
      text: 'Del'
    });

    const tr = el('tr', { className: item.cancelled ? 'bg-rose-950/20' : 'hover:bg-slate-800/40' }, [
      el('td', { className: 'px-3 py-3 whitespace-nowrap' }, [roomSelectInline]),
      el('td', { className: 'px-3 py-3 whitespace-nowrap' }, [classAgeSelect]),
      el('td', { className: 'px-3 py-3 whitespace-nowrap text-xs' }, [
        el('div', { className: 'font-medium text-slate-200', text: item.day }),
        el('div', { className: 'text-slate-400', text: `${formatTime12h(item.start)} – ${formatTime12h(item.end)}` })
      ]),
      el('td', { className: 'px-3 py-2.5 whitespace-nowrap space-y-1' }, dateCellChildren),
      el('td', { className: 'px-3 py-3' }, [titleInput]),
      el('td', { className: 'px-3 py-3' }, [leaderInput]),
      el('td', { className: 'px-3 py-3 text-right whitespace-nowrap' }, [
        el('div', { className: 'inline-flex items-center gap-1' }, [swapBtn, cancelBtn, archiveBtn, delBtn])
      ])
    ]);
    tbody.appendChild(tr);
  });

  renderSettingsControls();
}

async function fetchAdminUsers() {
  const section = document.getElementById('adminUsersSection');
  if (!currentUser || !isOwnerRole(currentUser.role)) {
    section.classList.add('hidden');
    return;
  }
  section.classList.remove('hidden');
  try {
    const res = await apiFetch('/api/users');
    if (!res.ok) return;
    const data = await res.json();
    smtpConfigured = Boolean(data.smtpConfigured);
    emailProvider = data.emailProvider || null;
    resetTtlMinutes = Number(data.resetTtlMinutes || 60);
    const smtpBadge = document.getElementById('smtpStatusBadge');
    if (smtpBadge) {
      if (smtpConfigured) {
        smtpBadge.textContent = emailProvider === 'resend' ? 'Email: Resend Ready' : 'Email: SMTP Ready';
      } else {
        smtpBadge.textContent = 'Email Not Configured · Copyable Links Only';
      }
      smtpBadge.className = smtpConfigured
        ? 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
        : 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-amber-500/15 text-amber-300 border-amber-500/30';
    }
    renderUsersTable(data.users || []);
  } catch (err) {}
}

function renderUsersTable(users) {
  adminUsersCache = users || [];
  const countBadge = document.getElementById('adminUsersCountBadge');
  if (countBadge) countBadge.textContent = String(adminUsersCache.length);
  const tbody = document.getElementById('adminUsersBody');
  tbody.replaceChildren();
  adminUsersCache.forEach(u => {
    const isSelf = currentUser && currentUser.id === u.id;
    const statusBadges = [
      el('span', {
        className: `px-2 py-0.5 rounded-full text-xs font-semibold ${u.isActive ? 'bg-emerald-500/15 text-emerald-300' : 'bg-slate-700 text-slate-400'}`,
        text: u.isActive ? 'Active' : 'Disabled'
      })
    ];
    if (u.isLockedOut) {
      const mins = Math.max(1, Math.ceil((u.retryAfterSeconds || 60) / 60));
      statusBadges.push(
        el('span', {
          className: 'px-2 py-0.5 rounded-full text-xs font-semibold bg-amber-500/20 text-amber-300 border border-amber-500/30',
          text: `Locked (${mins}m)`
        })
      );
    }
    if (u.mustChangePassword) {
      statusBadges.push(
        el('span', {
          className: 'px-2 py-0.5 rounded-full text-xs font-semibold bg-indigo-500/20 text-indigo-300',
          text: 'Must Change Pwd'
        })
      );
    }

    const actionNodes = [];
    if (isSelf) {
      actionNodes.push(el('span', { className: 'text-xs text-slate-500', text: 'You' }));
    } else {
      if (u.isLockedOut) {
        actionNodes.push(
          el('button', {
            type: 'button',
            'data-unlock-user': String(u.id),
            className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-amber-500/20 hover:bg-amber-500/30 text-amber-200 border border-amber-500/40 transition',
            text: 'Unlock'
          })
        );
      }
      if (u.isActive) {
        actionNodes.push(
          el('button', {
            type: 'button',
            'data-open-recovery': String(u.id),
            className: `px-2.5 py-1 rounded-lg text-xs font-semibold border transition ${u.isLockedOut ? 'bg-indigo-600/30 hover:bg-indigo-600/50 text-indigo-200 border-indigo-500/40' : 'bg-slate-800 hover:bg-indigo-600 text-slate-200 hover:text-white border-slate-700'}`,
            text: u.isLockedOut ? 'Unlock & Recover' : 'Recovery Link'
          })
        );
      }
      actionNodes.push(
        el('button', {
          type: 'button',
          'data-toggle-user-active': String(u.id),
          'data-next-active': u.isActive ? '0' : '1',
          className: `px-2.5 py-1 rounded-lg text-xs font-semibold border transition ${u.isActive ? 'bg-rose-600/15 text-rose-300 border-rose-500/30 hover:bg-rose-600/25' : 'bg-emerald-600/15 text-emerald-300 border-emerald-500/30 hover:bg-emerald-600/25'}`,
          text: u.isActive ? 'Deactivate' : 'Reactivate'
        })
      );
    }

    const userMetaNodes = [
      el('div', { className: 'font-semibold text-white', text: u.displayName }),
      el('div', { className: 'text-xs text-slate-400', text: u.email ? `@${u.username} · ${u.email}` : `@${u.username}` })
    ];

    const tr = el('tr', { className: u.isLockedOut ? 'bg-amber-950/20 hover:bg-amber-950/30' : 'hover:bg-slate-800/40' }, [
      el('td', { className: 'px-4 py-3' }, userMetaNodes),
      el('td', { className: 'px-4 py-3 text-xs uppercase tracking-wide text-indigo-300 font-semibold', text: roleLabel(u.role) }),
      el('td', { className: 'px-4 py-3' }, [
        el('div', { className: 'flex flex-wrap items-center gap-1.5' }, statusBadges)
      ]),
      el('td', { className: 'px-4 py-3 text-xs text-slate-400', text: formatTimestampShort(u.lastLoginAt) }),
      el('td', { className: 'px-4 py-3 text-right whitespace-nowrap' }, [
        el('div', { className: 'inline-flex items-center gap-1.5' }, actionNodes)
      ])
    ]);
    tbody.appendChild(tr);
  });
}

async function fetchAuditLog() {
  if (!isAdminUnlocked) return;
  try {
    const res = await apiFetch('/api/audit?limit=40');
    if (!res.ok) return;
    const data = await res.json();
    renderAuditTable(data.entries || []);
  } catch (err) {}
}

function renderAuditTable(entries) {
  const countBadge = document.getElementById('auditCountBadge');
  if (countBadge) countBadge.textContent = String((entries || []).length);
  const tbody = document.getElementById('adminAuditBody');
  tbody.replaceChildren();
  if (!entries.length) {
    tbody.appendChild(el('tr', {}, [
      el('td', { colspan: '5', className: 'px-4 py-4 text-center text-slate-500', text: 'No audit events recorded yet.' })
    ]));
    return;
  }
  entries.forEach(entry => {
    const target = entry.targetType ? `${entry.targetType}:${entry.targetId}` : (entry.targetId || '—');
    const tr = el('tr', { className: 'hover:bg-slate-800/40' }, [
      el('td', { className: 'px-4 py-2.5 whitespace-nowrap text-slate-400', text: formatTimestampShort(entry.timestamp) }),
      el('td', { className: 'px-4 py-2.5 font-medium text-white', text: entry.username || '—' }),
      el('td', { className: 'px-4 py-2.5 font-mono text-xs text-indigo-300', text: entry.action }),
      el('td', { className: 'px-4 py-2.5 text-slate-300', text: target }),
      el('td', { className: 'px-4 py-2.5 text-slate-400 font-mono text-xs', text: entry.actorIp || '—' })
    ]);
    tbody.appendChild(tr);
  });
}

function openPasswordModal(forced = false) {
  const modal = document.getElementById('passwordModal');
  document.getElementById('mustChangeBanner').classList.toggle('hidden', !forced);
  document.getElementById('closePasswordModalBtn').classList.toggle('hidden', forced);
  document.getElementById('changePwdError').classList.add('hidden');
  document.getElementById('currentPwdInput').value = '';
  document.getElementById('newPwdInput').value = '';
  modal.classList.remove('hidden');
}

function closePasswordModal() {
  document.getElementById('passwordModal').classList.add('hidden');
}

function updateThemeColorMeta() {
  const meta = document.querySelector('meta[name="theme-color"]');
  if (!meta) return;
  if (isOvernightBlackoutRendered) {
    meta.setAttribute('content', '#000000');
    return;
  }
  meta.setAttribute('content', isKioskMode ? (lastRenderedBannerBg || '#1e293b') : '#1e293b');
}

function setKioskMode(enabled, opts = {}) {
  isKioskMode = Boolean(enabled);
  if (isKioskMode) switchTab('display');
  document.body.classList.toggle('kiosk-mode', isKioskMode);
  document.getElementById('topHeader').classList.toggle('hidden', isKioskMode);
  const hideExit = opts.hideExit !== undefined ? Boolean(opts.hideExit) : isUrlKiosk;
  document.getElementById('exitKioskBtn').classList.toggle('hidden', !isKioskMode || hideExit);
  renderDisplay();
  updateThemeColorMeta();
}

function setLiveClock(enabled) {
  useLiveClock = enabled;
  const btn = document.getElementById('liveClockBtn');
  const daySelect = document.getElementById('daySelect');
  const timeSelect = document.getElementById('timeSelect');
  btn.textContent = enabled ? 'Live Clock: On' : 'Live Clock: Off';
  btn.className = enabled ? 'px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 text-white transition' : 'px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-slate-800 text-slate-300 hover:text-white border border-slate-700 transition';
  daySelect.disabled = enabled;
  timeSelect.disabled = enabled;
  daySelect.classList.toggle('opacity-50', enabled);
  timeSelect.classList.toggle('opacity-50', enabled);
  renderDisplay();
}

function copyTextToClipboard(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).catch(() => {});
  } else {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta);
  }
}

function showUploadStatus(message, isError) {
  const statusEl = document.getElementById('uploadStatus');
  statusEl.textContent = message;
  statusEl.className = `rounded-xl px-4 py-3 text-sm font-medium ${isError ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30' : 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'}`;
  statusEl.classList.remove('hidden');
}

let activePreviewToken = null;

function clearImportPreview() {
  activePreviewToken = null;
  document.getElementById('importPreviewPanel').classList.add('hidden');
}

function renderImportPreview(data) {
  activePreviewToken = data.previewToken || null;
  const panel = document.getElementById('importPreviewPanel');
  panel.classList.remove('hidden');

  document.getElementById('previewFilename').textContent = `${data.filename} (${String(data.sourceType || '').toUpperCase()})`;
  const s = data.summary || {};
  document.getElementById('previewSummaryText').textContent =
    `${s.roomsTotal || 0} rooms · ${s.classesTotal || 0} classes · ${s.errorsCount || 0} errors · ${s.warningsCount || 0} warnings`;

  const commitBtn = document.getElementById('commitImportBtn');
  commitBtn.disabled = !data.canCommit || !activePreviewToken;

  const d = data.diff || {};
  const badges = document.getElementById('previewDiffBadges');
  badges.replaceChildren(
    el('span', { className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30', text: `+${(d.roomsAdded || []).length} new rooms` }),
    el('span', { className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-indigo-500/15 text-indigo-300 border border-indigo-500/30', text: `~${(d.roomsUpdated || []).length} updated rooms` }),
    el('span', { className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-800 text-slate-300 border border-slate-700', text: `-${(d.roomsRemoved || []).length} rooms not in file` }),
    el('span', { className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-amber-500/15 text-amber-300 border border-amber-500/30', text: `${d.existingNoticesCount || 0} notices · ${d.existingColorOverridesCount || 0} color overrides · ${d.existingAdminClassesCount || 0} admin classes` })
  );

  const errBox = document.getElementById('previewErrorsBox');
  const errList = document.getElementById('previewErrorsList');
  errList.replaceChildren();
  if (data.errors && data.errors.length) {
    errBox.classList.remove('hidden');
    data.errors.forEach(err => {
      errList.appendChild(el('li', { text: `Row ${err.row} [${err.column}]: ${err.message}` }));
    });
  } else {
    errBox.classList.add('hidden');
  }

  const warnBox = document.getElementById('previewWarningsBox');
  const warnList = document.getElementById('previewWarningsList');
  warnList.replaceChildren();
  if (data.warnings && data.warnings.length) {
    warnBox.classList.remove('hidden');
    data.warnings.forEach(w => {
      const prefix = w.row ? `Row ${w.row} [${w.column}]: ` : `[${w.column}]: `;
      warnList.appendChild(el('li', { text: `${prefix}${w.message}` }));
    });
  } else {
    warnBox.classList.add('hidden');
  }

  document.getElementById('previewOptionsBox').classList.toggle('hidden', !data.canCommit);

  const tbody = document.getElementById('previewRowsBody');
  tbody.replaceChildren();
  (data.previewRows || []).forEach(row => {
    const clsCell = el('td', { className: 'px-3 py-2 font-medium text-slate-100' }, [
      el('span', { className: row.cancelled ? 'line-through text-rose-300' : '', text: row.title })
    ]);
    if (row.cancelled) {
      clsCell.appendChild(el('span', { className: 'ml-2 px-1.5 py-0.5 rounded text-[10px] font-bold uppercase bg-rose-500/20 text-rose-300', text: 'Cancelled' }));
    }
    if (row.isArchived) {
      clsCell.appendChild(el('span', { className: 'ml-2 px-1.5 py-0.5 rounded text-[10px] font-bold uppercase bg-amber-500/20 text-amber-300', text: 'Archived' }));
    }
    tbody.appendChild(el('tr', { className: 'hover:bg-slate-800/40' }, [
      el('td', { className: 'px-3 py-2 text-slate-500 tabular-nums', text: String(row.rowNum) }),
      el('td', { className: 'px-3 py-2 font-medium text-white', text: row.roomName }),
      el('td', { className: 'px-3 py-2' }, [
        el('span', {
          className: 'px-2 py-0.5 rounded-full text-xs font-semibold',
          style: { backgroundColor: row.badgeBg, color: row.badgeText },
          text: row.ageGroupLabel
        })
      ]),
      el('td', { className: 'px-3 py-2 whitespace-nowrap', text: `${row.day} · ${formatTime12h(row.start)}–${formatTime12h(row.end)}` }),
      el('td', { className: 'px-3 py-2 whitespace-nowrap text-xs text-slate-400', text: formatClassDateRange(row) }),
      clsCell,
      el('td', { className: 'px-3 py-2 text-slate-400', text: row.leader || '—' })
    ]));
  });
}

async function handleSpreadsheetFile(file) {
  if (!file) return;
  showUploadStatus(`Validating "${file.name}" on server...`, false);
  clearImportPreview();

  const form = new FormData();
  form.append('file', file);
  try {
    const res = await apiFetch('/api/import/preview', { method: 'POST', body: form });
    if (res.status === 401) { handleAuthExpired(); return; }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showUploadStatus(data.error || `Could not validate "${file.name}".`, true);
      return;
    }
    renderImportPreview(data);
    if (data.canCommit) {
      showUploadStatus(`Validation passed for "${data.filename}". Review the preview below and click Publish Schedule to go live.`, false);
    } else {
      showUploadStatus(`Found ${data.errors.length} blocking error(s) in "${data.filename}". Fix them and re-upload.`, true);
    }
  } catch (err) {
    showUploadStatus(`Upload error for "${file.name}": ${err.message}`, true);
  }
}

async function commitStagedImport() {
  if (!activePreviewToken) return;
  const modeEl = document.querySelector('input[name="importMode"]:checked');
  const mode = modeEl ? modeEl.value : 'replace';
  const preserveRoomNotices = document.getElementById('optPreserveNotices').checked;
  const preserveRoomOverrides = document.getElementById('optPreserveOverrides').checked;
  const preserveAdminClasses = document.getElementById('optPreserveAdminClasses').checked;

  const btn = document.getElementById('commitImportBtn');
  btn.disabled = true;
  btn.textContent = 'Publishing...';
  try {
    const res = await apiFetch('/api/import/commit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        previewToken: activePreviewToken,
        mode,
        preserveRoomNotices,
        preserveRoomOverrides,
        preserveAdminClasses
      })
    });
    if (res.status === 401) { handleAuthExpired(); return; }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showUploadStatus(data.error || 'Could not publish schedule.', true);
      btn.disabled = false;
      btn.textContent = 'Publish Schedule';
      return;
    }
    clearImportPreview();
    lastStateEtag = null;
    if (data.state) applyStatePayload(data.state);
    else await fetchServerState(true);
    showUploadStatus(`Published "${data.filename}" (${data.mode} mode). Previous schedule saved as rollback snapshot #${data.snapshotId}.`, false);
    fetchImportHistory();
  } catch (err) {
    showUploadStatus(`Publish error: ${err.message}`, true);
  } finally {
    btn.textContent = 'Publish Schedule';
  }
}

async function fetchImportHistory() {
  if (!isAdminUnlocked) return;
  try {
    const res = await apiFetch('/api/import/history?limit=10');
    if (!res.ok) return;
    const data = await res.json();
    renderImportHistory(data.snapshots || []);
  } catch (err) {}
}

function renderImportHistory(snapshots) {
  const tbody = document.getElementById('importHistoryBody');
  tbody.replaceChildren();
  if (!snapshots.length) {
    tbody.appendChild(el('tr', {}, [
      el('td', { colspan: '5', className: 'px-4 py-4 text-center text-slate-500', text: 'No import snapshots yet. Your first publish will automatically create one.' })
    ]));
    return;
  }
  snapshots.forEach(snap => {
    const s = snap.summary || {};
    const prevText = `${s.previousRooms ?? '—'} rooms · ${s.previousClasses ?? '—'} classes`;
    const rollbackBtn = el('button', {
      type: 'button',
      'data-rollback-snapshot': String(snap.id),
      'data-rollback-name': snap.filename,
      className: 'px-3 py-1 rounded-lg text-xs font-semibold bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/30 transition',
      text: 'Restore Previous'
    });
    tbody.appendChild(el('tr', { className: 'hover:bg-slate-800/40' }, [
      el('td', { className: 'px-4 py-2.5 whitespace-nowrap text-slate-400', text: formatTimestampShort(snap.createdAt) }),
      el('td', { className: 'px-4 py-2.5 font-medium text-white', text: `#${snap.id} — ${snap.filename}` }),
      el('td', { className: 'px-4 py-2.5 text-slate-300', text: `@${snap.createdBy}` }),
      el('td', { className: 'px-4 py-2.5 text-slate-400', text: prevText }),
      el('td', { className: 'px-4 py-2.5 text-right whitespace-nowrap' }, [rollbackBtn])
    ]));
  });
}

function downloadSampleExcel() {
  window.location.href = apiUrl('/api/template.xlsx');
}

function exportCurrentExcel() {
  window.location.href = apiUrl('/api/export.xlsx');
}

function updateAuthUI() {
  const badge = document.getElementById('currentUserBadge');
  const pwdBtn = document.getElementById('changePwdBtn');
  const logoutBtn = document.getElementById('logoutBtn');
  if (isAdminUnlocked && currentUser) {
    badge.textContent = `${currentUser.displayName} (@${currentUser.username})`;
    badge.classList.remove('hidden');
    pwdBtn.classList.remove('hidden');
    logoutBtn.classList.remove('hidden');
  } else {
    badge.classList.add('hidden');
    pwdBtn.classList.add('hidden');
    logoutBtn.classList.add('hidden');
  }
}

function setTabClasses(tab) {
  const activeCls = 'px-3 py-1 rounded-md text-xs sm:text-sm font-medium bg-indigo-600 text-white transition';
  const idleCls = 'px-3 py-1 rounded-md text-xs sm:text-sm font-medium text-slate-300 hover:text-white transition';
  document.getElementById('tabDisplay').className = tab === 'display' ? activeCls : idleCls;
  document.getElementById('tabUpload').className  = tab === 'upload'  ? activeCls : idleCls;
  document.getElementById('tabAdmin').className   = tab === 'admin'   ? activeCls : idleCls;
}

function switchTab(tab) {
  currentTab = tab;
  document.getElementById('viewResetPassword').classList.add('hidden');
  if ((tab === 'upload' || tab === 'admin') && !isAdminUnlocked) {
    pendingAdminTab = tab;
    document.getElementById('viewDisplay').classList.add('hidden');
    document.getElementById('viewUpload').classList.add('hidden');
    document.getElementById('viewAdmin').classList.add('hidden');
    document.getElementById('viewLogin').classList.remove('hidden');
    document.getElementById('simulatorControls').classList.add('hidden');
    document.getElementById('loginError').classList.add('hidden');
    document.getElementById('adminPasswordInput').value = '';
    setTabClasses(tab);
    return;
  }
  document.getElementById('viewLogin').classList.add('hidden');
  document.getElementById('viewDisplay').classList.toggle('hidden', tab !== 'display');
  document.getElementById('viewUpload').classList.toggle('hidden', tab !== 'upload');
  document.getElementById('viewAdmin').classList.toggle('hidden', tab !== 'admin');
  document.getElementById('simulatorControls').classList.toggle('hidden', tab !== 'display');
  setTabClasses(tab);
  if (tab === 'upload') {
    fetchImportHistory();
  }
  if (tab === 'admin') {
    renderAdminPanel();
    switchAdminSubTab(activeAdminSubTab);
  }
}

document.getElementById('tabDisplay').addEventListener('click', () => switchTab('display'));
document.getElementById('tabUpload').addEventListener('click', () => switchTab('upload'));
document.getElementById('tabAdmin').addEventListener('click', () => switchTab('admin'));

document.getElementById('loginForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const username = document.getElementById('adminUsernameInput').value.trim();
  const password = document.getElementById('adminPasswordInput').value;
  const errEl = document.getElementById('loginError');
  errEl.classList.add('hidden');

  const res = await fetch('/api/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password })
  });
  const data = await res.json().catch(() => ({}));
  if (res.ok) {
    csrfToken = data.csrfToken || csrfToken;
    currentUser = data.user || null;
    isAdminUnlocked = true;
    updateAuthUI();
    switchTab(pendingAdminTab || 'admin');
    if (currentUser && currentUser.mustChangePassword) {
      openPasswordModal(true);
    }
  } else {
    errEl.textContent = data.error || 'Invalid username or password.';
    errEl.classList.remove('hidden');
  }
});

document.getElementById('logoutBtn').addEventListener('click', async () => {
  const res = await apiFetch('/api/logout', { method: 'POST' });
  const data = await res.json().catch(() => ({}));
  if (data.csrfToken) csrfToken = data.csrfToken;
  isAdminUnlocked = false;
  currentUser = null;
  updateAuthUI();
  switchTab('display');
});

document.getElementById('changePwdBtn').addEventListener('click', () => openPasswordModal(false));
document.getElementById('closePasswordModalBtn').addEventListener('click', closePasswordModal);

document.getElementById('changePasswordForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const currentPassword = document.getElementById('currentPwdInput').value;
  const newPassword = document.getElementById('newPwdInput').value;
  const errEl = document.getElementById('changePwdError');
  errEl.classList.add('hidden');

  const res = await apiFetch('/api/auth/change-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ currentPassword, newPassword })
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    errEl.textContent = data.error || 'Could not update password.';
    errEl.classList.remove('hidden');
    return;
  }
  if (data.csrfToken) csrfToken = data.csrfToken;
  if (data.user) currentUser = data.user;
  closePasswordModal();
  showAdminToast('Password updated successfully.');
  fetchAuditLog();
});

document.getElementById('genNewUserPwdBtn').addEventListener('click', () => {
  const pwdInput = document.getElementById('newUserPassword');
  if (pwdInput.hasAttribute('readonly')) pwdInput.removeAttribute('readonly');
  pwdInput.value = generateStrongTempPassword();
});

document.getElementById('copyNewUserHandoffBtn').addEventListener('click', () => {
  if (!lastCreatedUserHandoff) return;
  copyTextToClipboard(lastCreatedUserHandoff);
  showAdminToast('Copied staff login details to clipboard.');
});

document.getElementById('dismissNewUserHandoffBtn').addEventListener('click', () => {
  lastCreatedUserHandoff = '';
  document.getElementById('newUserHandoffBox').classList.add('hidden');
});

document.getElementById('createUserForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const username = document.getElementById('newUsername').value.trim();
  const displayName = document.getElementById('newDisplayName').value.trim();
  const email = document.getElementById('newUserEmail').value.trim();
  const password = document.getElementById('newUserPassword').value;
  const role = document.getElementById('newUserRole').value;

  const res = await apiFetch('/api/users', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, displayName, email, password, role, mustChangePassword: true })
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not create staff account.', { isError: true });
    return;
  }
  const baseUrl = window.location.origin;
  lastCreatedUserHandoff =
    `${BRAND_PRODUCT_NAME} Admin Access (${baseUrl})\nUsername: ${data.user.username}\nTemporary Password: ${password}\nYou will be asked to choose a new password when you sign in.`;
  document.getElementById('newUserHandoffText').textContent = `Username: ${data.user.username} · Temp Password: ${password}`;
  document.getElementById('newUserHandoffBox').classList.remove('hidden');

  e.target.reset();
  resetNoAutofillInputs(e.target);
  showAdminToast(`Created staff account @${data.user.username}.`);
  fetchAdminUsers();
  fetchAuditLog();
});

document.getElementById('adminUsersBody').addEventListener('click', async (e) => {
  const unlockBtn = e.target.closest('[data-unlock-user]');
  if (unlockBtn) {
    const userId = Number(unlockBtn.getAttribute('data-unlock-user'));
    const res = await apiFetch(`/api/users/${userId}/unlock`, { method: 'POST' });
    if (res.status === 401) { handleAuthExpired(); return; }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showAdminToast(data.error || 'Could not unlock account.', { isError: true });
      return;
    }
    showAdminToast(`Unlocked account @${data.user.username}.`);
    fetchAdminUsers();
    fetchAuditLog();
    return;
  }

  const recoveryBtn = e.target.closest('[data-open-recovery]');
  if (recoveryBtn) {
    openRecoveryLinkModal(Number(recoveryBtn.getAttribute('data-open-recovery')));
    return;
  }

  const btn = e.target.closest('[data-toggle-user-active]');
  if (!btn || btn.disabled) return;
  const userId = Number(btn.getAttribute('data-toggle-user-active'));
  const isActive = btn.getAttribute('data-next-active') === '1';
  const res = await apiFetch(`/api/users/${userId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ isActive })
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not update staff account.', { isError: true });
    return;
  }
  showAdminToast(`${isActive ? 'Reactivated' : 'Deactivated'} @${data.user.username}.`);
  fetchAdminUsers();
  fetchAuditLog();
});

document.getElementById('closeRecoveryModalBtn').addEventListener('click', () => document.getElementById('recoveryLinkModal').classList.add('hidden'));
document.getElementById('cancelRecoveryModalBtn').addEventListener('click', () => document.getElementById('recoveryLinkModal').classList.add('hidden'));
document.getElementById('copyRecoveryLinkBtn').addEventListener('click', () => {
  const url = document.getElementById('recoveryLinkOutput').value;
  if (!url) return;
  copyTextToClipboard(url);
  showAdminToast('Copied one-time recovery link to clipboard.');
});

document.getElementById('recoveryLinkForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!activeRecoveryUserId) return;
  const errEl = document.getElementById('recoveryError');
  const resultBox = document.getElementById('recoveryResultBox');
  const resultStatus = document.getElementById('recoveryResultStatus');
  const linkOut = document.getElementById('recoveryLinkOutput');
  const submitBtn = document.getElementById('recoverySubmitBtn');
  errEl.classList.add('hidden');
  resultBox.classList.add('hidden');

  const email = document.getElementById('recoveryEmailInput').value.trim();
  const sendEmail = document.getElementById('recoverySendEmailCheck').checked;
  const prevText = submitBtn.textContent;
  submitBtn.disabled = true;
  submitBtn.textContent = sendEmail ? 'Sending...' : 'Generating...';

  try {
    const res = await apiFetch(`/api/users/${activeRecoveryUserId}/reset-link`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, sendEmail })
    });
    if (res.status === 401) { handleAuthExpired(); return; }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      errEl.textContent = data.error || 'Could not generate recovery link.';
      errEl.classList.remove('hidden');
      return;
    }

    linkOut.value = data.resetUrl || '';
    if (data.emailSent) {
      resultStatus.className = 'text-xs font-semibold text-emerald-300';
      resultStatus.textContent = `Recovery email sent to ${data.recipientEmail} (expires in ${data.expiresMinutes} min). You can also copy the link below:`;
      showAdminToast(`Unlocked & emailed recovery link to ${data.recipientEmail}.`);
    } else {
      resultStatus.className = 'text-xs font-semibold text-amber-300';
      const reason = data.emailError ? ` (${data.emailError})` : '';
      resultStatus.textContent = `Account unlocked and one-time link ready${reason}. Copy and share this link (expires in ${data.expiresMinutes} min):`;
      showAdminToast(`Unlocked @${data.user.username} and generated one-time recovery link.`);
    }
    resultBox.classList.remove('hidden');
    fetchAdminUsers();
    fetchAuditLog();
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = prevText;
  }
});

document.getElementById('backToSignInFromResetBtn').addEventListener('click', () => {
  activeResetToken = null;
  window.history.replaceState({}, '', '/');
  switchTab('admin');
});

document.getElementById('completeResetForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!activeResetToken) return;
  const newPassword = document.getElementById('resetNewPwdInput').value;
  const confirmPassword = document.getElementById('resetConfirmPwdInput').value;
  const errEl = document.getElementById('completeResetError');
  errEl.classList.add('hidden');

  if (newPassword !== confirmPassword) {
    errEl.textContent = 'Passwords do not match.';
    errEl.classList.remove('hidden');
    return;
  }

  const btn = document.getElementById('completeResetSubmitBtn');
  btn.disabled = true;
  btn.textContent = 'Saving...';
  try {
    const res = await fetch('/api/auth/complete-reset', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token: activeResetToken, newPassword })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      errEl.textContent = data.error || 'Could not complete password recovery.';
      errEl.classList.remove('hidden');
      return;
    }
    csrfToken = data.csrfToken || '';
    currentUser = data.user || null;
    isAdminUnlocked = true;
    activeResetToken = null;
    window.history.replaceState({}, '', '/');
    updateAuthUI();
    switchTab('admin');
    showAdminToast('Password updated! You are now signed in.');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Save Password & Sign In';
  }
});

document.getElementById('refreshAuditBtn').addEventListener('click', (e) => {
  e.stopPropagation();
  fetchAuditLog();
});
document.getElementById('cancelPreviewBtn').addEventListener('click', clearImportPreview);
document.getElementById('commitImportBtn').addEventListener('click', commitStagedImport);
document.getElementById('refreshHistoryBtn').addEventListener('click', fetchImportHistory);

document.getElementById('importHistoryBody').addEventListener('click', async (e) => {
  const btn = e.target.closest('[data-rollback-snapshot]');
  if (!btn) return;
  const snapId = Number(btn.getAttribute('data-rollback-snapshot'));
  const snapName = btn.getAttribute('data-rollback-name') || `#${snapId}`;
  if (!window.confirm(`Restore the schedule to the state saved before "${snapName}" (snapshot #${snapId})?`)) return;
  const res = await apiFetch(`/api/import/rollback/${snapId}`, { method: 'POST' });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showUploadStatus(data.error || 'Rollback failed.', true);
    return;
  }
  lastStateEtag = null;
  if (data.state) applyStatePayload(data.state);
  else await fetchServerState(true);
  showUploadStatus(`Restored schedule from snapshot #${snapId} (${data.restoredRooms} rooms, ${data.restoredClasses} classes).`, false);
  fetchImportHistory();
});

document.getElementById('adminUndoBtn').addEventListener('click', async () => {
  if (!activeUndoAction) return;
  const fn = activeUndoAction;
  activeUndoAction = null;
  document.getElementById('adminToast').classList.add('hidden');
  await fn();
});

document.getElementById('roomSelect').addEventListener('change', renderDisplay);
document.getElementById('daySelect').addEventListener('change', renderDisplay);
document.getElementById('timeSelect').addEventListener('input', renderDisplay);
document.getElementById('liveClockBtn').addEventListener('click', () => setLiveClock(!useLiveClock));
document.getElementById('kioskBtn').addEventListener('click', () => setKioskMode(true, { hideExit: false }));
document.getElementById('exitKioskBtn').addEventListener('click', () => setKioskMode(false));
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && isKioskMode) setKioskMode(false);
});
document.getElementById('downloadSampleBtn').addEventListener('click', downloadSampleExcel);
document.getElementById('exportExcelBtn').addEventListener('click', exportCurrentExcel);
document.getElementById('adminSearch').addEventListener('input', renderAdminPanel);
document.getElementById('adminRoomFilter').addEventListener('change', renderAdminPanel);
document.getElementById('adminAgeFilter').addEventListener('change', renderAdminPanel);

document.querySelectorAll('[data-admin-subtab]').forEach(btn => {
  btn.addEventListener('click', () => switchAdminSubTab(btn.getAttribute('data-admin-subtab')));
});

// Settings: Theme & Timezone
async function saveAppSettings(changes, msg) {
  const res = await apiFetch('/api/settings', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(changes)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not save settings.', { isError: true });
    return;
  }
  appSettings = data.settings || appSettings;
  lastStateEtag = null;
  renderSettingsControls();
  renderDisplay();
  fetchAuditLog();
  showAdminToast(msg);
}

document.getElementById('themeDarkBtn').addEventListener('click', () => saveAppSettings({ theme: 'dark' }, 'Door Display theme set to Dark (default).'));
document.getElementById('themeLightBtn').addEventListener('click', () => saveAppSettings({ theme: 'light' }, 'Door Display theme set to Light (warm off-white).'));
document.getElementById('churchTzSelect').addEventListener('change', (e) => saveAppSettings({ timezone: e.target.value }, `Church timezone set to ${e.target.value}.`));
document.getElementById('showLogoCheck').addEventListener('change', (e) => {
  const on = e.target.checked;
  const msg = NEUTRAL_BRANDING
    ? `Organization logo ${on ? 'enabled' : 'hidden'} on door displays.`
    : `Church logo ${on ? 'enabled' : 'hidden'} across header & door displays.`;
  saveAppSettings({ showLogo: on }, msg);
});

// Settings: Overnight Screen Schedule & Admin Override
function refreshOvernightRowUI(day) {
  const tbody = document.getElementById('overnightDaysBody');
  if (!tbody) return;
  const chk = tbody.querySelector(`input[data-overnight-day-enabled="${day}"]`);
  const startEl = tbody.querySelector(`input[data-overnight-day-start="${day}"]`);
  const endEl = tbody.querySelector(`input[data-overnight-day-end="${day}"]`);
  const winEl = tbody.querySelector(`span[data-overnight-day-window="${day}"]`);
  if (!chk || !startEl || !endEl || !winEl) return;
  startEl.disabled = !chk.checked;
  endEl.disabled = !chk.checked;
  winEl.textContent = formatOvernightWindowLabel(day, chk.checked, startEl.value || '21:00', endEl.value || '08:00');
  winEl.className = chk.checked ? 'text-xs text-slate-300 font-medium' : 'text-xs text-slate-500';
}

function collectOvernightDaysFromUI() {
  const tbody = document.getElementById('overnightDaysBody');
  const days = {};
  DAYS_OF_WEEK.forEach(day => {
    const chk = tbody ? tbody.querySelector(`input[data-overnight-day-enabled="${day}"]`) : null;
    const startEl = tbody ? tbody.querySelector(`input[data-overnight-day-start="${day}"]`) : null;
    const endEl = tbody ? tbody.querySelector(`input[data-overnight-day-end="${day}"]`) : null;
    const def = DEFAULT_OVERNIGHT_DAYS[day];
    days[day] = {
      enabled: chk ? chk.checked : def.enabled,
      start: (startEl && startEl.value) ? startEl.value : def.start,
      end: (endEl && endEl.value) ? endEl.value : def.end
    };
  });
  return days;
}

document.getElementById('overnightDaysBody').addEventListener('input', (e) => {
  const day = e.target.getAttribute('data-overnight-day-start') || e.target.getAttribute('data-overnight-day-end');
  if (day) refreshOvernightRowUI(day);
});
document.getElementById('overnightDaysBody').addEventListener('change', (e) => {
  const day = e.target.getAttribute('data-overnight-day-enabled') || e.target.getAttribute('data-overnight-day-start') || e.target.getAttribute('data-overnight-day-end');
  if (day) refreshOvernightRowUI(day);
});

function copyOvernightDayRule(sourceDay, targetDays) {
  const tbody = document.getElementById('overnightDaysBody');
  if (!tbody) return;
  const srcChk = tbody.querySelector(`input[data-overnight-day-enabled="${sourceDay}"]`);
  const srcStart = tbody.querySelector(`input[data-overnight-day-start="${sourceDay}"]`);
  const srcEnd = tbody.querySelector(`input[data-overnight-day-end="${sourceDay}"]`);
  if (!srcChk || !srcStart || !srcEnd) return;
  targetDays.forEach(day => {
    const chk = tbody.querySelector(`input[data-overnight-day-enabled="${day}"]`);
    const startEl = tbody.querySelector(`input[data-overnight-day-start="${day}"]`);
    const endEl = tbody.querySelector(`input[data-overnight-day-end="${day}"]`);
    if (chk) chk.checked = srcChk.checked;
    if (startEl) startEl.value = srcStart.value;
    if (endEl) endEl.value = srcEnd.value;
    refreshOvernightRowUI(day);
  });
}

document.getElementById('overnightCopySunBtn').addEventListener('click', () => {
  copyOvernightDayRule('Sunday', DAYS_OF_WEEK);
  showAdminToast('Copied Sunday overnight hours to all days. Click Save Overnight Schedule to publish.');
});
document.getElementById('overnightCopyWeeknightsBtn').addEventListener('click', () => {
  copyOvernightDayRule('Monday', ['Monday', 'Tuesday', 'Wednesday', 'Thursday']);
  showAdminToast('Copied Monday overnight hours to Mon–Thu. Click Save Overnight Schedule to publish.');
});

document.getElementById('overnightScheduleForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const enabled = document.getElementById('overnightEnabledCheck').checked;
  const days = collectOvernightDaysFromUI();
  const res = await apiFetch('/api/settings/overnight', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled, days })
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not save overnight schedule.', { isError: true });
    return;
  }
  appSettings = data.settings || appSettings;
  lastStateEtag = null;
  renderOvernightControls();
  renderDisplay();
  fetchAuditLog();
  showAdminToast(enabled ? 'Saved Overnight screen schedule (enabled).' : 'Saved Overnight screen schedule (currently disabled).');
});

async function submitOvernightOverride(mode) {
  const durVal = document.getElementById('overnightOverrideDuration').value;
  const payload = { mode };
  if (mode !== 'auto' && durVal) {
    payload.durationMinutes = Number(durVal);
  }
  const res = await apiFetch('/api/settings/overnight/override', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not update overnight override.', { isError: true });
    return;
  }
  appSettings = data.settings || appSettings;
  lastStateEtag = null;
  renderOvernightControls();
  renderDisplay();
  fetchAuditLog();
  if (mode === 'force_awake') showAdminToast('All wall screens set to Awake (override active).');
  else if (mode === 'force_blackout') showAdminToast('All wall screens set to Blank / Black (override active).');
  else showAdminToast('Cleared override — screens resumed following Overnight schedule.');
}

document.getElementById('overnightForceAwakeBtn').addEventListener('click', () => submitOvernightOverride('force_awake'));
document.getElementById('overnightForceBlankBtn').addEventListener('click', () => submitOvernightOverride('force_blackout'));
document.getElementById('overnightResumeBtn').addEventListener('click', () => submitOvernightOverride('auto'));

// Rooms CRUD: Create & Clear All Notices
document.getElementById('createRoomForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const id = document.getElementById('newRoomId').value.trim();
  const name = document.getElementById('newRoomName').value.trim();
  const defaultAgeGroupId = document.getElementById('newRoomDefaultAge').value || null;
  const note = document.getElementById('newRoomNote').value.trim();
  const res = await apiFetch('/api/rooms', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id, name, defaultAgeGroupId, note })
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not create room.', { isError: true });
    return;
  }
  e.target.reset();
  lastStateEtag = null;
  await fetchServerState(true);
  showAdminToast(`Created room "${data.room.name}".`);
});

document.getElementById('clearNoticesBtn').addEventListener('click', async () => {
  if (!window.confirm('Clear all live Door Notices across every room?')) return;
  const res = await apiFetch('/api/rooms/clear-notices', { method: 'POST' });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { showAdminToast(data.error || 'Could not clear notices.', { isError: true }); return; }
  lastStateEtag = null;
  await fetchServerState(true);
  showAdminToast(`Cleared ${data.clearedCount} Door Notice(s).`);
});

// Classes CRUD: Create + Start/End Date Defaults & Continuous toggle
document.getElementById('newClassStartDate').addEventListener('change', () => {
  if (!document.getElementById('newClassContinuous').checked && !createEndDateManuallyEdited) {
    const startVal = document.getElementById('newClassStartDate').value || getChurchTodayStr();
    const dayVal = document.getElementById('newClassDay').value || 'Sunday';
    document.getElementById('newClassEndDate').value = computeDefaultEndDate(startVal, dayVal);
  }
});
document.getElementById('newClassDay').addEventListener('change', () => {
  if (!document.getElementById('newClassContinuous').checked && !createEndDateManuallyEdited) {
    const startVal = document.getElementById('newClassStartDate').value || getChurchTodayStr();
    const dayVal = document.getElementById('newClassDay').value || 'Sunday';
    document.getElementById('newClassEndDate').value = computeDefaultEndDate(startVal, dayVal);
  }
});
document.getElementById('newClassEndDate').addEventListener('input', () => {
  createEndDateManuallyEdited = true;
});
document.getElementById('newClassContinuous').addEventListener('change', (e) => {
  const endEl = document.getElementById('newClassEndDate');
  if (e.target.checked) {
    endEl.value = '';
    endEl.disabled = true;
  } else {
    endEl.disabled = false;
    createEndDateManuallyEdited = false;
    const startVal = document.getElementById('newClassStartDate').value || getChurchTodayStr();
    const dayVal = document.getElementById('newClassDay').value || 'Sunday';
    endEl.value = computeDefaultEndDate(startVal, dayVal);
  }
});

document.getElementById('classViewActiveBtn').addEventListener('click', () => {
  activeClassListTab = 'active';
  renderAdminPanel();
});
document.getElementById('classViewArchivedBtn').addEventListener('click', () => {
  activeClassListTab = 'archived';
  renderAdminPanel();
});

document.getElementById('createClassForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const isContinuous = document.getElementById('newClassContinuous').checked;
  const payload = {
    title: document.getElementById('newClassTitle').value.trim(),
    ageGroupId: document.getElementById('newClassAgeGroup').value,
    roomId: document.getElementById('newClassRoom').value || null,
    leader: document.getElementById('newClassLeader').value.trim(),
    day: document.getElementById('newClassDay').value,
    start: document.getElementById('newClassStart').value,
    end: document.getElementById('newClassEnd').value,
    startDate: document.getElementById('newClassStartDate').value || getChurchTodayStr(),
    endDate: isContinuous ? null : (document.getElementById('newClassEndDate').value || null),
    isContinuous
  };
  const res = await apiFetch('/api/classes', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not add class.', { isError: true });
    return;
  }
  document.getElementById('newClassTitle').value = '';
  document.getElementById('newClassLeader').value = '';
  syncCreateClassDateDefaults(true);
  lastStateEtag = null;
  await fetchServerState(true);
  showAdminToast(`Added class "${data.class.title}".`);
});

// Archive & Unarchive Modals
document.getElementById('closeArchiveModalBtn').addEventListener('click', () => document.getElementById('archiveClassModal').classList.add('hidden'));
document.getElementById('cancelArchiveModalBtn').addEventListener('click', () => document.getElementById('archiveClassModal').classList.add('hidden'));
document.getElementById('archiveClassForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!activeArchiveClassId) return;
  const errEl = document.getElementById('archiveClassError');
  errEl.classList.add('hidden');
  const item = scheduleList.find(c => c.id === activeArchiveClassId);
  const prevEndDate = item ? item.endDate : null;
  const endDateVal = document.getElementById('archiveEndDateInput').value || getChurchTodayStr();

  const res = await apiFetch(`/api/classes/${activeArchiveClassId}/archive`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ endDate: endDateVal, version: item ? item.version : undefined })
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    errEl.textContent = data.error || 'Could not archive class.';
    errEl.classList.remove('hidden');
    return;
  }
  const archivedId = activeArchiveClassId;
  document.getElementById('archiveClassModal').classList.add('hidden');
  activeArchiveClassId = null;
  lastStateEtag = null;
  await fetchServerState(true);
  fetchAuditLog();
  showAdminToast(`Archived "${data.class.title}" (ended ${data.class.endDate}).`, {
    onUndo: async () => {
      const undoRes = await apiFetch(`/api/classes/${archivedId}/unarchive`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ endDate: prevEndDate, isContinuous: !prevEndDate })
      });
      if (undoRes.ok) {
        lastStateEtag = null;
        await fetchServerState(true);
        fetchAuditLog();
      }
    }
  });
});

document.getElementById('closeUnarchiveModalBtn').addEventListener('click', () => document.getElementById('unarchiveClassModal').classList.add('hidden'));
document.getElementById('cancelUnarchiveModalBtn').addEventListener('click', () => document.getElementById('unarchiveClassModal').classList.add('hidden'));
document.getElementById('unarchiveContinuousCheck').addEventListener('change', (e) => {
  const endInput = document.getElementById('unarchiveEndDateInput');
  endInput.disabled = e.target.checked;
  if (e.target.checked) {
    endInput.value = '';
  } else {
    const item = scheduleList.find(c => c.id === activeUnarchiveClassId);
    endInput.value = computeDefaultEndDate(getChurchTodayStr(), item ? item.day : 'Sunday');
  }
});
document.getElementById('unarchiveClassForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!activeUnarchiveClassId) return;
  const errEl = document.getElementById('unarchiveClassError');
  errEl.classList.add('hidden');
  const item = scheduleList.find(c => c.id === activeUnarchiveClassId);
  const isContinuous = document.getElementById('unarchiveContinuousCheck').checked;
  const endDateVal = isContinuous ? null : (document.getElementById('unarchiveEndDateInput').value || null);

  const res = await apiFetch(`/api/classes/${activeUnarchiveClassId}/unarchive`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ endDate: endDateVal, isContinuous, version: item ? item.version : undefined })
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    errEl.textContent = data.error || 'Could not restore class.';
    errEl.classList.remove('hidden');
    return;
  }
  document.getElementById('unarchiveClassModal').classList.add('hidden');
  activeUnarchiveClassId = null;
  lastStateEtag = null;
  await fetchServerState(true);
  fetchAuditLog();
  showAdminToast(`Restored "${data.class.title}" to Active classes.`);
});

// Move / Swap Modal
document.getElementById('closeSwapModalBtn').addEventListener('click', () => document.getElementById('swapModal').classList.add('hidden'));
document.querySelectorAll('input[name="swapAction"]').forEach(radio => {
  radio.addEventListener('change', () => {
    const isExchange = document.querySelector('input[name="swapAction"]:checked').value === 'exchange';
    document.getElementById('swapTargetRoomWrap').classList.toggle('hidden', isExchange);
    document.getElementById('swapExchangeWrap').classList.toggle('hidden', !isExchange);
  });
});

document.getElementById('swapForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!activeSwapClassId) return;
  const errEl = document.getElementById('swapError');
  errEl.classList.add('hidden');
  const action = document.querySelector('input[name="swapAction"]:checked').value;
  const body = action === 'exchange'
    ? { classId: activeSwapClassId, exchangeWithClassId: Number(document.getElementById('swapExchangeClassSelect').value) }
    : { classId: activeSwapClassId, targetRoomId: document.getElementById('swapTargetRoomSelect').value || null };
  const res = await apiFetch('/api/classes/swap', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    errEl.textContent = data.error || 'Could not apply room change.';
    errEl.classList.remove('hidden');
    return;
  }
  document.getElementById('swapModal').classList.add('hidden');
  lastStateEtag = null;
  await fetchServerState(true);
  showAdminToast(data.mode === 'swap' ? 'Swapped rooms for both classes.' : 'Moved class to new room.');
});

// Age Groups Manager Events
document.getElementById('agLabelInput').addEventListener('input', renderAgeGroupPreview);
document.getElementById('agColorPicker').addEventListener('input', (e) => {
  document.getElementById('agColorHex').value = e.target.value;
  renderAgeGroupPreview();
});
document.getElementById('agColorHex').addEventListener('input', (e) => {
  if (/^#[0-9a-f]{6}$/i.test(e.target.value.trim())) {
    document.getElementById('agColorPicker').value = e.target.value.trim();
  }
  renderAgeGroupPreview();
});
document.getElementById('agAutoTextCheck').addEventListener('change', renderAgeGroupPreview);
document.getElementById('agTextPicker').addEventListener('input', (e) => {
  document.getElementById('agTextHex').value = e.target.value;
  renderAgeGroupPreview();
});
document.getElementById('agTextHex').addEventListener('input', (e) => {
  if (/^#[0-9a-f]{6}$/i.test(e.target.value.trim())) {
    document.getElementById('agTextPicker').value = e.target.value.trim();
  }
  renderAgeGroupPreview();
});
document.getElementById('agPreviewThemeBtn').addEventListener('click', (e) => {
  agPreviewLight = !agPreviewLight;
  e.target.textContent = agPreviewLight ? 'Preview: Light' : 'Preview: Dark';
  renderAgeGroupPreview();
});
document.getElementById('agPaletteSwatches').addEventListener('click', (e) => {
  const btn = e.target.closest('[data-palette-hex]');
  if (!btn) return;
  const hex = btn.getAttribute('data-palette-hex');
  document.getElementById('agColorPicker').value = hex;
  document.getElementById('agColorHex').value = hex;
  renderAgeGroupPreview();
});
document.getElementById('agResetFormBtn').addEventListener('click', resetAgeGroupForm);

document.getElementById('ageGroupForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const editId = document.getElementById('agEditId').value.trim();
  const autoText = document.getElementById('agAutoTextCheck').checked;
  const payload = {
    label: document.getElementById('agLabelInput').value.trim(),
    bannerBg: document.getElementById('agColorHex').value.trim(),
    autoText,
    aliases: document.getElementById('agAliasesInput').value,
    isDefault: document.getElementById('agIsDefaultCheck').checked
  };
  if (!autoText) payload.bannerText = document.getElementById('agTextHex').value.trim();

  const url = editId ? `/api/age-groups/${encodeURIComponent(editId)}` : '/api/age-groups';
  const method = editId ? 'PATCH' : 'POST';
  const res = await apiFetch(url, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not save age group.', { isError: true });
    return;
  }
  resetAgeGroupForm();
  lastStateEtag = null;
  await fetchServerState(true);
  await fetchAgeGroupsDetailed();
  showAdminToast(`${editId ? 'Updated' : 'Created'} age group "${data.ageGroup.label}".`);
});

document.getElementById('adminAgeGroupsBody').addEventListener('click', async (e) => {
  const editBtn = e.target.closest('[data-ag-edit]');
  if (editBtn) {
    const gid = editBtn.getAttribute('data-ag-edit');
    const ag = ageGroupsMap[gid];
    if (ag) populateAgeGroupFormForEdit(ag);
    return;
  }

  const moveBtn = e.target.closest('[data-ag-move]');
  if (moveBtn && !moveBtn.disabled) {
    const gid = moveBtn.getAttribute('data-ag-move');
    const dir = Number(moveBtn.getAttribute('data-ag-dir'));
    const ids = ageGroups.map(g => g.id);
    const idx = ids.indexOf(gid);
    const target = idx + dir;
    if (idx < 0 || target < 0 || target >= ids.length) return;
    [ids[idx], ids[target]] = [ids[target], ids[idx]];
    const res = await apiFetch('/api/age-groups/reorder', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ order: ids })
    });
    if (res.ok) {
      lastStateEtag = null;
      await fetchServerState(true);
      await fetchAgeGroupsDetailed();
      showAdminToast('Updated age group order.');
    }
    return;
  }

  const delBtn = e.target.closest('[data-ag-delete]');
  if (delBtn) {
    const gid = delBtn.getAttribute('data-ag-delete');
    const ag = ageGroupsMap[gid];
    if (!ag) return;
    const res = await apiFetch(`/api/age-groups/${encodeURIComponent(gid)}`, { method: 'DELETE' });
    const data = await res.json().catch(() => ({}));
    if (res.status === 409 && data.code === 'REASSIGN_REQUIRED') {
      openDeleteAgeModal(gid, data.classCount, data.roomCount);
      return;
    }
    if (!res.ok) {
      showAdminToast(data.error || 'Could not delete age group.', { isError: true });
      return;
    }
    lastStateEtag = null;
    await fetchServerState(true);
    await fetchAgeGroupsDetailed();
    showAdminToast(`Deleted age group "${ag.label}".`);
  }
});

document.getElementById('closeDeleteAgeModalBtn').addEventListener('click', () => document.getElementById('deleteAgeModal').classList.add('hidden'));
document.getElementById('cancelDeleteAgeBtn').addEventListener('click', () => document.getElementById('deleteAgeModal').classList.add('hidden'));
document.getElementById('deleteAgeForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!pendingDeleteAgeGroupId) return;
  const reassignTo = document.getElementById('deleteAgeReassignSelect').value;
  const res = await apiFetch(`/api/age-groups/${encodeURIComponent(pendingDeleteAgeGroupId)}`, {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reassignTo })
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not reassign and delete age group.', { isError: true });
    return;
  }
  document.getElementById('deleteAgeModal').classList.add('hidden');
  pendingDeleteAgeGroupId = null;
  lastStateEtag = null;
  await fetchServerState(true);
  await fetchAgeGroupsDetailed();
  showAdminToast(`Reassigned ${data.reassignedClasses} class(es) and deleted age group.`);
});

async function bulkSetRoomsUnoccupied(unoccupied, opts = {}) {
  const payload = opts.all
    ? { unoccupied: Boolean(unoccupied), all: true }
    : { unoccupied: Boolean(unoccupied), roomIds: opts.roomIds || [] };
  const res = await apiFetch('/api/rooms/unoccupied', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not update room occupancy.', { isError: true });
    return;
  }
  lastStateEtag = null;
  await fetchServerState(true);
  fetchAuditLog();
  const scopeTxt = opts.all ? 'all rooms' : `${data.updatedCount} room(s)`;
  showAdminToast(unoccupied ? `Set ${scopeTxt} to Unoccupied.` : `Resumed scheduled display for ${scopeTxt}.`);
}

document.getElementById('selectAllRoomsCheckBtn').addEventListener('click', () => {
  const query = (document.getElementById('adminSearch').value || '').trim().toLowerCase();
  roomsList.forEach(room => {
    if (!query || room.id.toLowerCase().includes(query) || room.name.toLowerCase().includes(query)) {
      selectedAdminRoomIds.add(room.id);
    }
  });
  renderAdminPanel();
});

document.getElementById('clearSelectedRoomsBtn').addEventListener('click', () => {
  selectedAdminRoomIds.clear();
  renderAdminPanel();
});

document.getElementById('markSelectedUnoccupiedBtn').addEventListener('click', () => {
  const ids = [...selectedAdminRoomIds];
  if (!ids.length) return;
  bulkSetRoomsUnoccupied(true, { roomIds: ids });
});

document.getElementById('resumeSelectedRoomsBtn').addEventListener('click', () => {
  const ids = [...selectedAdminRoomIds];
  if (!ids.length) return;
  bulkSetRoomsUnoccupied(false, { roomIds: ids });
});

document.getElementById('markAllUnoccupiedBtn').addEventListener('click', () => {
  if (!window.confirm('Set ALL rooms to Unoccupied? (Up Next and active Room Themes remain visible.)')) return;
  bulkSetRoomsUnoccupied(true, { all: true });
});

document.getElementById('resumeAllRoomsBtn').addEventListener('click', () => {
  bulkSetRoomsUnoccupied(false, { all: true });
});

document.getElementById('adminRoomsGrid').addEventListener('change', async (e) => {
  const selectRoomId = e.target.getAttribute('data-select-room');
  if (selectRoomId) {
    if (e.target.checked) selectedAdminRoomIds.add(selectRoomId);
    else selectedAdminRoomIds.delete(selectRoomId);
    updateRoomOccupancyBar();
    return;
  }
  const roomId = e.target.getAttribute('data-age-room');
  if (roomId && roomsMap[roomId]) {
    const prevOverride = roomsMap[roomId].overrideAgeGroupId;
    const nextOverride = e.target.value || null;
    const updated = await patchRoom(roomId, { overrideAgeGroupId: nextOverride });
    if (updated) {
      renderAdminPanel();
      renderScheduleTable();
      renderDisplay();
      fetchAuditLog();
      showAdminToast(`Updated color override for ${updated.name}.`, {
        onUndo: async () => {
          const reverted = await patchRoom(roomId, { overrideAgeGroupId: prevOverride });
          if (reverted) { renderAdminPanel(); renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
        }
      });
    }
    return;
  }
  const nameRoomId = e.target.getAttribute('data-name-room');
  if (nameRoomId && roomsMap[nameRoomId]) {
    const val = e.target.value.trim();
    if (val) {
      flushDebounced(`room-name:${nameRoomId}`, async () => {
        const updated = await patchRoom(nameRoomId, { name: val });
        if (updated) { populateSelectors(); renderScheduleTable(); renderDisplay(); }
      });
    }
    return;
  }
  const noteRoomId = e.target.getAttribute('data-note-room');
  if (noteRoomId && roomsMap[noteRoomId]) {
    const val = e.target.value;
    flushDebounced(`room-note:${noteRoomId}`, async () => {
      const updated = await patchRoom(noteRoomId, { note: val });
      if (updated) { renderDisplay(); fetchAuditLog(); }
    });
  }
});

document.getElementById('adminRoomsGrid').addEventListener('input', (e) => {
  const nameRoomId = e.target.getAttribute('data-name-room');
  if (nameRoomId && roomsMap[nameRoomId]) {
    const val = e.target.value;
    roomsMap[nameRoomId].name = val;
    renderDisplay();
    scheduleDebounced(`room-name:${nameRoomId}`, async () => {
      if (!val.trim()) return;
      const updated = await patchRoom(nameRoomId, { name: val.trim() });
      if (updated) { populateSelectors(); renderScheduleTable(); renderDisplay(); }
    });
    return;
  }
  const roomId = e.target.getAttribute('data-note-room');
  if (roomId && roomsMap[roomId]) {
    const val = e.target.value;
    roomsMap[roomId].note = val;
    renderDisplay();
    scheduleDebounced(`room-note:${roomId}`, async () => {
      const updated = await patchRoom(roomId, { note: val });
      if (updated) { renderDisplay(); fetchAuditLog(); }
    });
  }
});

document.getElementById('adminRoomsGrid').addEventListener('click', async (e) => {
  const unoccBtn = e.target.closest('[data-toggle-unoccupied]');
  if (unoccBtn) {
    const roomId = unoccBtn.getAttribute('data-toggle-unoccupied');
    const room = roomsMap[roomId];
    if (!room) return;
    const prevState = Boolean(room.forceUnoccupied);
    const nextState = !prevState;
    const updated = await patchRoom(roomId, { forceUnoccupied: nextState });
    if (updated) {
      renderAdminPanel();
      renderDisplay();
      fetchAuditLog();
      showAdminToast(
        nextState ? `Set ${updated.name} to Unoccupied.` : `Resumed scheduled display for ${updated.name}.`,
        {
          onUndo: async () => {
            const reverted = await patchRoom(roomId, { forceUnoccupied: prevState });
            if (reverted) { renderAdminPanel(); renderDisplay(); fetchAuditLog(); }
          }
        }
      );
    }
    return;
  }
  const previewBtn = e.target.closest('[data-preview-room]');
  if (previewBtn) {
    document.getElementById('roomSelect').value = previewBtn.getAttribute('data-preview-room');
    renderDisplay();
    switchTab('display');
    return;
  }
  const copyBtn = e.target.closest('[data-copy-link]');
  if (copyBtn) {
    const roomId = copyBtn.getAttribute('data-copy-link');
    if (TENANT_SLUG) {
      const link = `${window.location.origin}/d/${encodeURIComponent(TENANT_SLUG)}/${encodeURIComponent(roomId)}`;
      copyTextToClipboard(link);
      showAdminToast(`Copied iPad kiosk link for Room ${roomId}: /d/${TENANT_SLUG}/${roomId}`);
    } else {
      const base = window.location.href.split('?')[0];
      copyTextToClipboard(`${base}?room=${encodeURIComponent(roomId)}&kiosk=1`);
      showAdminToast(`Copied iPad kiosk link for Room ${roomId}: ?room=${encodeURIComponent(roomId)}&kiosk=1`);
    }
    return;
  }
  const delBtn = e.target.closest('[data-delete-room]');
  if (delBtn) {
    const roomId = delBtn.getAttribute('data-delete-room');
    const room = roomsMap[roomId];
    if (!room) return;
    if (!window.confirm(`Delete "${room.name}"? Any classes assigned to this room will be preserved as Unassigned.`)) return;
    const res = await apiFetch(`/api/rooms/${encodeURIComponent(roomId)}`, { method: 'DELETE' });
    if (res.status === 401) { handleAuthExpired(); return; }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showAdminToast(data.error || 'Could not delete room.', { isError: true }); return; }
    lastStateEtag = null;
    await fetchServerState(true);
    showAdminToast(`Deleted room "${room.name}" (${data.unassignedClassCount} class(es) moved to Unassigned).`);
  }
});

document.getElementById('adminClassesBody').addEventListener('click', async (e) => {
  const archiveBtn = e.target.closest('[data-open-archive]');
  if (archiveBtn) {
    openArchiveModal(Number(archiveBtn.getAttribute('data-open-archive')));
    return;
  }
  const unarchiveBtn = e.target.closest('[data-open-unarchive]');
  if (unarchiveBtn) {
    openUnarchiveModal(Number(unarchiveBtn.getAttribute('data-open-unarchive')));
    return;
  }
  const swapBtn = e.target.closest('[data-open-swap]');
  if (swapBtn) {
    openSwapModal(Number(swapBtn.getAttribute('data-open-swap')));
    return;
  }
  const delBtn = e.target.closest('[data-delete-class]');
  if (delBtn) {
    const classId = Number(delBtn.getAttribute('data-delete-class'));
    const item = scheduleList.find(c => c.id === classId);
    if (!item) return;
    if (!window.confirm(`Delete class "${item.title}"?`)) return;
    const res = await apiFetch(`/api/classes/${classId}`, { method: 'DELETE' });
    if (res.status === 401) { handleAuthExpired(); return; }
    if (!res.ok) { showAdminToast('Could not delete class.', { isError: true }); return; }
    lastStateEtag = null;
    await fetchServerState(true);
    showAdminToast(`Deleted class "${item.title}".`);
    return;
  }
  const btn = e.target.closest('[data-toggle-cancel]');
  if (!btn) return;
  const classId = Number(btn.getAttribute('data-toggle-cancel'));
  const item = scheduleList.find(c => c.id === classId);
  if (!item) return;
  const prevCancelled = item.cancelled;
  const nextCancelled = !prevCancelled;
  const updated = await patchClass(classId, { cancelled: nextCancelled });
  if (updated) {
    renderAdminPanel();
    renderDisplay();
    fetchAuditLog();
    showAdminToast(`${nextCancelled ? 'Cancelled' : 'Restored'} "${updated.title}".`, {
      onUndo: async () => {
        const reverted = await patchClass(classId, { cancelled: prevCancelled });
        if (reverted) { renderAdminPanel(); renderDisplay(); fetchAuditLog(); }
      }
    });
  }
});

document.getElementById('adminClassesBody').addEventListener('change', async (e) => {
  const startDateEditId = e.target.getAttribute('data-edit-start-date');
  if (startDateEditId) {
    const classId = Number(startDateEditId);
    const item = scheduleList.find(c => c.id === classId);
    if (!item) return;
    const prevStart = item.startDate;
    const nextStart = e.target.value || null;
    const updated = await patchClass(classId, { startDate: nextStart });
    if (updated) {
      renderAdminPanel();
      renderScheduleTable();
      renderDisplay();
      fetchAuditLog();
      showAdminToast(`Updated start date for "${updated.title}".`, {
        onUndo: async () => {
          const reverted = await patchClass(classId, { startDate: prevStart });
          if (reverted) { renderAdminPanel(); renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
        }
      });
    } else {
      renderAdminPanel();
    }
    return;
  }
  const endDateEditId = e.target.getAttribute('data-edit-end-date');
  if (endDateEditId) {
    const classId = Number(endDateEditId);
    const item = scheduleList.find(c => c.id === classId);
    if (!item) return;
    const prevEnd = item.endDate;
    const nextEnd = e.target.value || null;
    const updated = await patchClass(classId, { endDate: nextEnd, isContinuous: !nextEnd });
    if (updated) {
      populateSelectors();
      renderAdminPanel();
      renderScheduleTable();
      renderDisplay();
      fetchAuditLog();
      showAdminToast(`Updated end date for "${updated.title}".`, {
        onUndo: async () => {
          const reverted = await patchClass(classId, { endDate: prevEnd, isContinuous: !prevEnd });
          if (reverted) { populateSelectors(); renderAdminPanel(); renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
        }
      });
    } else {
      renderAdminPanel();
    }
    return;
  }
  const contEditId = e.target.getAttribute('data-edit-continuous');
  if (contEditId) {
    const classId = Number(contEditId);
    const item = scheduleList.find(c => c.id === classId);
    if (!item) return;
    const prevEnd = item.endDate;
    const nextCont = Boolean(e.target.checked);
    const nextEnd = nextCont ? null : computeDefaultEndDate(item.startDate || getChurchTodayStr(), item.day);
    const updated = await patchClass(classId, { isContinuous: nextCont, endDate: nextEnd });
    if (updated) {
      populateSelectors();
      renderAdminPanel();
      renderScheduleTable();
      renderDisplay();
      fetchAuditLog();
      showAdminToast(`${nextCont ? 'Set Continuous' : `Set end date ${updated.endDate}`} for "${updated.title}".`, {
        onUndo: async () => {
          const reverted = await patchClass(classId, { isContinuous: !prevEnd, endDate: prevEnd });
          if (reverted) { populateSelectors(); renderAdminPanel(); renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
        }
      });
    } else {
      renderAdminPanel();
    }
    return;
  }
  const roomEditId = e.target.getAttribute('data-edit-room');
  if (roomEditId) {
    const classId = Number(roomEditId);
    const item = scheduleList.find(c => c.id === classId);
    if (!item) return;
    const prevRoom = item.room;
    const nextRoom = e.target.value || null;
    const updated = await patchClass(classId, { roomId: nextRoom });
    if (updated) {
      renderAdminPanel();
      renderScheduleTable();
      renderDisplay();
      showAdminToast(`Moved "${updated.title}" to ${nextRoom ? `Room ${nextRoom}` : 'Unassigned'}.`, {
        onUndo: async () => {
          const reverted = await patchClass(classId, { roomId: prevRoom });
          if (reverted) { renderAdminPanel(); renderScheduleTable(); renderDisplay(); }
        }
      });
    }
    return;
  }
  const ageId = e.target.getAttribute('data-edit-age');
  if (ageId) {
    const classId = Number(ageId);
    const item = scheduleList.find(c => c.id === classId);
    if (!item) return;
    const prevAge = item.ageGroupId;
    const nextAge = e.target.value;
    const updated = await patchClass(classId, { ageGroupId: nextAge });
    if (updated) {
      renderScheduleTable();
      renderDisplay();
      fetchAuditLog();
      showAdminToast(`Updated age group for "${updated.title}".`, {
        onUndo: async () => {
          const reverted = await patchClass(classId, { ageGroupId: prevAge });
          if (reverted) { renderAdminPanel(); renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
        }
      });
    }
    return;
  }
  const titleId = e.target.getAttribute('data-edit-title');
  if (titleId) {
    const classId = Number(titleId);
    const val = e.target.value;
    flushDebounced(`class-title:${classId}`, async () => {
      const updated = await patchClass(classId, { title: val });
      if (updated) { renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
    });
    return;
  }
  const leaderId = e.target.getAttribute('data-edit-leader');
  if (leaderId) {
    const classId = Number(leaderId);
    const val = e.target.value;
    flushDebounced(`class-leader:${classId}`, async () => {
      const updated = await patchClass(classId, { leader: val });
      if (updated) { renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
    });
  }
});

document.getElementById('adminClassesBody').addEventListener('input', (e) => {
  const titleId = e.target.getAttribute('data-edit-title');
  if (titleId) {
    const classId = Number(titleId);
    const item = scheduleList.find(c => c.id === classId);
    if (item) {
      const val = e.target.value;
      item.title = val;
      renderScheduleTable();
      renderDisplay();
      scheduleDebounced(`class-title:${classId}`, async () => {
        const updated = await patchClass(classId, { title: val });
        if (updated) { renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
      });
    }
  }
  const leaderId = e.target.getAttribute('data-edit-leader');
  if (leaderId) {
    const classId = Number(leaderId);
    const item = scheduleList.find(c => c.id === classId);
    if (item) {
      const val = e.target.value;
      item.leader = val;
      renderScheduleTable();
      renderDisplay();
      scheduleDebounced(`class-leader:${classId}`, async () => {
        const updated = await patchClass(classId, { leader: val });
        if (updated) { renderScheduleTable(); renderDisplay(); fetchAuditLog(); }
      });
    }
  }
});

document.getElementById('fileInput').addEventListener('change', (e) => { handleSpreadsheetFile(e.target.files[0]); e.target.value = ''; });
const dropZone = document.getElementById('dropZone');
dropZone.addEventListener('dragover', (e) => { e.preventDefault(); dropZone.classList.add('border-indigo-500'); });
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('border-indigo-500'));
dropZone.addEventListener('drop', (e) => { e.preventDefault(); dropZone.classList.remove('border-indigo-500'); handleSpreadsheetFile(e.dataTransfer.files[0]); });

// ============================================================================
// ROOM THEMES BUILDER, MULTI-GRAPHIC ASSETS, IMAGE-TO-THEME EXTRACTOR & ARCHIVING
// ============================================================================
let activeThemeListTab = 'active';
let activeArchiveThemeId = null;
let activeUnarchiveThemeId = null;
let currentThemeAssets = [];
let currentThemeExtractedPalette = [];
let activeSwatchTarget = 'banner';

function getSlotMeta(slotId) {
  return graphicSlots.find(s => s.id === slotId) || graphicSlots[graphicSlots.length - 1];
}

function getThemeSlotUrl(slotId) {
  const found = currentThemeAssets.find(a => a.slot === slotId && a.url);
  return found ? found.url : null;
}

function syncUploadLabelForSlot(slotId, force = false) {
  const labelInput = document.getElementById('themeUploadLabelInput');
  if (!labelInput) return;
  const cur = labelInput.value.trim();
  const isDefaultVal = !cur || graphicSlots.some(s => s.defaultLabel.toLowerCase() === cur.toLowerCase() || s.label.toLowerCase() === cur.toLowerCase());
  if (force || isDefaultVal) {
    labelInput.value = getSlotMeta(slotId).defaultLabel;
  }
}

function highlightGuideSlot(slotId) {
  document.querySelectorAll('[data-guide-slot]').forEach(btn => {
    const active = btn.getAttribute('data-guide-slot') === slotId;
    btn.classList.toggle('ring-2', active);
    btn.classList.toggle('ring-white/70', active);
  });
}

function renderThemeAssetsList() {
  const wrap = document.getElementById('themeAssetsList');
  const extractAllBtn = document.getElementById('themeExtractAllBtn');
  if (!wrap) return;

  if (extractAllBtn) {
    extractAllBtn.classList.toggle('hidden', currentThemeAssets.length === 0);
    extractAllBtn.textContent = currentThemeAssets.length > 1
      ? `Build Theme from All ${currentThemeAssets.length} Graphics`
      : 'Rebuild Theme from Graphic';
  }

  wrap.replaceChildren();
  if (!currentThemeAssets.length) {
    wrap.classList.add('hidden');
    return;
  }
  wrap.classList.remove('hidden');

  currentThemeAssets.forEach((asset, idx) => {
    const labelInput = el('input', {
      type: 'text',
      value: asset.label || getSlotMeta(asset.slot).defaultLabel,
      'data-asset-label': String(idx),
      placeholder: 'Graphic label',
      className: 'w-full min-w-[110px] bg-slate-800 text-slate-100 text-xs rounded-lg px-2 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500'
    });

    const slotSelect = el('select', {
      'data-asset-slot': String(idx),
      className: 'bg-slate-800 text-slate-200 text-xs rounded-lg px-2 py-1 border border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500'
    }, graphicSlots.map(s => el('option', {
      value: s.id,
      text: s.label,
      selected: asset.slot === s.id
    })));

    const row = el('div', {
      className: 'flex flex-wrap sm:flex-nowrap items-center gap-2.5 rounded-xl bg-slate-900/90 border border-slate-800 px-3 py-2'
    }, [
      el('img', {
        src: asset.url,
        alt: asset.label || asset.slot,
        className: 'w-12 h-10 rounded-lg object-contain bg-slate-950 border border-slate-700 p-0.5 shrink-0'
      }),
      el('div', { className: 'flex-1 min-w-[140px] grid grid-cols-1 sm:grid-cols-2 gap-1.5' }, [
        labelInput,
        slotSelect
      ]),
      el('div', { className: 'flex items-center gap-1.5 shrink-0' }, [
        el('button', {
          type: 'button',
          'data-asset-extract': String(idx),
          title: 'Extract colors & fonts from this graphic',
          className: 'px-2 py-1 rounded-lg text-[11px] font-semibold bg-indigo-600/20 hover:bg-indigo-600/35 text-indigo-300 border border-indigo-500/40 transition',
          text: 'Build Theme'
        }),
        el('button', {
          type: 'button',
          'data-asset-remove': String(idx),
          className: 'px-2 py-1 rounded-lg text-[11px] font-semibold bg-rose-600/15 hover:bg-rose-600/30 text-rose-300 border border-rose-500/30 transition',
          text: 'Remove'
        })
      ])
    ]);
    wrap.appendChild(row);
  });
}

function populateThemeFontSelects() {
  const hSel = document.getElementById('themeFontHeadingSelect');
  const bSel = document.getElementById('themeFontBodySelect');
  if (!hSel || !bSel) return;
  const prevH = hSel.value || 'playful';
  const prevB = bSel.value || 'clean';
  hSel.replaceChildren();
  bSel.replaceChildren();
  fontPresets.forEach(fp => {
    hSel.appendChild(el('option', { value: fp.id, text: fp.label, style: { fontFamily: fp.stack } }));
    bSel.appendChild(el('option', { value: fp.id, text: fp.label, style: { fontFamily: fp.stack } }));
  });
  hSel.value = fontPresets.some(f => f.id === prevH) ? prevH : 'modern';
  bSel.value = fontPresets.some(f => f.id === prevB) ? prevB : 'clean';
}

function renderThemeStarterButtons() {
  const wrap = document.getElementById('themeStarterButtons');
  if (!wrap) return;
  wrap.replaceChildren();
  starterThemePresets.forEach(preset => {
    const btn = el('button', {
      type: 'button',
      'data-starter-theme': preset.id,
      className: 'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition'
    }, [
      el('span', { className: 'w-3 h-3 rounded-full border border-white/30', style: { backgroundColor: preset.bannerBg } }),
      el('span', { text: preset.label })
    ]);
    wrap.appendChild(btn);
  });
}

function renderThemeRoomChecklist(selectedIds = null) {
  const wrap = document.getElementById('themeRoomChecklistWrap');
  if (!wrap) return;
  const currentChecked = selectedIds !== null
    ? new Set(selectedIds)
    : new Set([...wrap.querySelectorAll('input[data-theme-room-check]:checked')].map(i => i.value));
  const allRoomsMode = document.getElementById('themeApplyAllRoomsCheck').checked;
  wrap.classList.toggle('opacity-40', allRoomsMode);
  wrap.classList.toggle('pointer-events-none', allRoomsMode);
  const bulkBtns = document.getElementById('themeRoomBulkBtns');
  if (bulkBtns) bulkBtns.classList.toggle('hidden', allRoomsMode);

  wrap.replaceChildren();
  roomsList.forEach(room => {
    const chk = el('input', {
      type: 'checkbox',
      value: room.id,
      'data-theme-room-check': '1',
      className: 'accent-indigo-500 shrink-0'
    });
    chk.checked = currentChecked.has(room.id);
    wrap.appendChild(
      el('label', { className: 'flex items-center gap-1.5 text-xs text-slate-300 bg-slate-900/70 px-2 py-1.5 rounded-lg border border-slate-800 cursor-pointer truncate' }, [
        chk,
        el('span', { className: 'truncate', title: room.name, text: room.name })
      ])
    );
  });
}

function renderThemeExtractedSwatches() {
  const wrap = document.getElementById('themeExtractedWrap');
  const list = document.getElementById('themeExtractedSwatches');
  if (!wrap || !list) return;
  if (!currentThemeExtractedPalette.length) {
    wrap.classList.add('hidden');
    return;
  }
  wrap.classList.remove('hidden');
  list.replaceChildren();
  currentThemeExtractedPalette.forEach(hex => {
    list.appendChild(
      el('button', {
        type: 'button',
        'data-extracted-hex': hex,
        title: `Apply ${hex} to ${activeSwatchTarget}`,
        className: 'inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 text-[11px] font-mono text-slate-200 transition cursor-pointer'
      }, [
        el('span', { className: 'w-4 h-4 rounded-full border border-white/30', style: { backgroundColor: hex } }),
        el('span', { text: hex })
      ])
    );
  });
}

function showThemeImageStatus(msg, isError = false) {
  const elBox = document.getElementById('themeImageStatus');
  if (!elBox) return;
  if (!msg) {
    elBox.classList.add('hidden');
    return;
  }
  elBox.textContent = msg;
  elBox.className = isError
    ? 'rounded-lg px-3 py-2 text-xs font-medium bg-rose-500/15 text-rose-300 border border-rose-500/30'
    : 'rounded-lg px-3 py-2 text-xs font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30';
  elBox.classList.remove('hidden');
}

function applyThemePackageToForm(pkg, opts = {}) {
  const setColor = (pickerId, hexId, val) => {
    if (!val || !/^#[0-9a-f]{6}$/i.test(val)) return;
    document.getElementById(pickerId).value = val;
    document.getElementById(hexId).value = val;
  };
  setColor('themeBannerPicker', 'themeBannerHex', pkg.bannerBg);
  setColor('themeAccentPicker', 'themeAccentHex', pkg.accentColor);
  setColor('themeCardBgPicker', 'themeCardBgHex', pkg.cardBg);
  setColor('themePageBgPicker', 'themePageBgHex', pkg.pageBg || pkg.bgOverlayColor);
  if (pkg.cardSurface) document.getElementById('themeCardSurfaceSelect').value = pkg.cardSurface;
  if (typeof pkg.cardOpacity === 'number') {
    const pct = Math.round(pkg.cardOpacity * 100);
    document.getElementById('themeCardOpacityInput').value = String(pct);
    document.getElementById('themeCardOpacityLabel').textContent = `${pct}%`;
  }
  if (typeof pkg.bgOverlayOpacity === 'number') {
    const pct = Math.round(pkg.bgOverlayOpacity * 100);
    document.getElementById('themeOverlayOpacityInput').value = String(pct);
    document.getElementById('themeOverlayOpacityLabel').textContent = `${pct}%`;
  }
  if (pkg.fontHeading) document.getElementById('themeFontHeadingSelect').value = pkg.fontHeading;
  if (pkg.fontBody) document.getElementById('themeFontBodySelect').value = pkg.fontBody;

  if (opts.fillNameIfEmpty) {
    const nameEl = document.getElementById('themeNameInput');
    if (!nameEl.value.trim() && (pkg.suggestedName || pkg.name)) {
      nameEl.value = pkg.suggestedName || pkg.name;
    }
    const badgeEl = document.getElementById('themeCustomBadgeInput');
    if (!badgeEl.value.trim() && (pkg.suggestedBadge || pkg.customBadge)) {
      badgeEl.value = pkg.suggestedBadge || pkg.customBadge;
    }
  } else if (opts.forceMeta) {
    if (pkg.name) document.getElementById('themeNameInput').value = pkg.name;
    document.getElementById('themeCustomBadgeInput').value = pkg.customBadge || '';
  }

  if (Array.isArray(pkg.extractedPalette)) {
    currentThemeExtractedPalette = pkg.extractedPalette;
    renderThemeExtractedSwatches();
  }
  const tag = document.getElementById('themePreviewExtractorTag');
  if (tag) {
    if (pkg.extractor === 'gemini') {
      tag.textContent = 'Generated by Gemini AI';
      tag.classList.remove('hidden');
    } else if (pkg.extractor === 'pillow') {
      tag.textContent = 'Extracted via Pillow';
      tag.classList.remove('hidden');
    } else {
      tag.classList.add('hidden');
    }
  }
  renderThemeLivePreview();
}

function renderThemeLivePreview() {
  const validHex = (val, fallback) => (/^#[0-9a-f]{6}$/i.test(String(val || '').trim()) ? String(val).trim() : fallback);
  const bannerBg = validHex(document.getElementById('themeBannerHex').value, '#0f766e');
  const bannerText = pickAutoTextColor(bannerBg);
  const accentColor = validHex(document.getElementById('themeAccentHex').value, '#f59e0b');
  const cardSurface = document.getElementById('themeCardSurfaceSelect').value || 'dark';
  const cardBg = validHex(document.getElementById('themeCardBgHex').value, cardSurface === 'light' ? '#ffffff' : '#1e293b');
  const pageBg = validHex(document.getElementById('themePageBgHex').value, '#0f172a');
  const cardOpacity = Number(document.getElementById('themeCardOpacityInput').value || 84) / 100;
  const overlayOpacity = Number(document.getElementById('themeOverlayOpacityInput').value || 45) / 100;
  const fontHeading = document.getElementById('themeFontHeadingSelect').value || 'modern';
  const fontBody = document.getElementById('themeFontBodySelect').value || 'clean';
  const customBadge = document.getElementById('themeCustomBadgeInput').value.trim();
  const overrideBanner = document.getElementById('themeOverrideBannerCheck').checked;

  document.getElementById('themeCardOpacityLabel').textContent = `${Math.round(cardOpacity * 100)}%`;
  document.getElementById('themeOverlayOpacityLabel').textContent = `${Math.round(overlayOpacity * 100)}%`;

  const ratio = calcContrastRatio(bannerBg, bannerText);
  const contrastBadge = document.getElementById('themeContrastBadge');
  contrastBadge.textContent = `Banner Contrast ${ratio}:1 · ${ratio >= 7 ? 'WCAG AAA' : (ratio >= 4.5 ? 'WCAG AA' : 'Low')}`;
  contrastBadge.className = ratio >= 4.5
    ? 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
    : 'inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-semibold border bg-amber-500/15 text-amber-300 border-amber-500/30';

  const miniFrame = document.getElementById('themeMiniFrame');
  const miniBanner = document.getElementById('themeMiniBanner');
  const miniBannerArt = document.getElementById('themeMiniBannerArt');
  const miniBody = document.getElementById('themeMiniBody');
  const miniOverlay = document.getElementById('themeMiniOverlay');
  const miniCorner = document.getElementById('themeMiniCorner');
  const miniCard = document.getElementById('themeMiniCard');
  const miniUpNext = document.getElementById('themeMiniUpNext');
  const miniRoom = document.getElementById('themeMiniRoom');
  const miniClass = document.getElementById('themeMiniClass');
  const miniTime = document.getElementById('themeMiniTime');
  const miniLogo = document.getElementById('themeMiniLogo');
  const miniEventLogo = document.getElementById('themeMiniEventLogo');
  const miniUpdated = document.getElementById('themeMiniUpdated');

  const hStack = getFontStack(fontHeading);
  const bStack = getFontStack(fontBody);
  miniFrame.style.fontFamily = bStack;
  miniRoom.style.fontFamily = hStack;
  miniClass.style.fontFamily = hStack;
  miniTime.style.fontFamily = hStack;

  miniBanner.style.backgroundColor = overrideBanner ? bannerBg : '#0369a1';
  miniBanner.style.color = overrideBanner ? bannerText : '#ffffff';
  document.getElementById('themeMiniBadge').textContent = customBadge || 'Kids';

  const bannerUrl = getThemeSlotUrl('banner');
  if (miniBannerArt) {
    if (bannerUrl) {
      miniBannerArt.style.backgroundImage = `url("${bannerUrl}")`;
      miniBannerArt.classList.remove('hidden');
    } else {
      miniBannerArt.style.backgroundImage = '';
      miniBannerArt.classList.add('hidden');
    }
  }

  const bgUrl = getThemeSlotUrl('background');
  miniBody.style.backgroundColor = pageBg;
  if (bgUrl) {
    miniBody.style.backgroundImage = `url("${bgUrl}")`;
    miniBody.style.backgroundSize = 'cover';
    miniBody.style.backgroundPosition = 'center';
    miniOverlay.style.backgroundColor = hexToRgba(pageBg, overlayOpacity);
    miniOverlay.classList.remove('hidden');
  } else {
    miniBody.style.backgroundImage = '';
    miniOverlay.classList.add('hidden');
  }

  const cornerUrl = getThemeSlotUrl('corner');
  if (miniCorner) {
    if (cornerUrl) {
      miniCorner.setAttribute('src', cornerUrl);
      miniCorner.classList.remove('hidden');
    } else {
      miniCorner.classList.add('hidden');
      miniCorner.removeAttribute('src');
    }
  }

  const cardTxt = (cardSurface === 'light' && calcContrastRatio(cardBg, '#1c1f24') >= 4.5)
    ? '#1c1f24'
    : (calcContrastRatio(cardBg, '#ffffff') >= 4.5 ? '#ffffff' : '#1c1f24');
  miniCard.style.backgroundColor = hexToRgba(cardBg, cardOpacity);
  miniCard.style.color = cardTxt;
  miniUpNext.style.backgroundColor = hexToRgba(cardBg, Math.max(0.55, cardOpacity - 0.08));
  miniUpNext.style.color = cardTxt;
  document.getElementById('themeMiniProgress').style.backgroundColor = accentColor;

  const isLightCanvas = hexToLuminance(pageBg) > 0.42;
  const eventLogoUrl = getThemeSlotUrl('logo');
  const replaceChurchLogo = document.getElementById('themeReplaceChurchLogoCheck').checked;
  miniLogo.setAttribute('src', doorLogoSrc(isLightCanvas));
  miniLogo.classList.toggle('hidden', Boolean(eventLogoUrl && replaceChurchLogo));
  if (miniEventLogo) {
    if (eventLogoUrl) {
      miniEventLogo.setAttribute('src', eventLogoUrl);
      miniEventLogo.classList.remove('hidden');
    } else {
      miniEventLogo.classList.add('hidden');
      miniEventLogo.removeAttribute('src');
    }
  }
  miniUpdated.style.color = isLightCanvas ? '#475569' : '#cbd5e1';
}

function resetThemeForm() {
  const today = getChurchTodayStr();
  document.getElementById('themeEditId').value = '';
  document.getElementById('themeEditVersion').value = '';
  document.getElementById('themeFormHeading').textContent = 'Create Room Theme';
  document.getElementById('themeSubmitBtn').textContent = 'Create Theme';
  document.getElementById('themeResetFormBtn').classList.add('hidden');
  document.getElementById('themeNameInput').value = '';
  document.getElementById('themeCustomBadgeInput').value = '';
  document.getElementById('themeStartDateInput').value = today;
  document.getElementById('themeEndDateInput').value = addDaysDateStr(today, 6);
  document.getElementById('themeApplyAllRoomsCheck').checked = false;
  document.getElementById('themeOverrideBannerCheck').checked = true;
  document.getElementById('themeReplaceChurchLogoCheck').checked = false;
  document.getElementById('themeUploadSlotSelect').value = 'background';
  syncUploadLabelForSlot('background', true);
  highlightGuideSlot('background');
  currentThemeAssets = [];
  currentThemeExtractedPalette = [];
  showThemeImageStatus('');
  renderThemeAssetsList();
  renderThemeExtractedSwatches();
  renderThemeRoomChecklist([]);
  applyThemePackageToForm({
    bannerBg: '#0f766e',
    accentColor: '#f59e0b',
    cardSurface: 'dark',
    cardBg: '#1e293b',
    cardOpacity: 0.84,
    pageBg: '#0f172a',
    bgOverlayOpacity: 0.45,
    fontHeading: 'playful',
    fontBody: 'clean'
  });
}

function populateThemeFormForEdit(t, isDuplicate = false) {
  const today = getChurchTodayStr();
  document.getElementById('themeEditId').value = isDuplicate ? '' : String(t.id);
  document.getElementById('themeEditVersion').value = isDuplicate ? '' : String(t.version || 1);
  document.getElementById('themeFormHeading').textContent = isDuplicate ? `Duplicate Theme — ${t.name}` : `Edit Theme — ${t.name}`;
  document.getElementById('themeSubmitBtn').textContent = isDuplicate ? 'Create Duplicate Theme' : 'Save Theme';
  document.getElementById('themeResetFormBtn').classList.remove('hidden');
  document.getElementById('themeNameInput').value = isDuplicate ? `${t.name} (Copy)` : t.name;
  document.getElementById('themeCustomBadgeInput').value = t.customBadge || '';
  document.getElementById('themeStartDateInput').value = isDuplicate ? today : t.startDate;
  document.getElementById('themeEndDateInput').value = isDuplicate ? addDaysDateStr(today, 6) : t.endDate;
  document.getElementById('themeApplyAllRoomsCheck').checked = Boolean(t.applyAllRooms);
  document.getElementById('themeOverrideBannerCheck').checked = Boolean(t.overrideAgeBanner);
  document.getElementById('themeReplaceChurchLogoCheck').checked = Boolean(t.replaceChurchLogo);
  if (Array.isArray(t.assets) && t.assets.length) {
    currentThemeAssets = t.assets.map(a => ({
      slot: a.slot || 'custom',
      label: a.label || getSlotMeta(a.slot).defaultLabel,
      filename: a.filename,
      url: a.url || `/api/themes/assets/${a.filename}`
    }));
  } else if (t.bgImageFilename) {
    currentThemeAssets = [{
      slot: 'background',
      label: 'Background',
      filename: t.bgImageFilename,
      url: t.bgImageUrl || `/api/themes/assets/${t.bgImageFilename}`
    }];
  } else {
    currentThemeAssets = [];
  }
  currentThemeExtractedPalette = Array.isArray(t.extractedPalette) ? [...t.extractedPalette] : [];
  showThemeImageStatus(currentThemeAssets.length ? `Loaded ${currentThemeAssets.length} saved graphic(s).` : '');
  renderThemeAssetsList();
  renderThemeRoomChecklist(t.roomIds || []);
  applyThemePackageToForm({
    bannerBg: t.bannerBg,
    accentColor: t.accentColor,
    cardSurface: t.cardSurface,
    cardBg: t.cardBg,
    cardOpacity: t.cardOpacity,
    pageBg: t.pageBg,
    bgOverlayOpacity: t.bgOverlayOpacity,
    fontHeading: t.fontHeading,
    fontBody: t.fontBody,
    extractedPalette: currentThemeExtractedPalette
  });
}

async function fetchThemesDetailed() {
  try {
    const res = await fetch('/api/themes');
    if (!res.ok) return;
    const data = await res.json();
    themesList = data.themes || [];
    if (Array.isArray(data.fontPresets) && data.fontPresets.length) fontPresets = data.fontPresets;
    starterThemePresets = data.starterPresets || [];
    geminiThemesConfigured = Boolean(data.geminiConfigured);

    const extBadge = document.getElementById('themeExtractorBadge');
    if (extBadge) {
      extBadge.textContent = geminiThemesConfigured ? 'Image AI: Gemini + Pillow' : 'Image Extractor: Local Pillow';
      extBadge.className = geminiThemesConfigured
        ? 'inline-flex items-center px-2 py-0.5 rounded-lg text-[11px] font-semibold border bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
        : 'inline-flex items-center px-2 py-0.5 rounded-lg text-[11px] font-semibold border bg-slate-800 text-slate-300 border-slate-700';
    }

    populateThemeFontSelects();
    renderThemeStarterButtons();
    renderThemeRoomChecklist();
    if (!document.getElementById('themeEditId').value && !document.getElementById('themeStartDateInput').value) {
      resetThemeForm();
    } else {
      renderThemeLivePreview();
    }
    renderThemesTable();
  } catch (err) {}
}

function renderThemeRowsInto(tbody, rows, emptyMsg, today) {
  if (!tbody) return;
  tbody.replaceChildren();
  if (!rows.length) {
    tbody.appendChild(el('tr', {}, [
      el('td', {
        colspan: '5',
        className: 'px-4 py-6 text-center text-xs text-slate-500',
        text: emptyMsg
      })
    ]));
    return;
  }

  rows.forEach(t => {
    const itemArchived = isThemeArchived(t, today);
    const isActiveNow = !itemArchived && t.startDate <= today && today <= t.endDate;
    const isUpcoming = !itemArchived && today < t.startDate;

    let statusPill;
    if (itemArchived) {
      statusPill = el('span', {
        className: 'px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-amber-500/20 text-amber-300',
        text: t.archived ? 'Archived' : 'Ended'
      });
    } else if (isActiveNow) {
      statusPill = el('span', {
        className: 'px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-emerald-500/20 text-emerald-300',
        text: 'Active Now'
      });
    } else if (isUpcoming) {
      statusPill = el('span', {
        className: 'px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-indigo-500/20 text-indigo-300',
        text: 'Upcoming'
      });
    } else {
      statusPill = el('span', { className: 'px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-slate-700 text-slate-300', text: 'Scheduled' });
    }

    const thumbUrl = t.bgImageUrl || t.logoImageUrl || t.bannerImageUrl || (t.assets && t.assets[0] && t.assets[0].url) || null;
    const thumbNode = thumbUrl
      ? el('img', { src: thumbUrl, alt: t.name, className: 'w-12 h-8 rounded-lg object-cover border border-slate-700 shrink-0 bg-slate-950' })
      : el('span', { className: 'w-12 h-8 rounded-lg border border-white/20 shrink-0 inline-block', style: { backgroundColor: t.bannerBg } });
    const assetCount = Array.isArray(t.assets) ? t.assets.length : (t.bgImageFilename ? 1 : 0);

    const roomLabel = t.applyAllRooms
      ? 'All Rooms'
      : ((t.roomIds && t.roomIds.length) ? (t.roomIds.length <= 4 ? t.roomIds.join(', ') : `${t.roomIds.slice(0, 3).join(', ')} +${t.roomIds.length - 3}`) : 'No rooms');

    const fhObj = fontPresets.find(f => f.id === t.fontHeading) || fontPresets[0];
    const actionBtns = [
      el('button', { type: 'button', 'data-theme-edit': String(t.id), className: 'px-2 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-indigo-600 text-slate-200 hover:text-white border border-slate-700 transition', text: 'Edit' }),
      el('button', { type: 'button', 'data-theme-dup': String(t.id), className: 'px-2 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition', text: 'Clone' })
    ];
    if (itemArchived) {
      actionBtns.push(
        el('button', { type: 'button', 'data-theme-unarchive': String(t.id), className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-600/20 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-600/30 transition', text: 'Restore' })
      );
    } else {
      actionBtns.push(
        el('button', { type: 'button', 'data-theme-archive': String(t.id), className: 'px-2 py-1 rounded-lg text-xs font-semibold bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/30 transition', text: 'Archive' })
      );
    }
    actionBtns.push(
      el('button', { type: 'button', 'data-theme-delete': String(t.id), className: 'px-2 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-rose-600/30 text-slate-400 hover:text-rose-200 border border-slate-700 transition', text: 'Del' })
    );

    tbody.appendChild(
      el('tr', { className: 'hover:bg-slate-800/40' }, [
        el('td', { className: 'px-4 py-3' }, [
          el('div', { className: 'flex items-center gap-3' }, [
            thumbNode,
            el('div', {}, [
              el('div', { className: 'font-semibold text-white', text: t.name }),
              el('div', {
                className: 'text-xs text-slate-400',
                text: `${t.customBadge ? `Badge: "${t.customBadge}"` : (t.overrideAgeBanner ? 'Overrides banner color' : 'Keeps Age Group banner')}${assetCount > 0 ? ` · ${assetCount} graphic${assetCount === 1 ? '' : 's'}` : ''}`
              })
            ])
          ])
        ]),
        el('td', { className: 'px-4 py-3 text-xs text-slate-300', text: roomLabel }),
        el('td', { className: 'px-4 py-3 whitespace-nowrap text-xs space-y-1' }, [
          el('div', { className: 'text-slate-200', text: `${formatDateShort(t.startDate)} – ${formatDateShort(t.endDate)}` }),
          el('div', {}, [statusPill])
        ]),
        el('td', { className: 'px-4 py-3 text-xs' }, [
          el('div', { className: 'flex items-center gap-1.5 mb-1' }, [
            el('span', { className: 'w-3.5 h-3.5 rounded-full border border-white/25', title: `Banner ${t.bannerBg}`, style: { backgroundColor: t.bannerBg } }),
            el('span', { className: 'w-3.5 h-3.5 rounded-full border border-white/25', title: `Accent ${t.accentColor}`, style: { backgroundColor: t.accentColor } }),
            el('span', { className: 'w-3.5 h-3.5 rounded-full border border-white/25', title: `Card ${t.cardBg}`, style: { backgroundColor: t.cardBg } })
          ]),
          el('div', { className: 'text-slate-400', text: fhObj.label })
        ]),
        el('td', { className: 'px-4 py-3 text-right whitespace-nowrap' }, [
          el('div', { className: 'inline-flex items-center gap-1' }, actionBtns)
        ])
      ])
    );
  });
}

function renderThemesTable() {
  const today = getChurchTodayStr();
  const activeThemes = themesList.filter(t => !isThemeArchived(t, today));
  const archivedThemes = themesList.filter(t => isThemeArchived(t, today));

  const activeBadge = document.getElementById('activeThemesCountBadge');
  const archivedBadge = document.getElementById('archivedThemesCountBadge');
  if (activeBadge) activeBadge.textContent = String(activeThemes.length);
  if (archivedBadge) archivedBadge.textContent = String(archivedThemes.length);

  renderThemeRowsInto(
    document.getElementById('adminActiveThemesBody'),
    activeThemes,
    'No active or scheduled room themes yet. Build one below!',
    today
  );
  renderThemeRowsInto(
    document.getElementById('adminArchivedThemesBody'),
    archivedThemes,
    'No archived themes yet.',
    today
  );
}

async function extractThemePackageFromFilenames(filenames, labelDesc) {
  if (!filenames || !filenames.length) return;
  showThemeImageStatus(`Building theme package from ${labelDesc}...`, false);
  try {
    const res = await apiFetch('/api/themes/extract-package', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filenames })
    });
    if (res.status === 401) { handleAuthExpired(); return; }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showThemeImageStatus(data.error || 'Could not extract theme package.', true);
      return;
    }
    const pkg = data.suggestedPackage || {};
    applyThemePackageToForm(pkg, { fillNameIfEmpty: true });
    const via = pkg.extractor === 'gemini' ? 'Gemini AI' : 'local Pillow analysis';
    showThemeImageStatus(`Built editable theme package from ${labelDesc} via ${via}. Tweak any color or font below!`, false);
  } catch (err) {
    showThemeImageStatus(`Theme extraction error: ${err.message}`, true);
  }
}

async function handleThemeImageUploads(fileList) {
  const files = Array.from(fileList || []).filter(Boolean);
  if (!files.length) return;
  const remaining = Math.max(0, 10 - currentThemeAssets.length);
  if (remaining <= 0) {
    showThemeImageStatus('Maximum of 10 graphics per theme reached. Remove a graphic to upload another.', true);
    return;
  }
  const batch = files.slice(0, remaining);
  const slot = document.getElementById('themeUploadSlotSelect').value || 'background';
  const baseLabel = document.getElementById('themeUploadLabelInput').value.trim() || getSlotMeta(slot).defaultLabel;
  const shouldAutoExtract = currentThemeAssets.length === 0 || slot === 'background';

  let uploadedCount = 0;
  let lastPkg = null;
  for (let i = 0; i < batch.length; i++) {
    const file = batch[i];
    const isLast = i === batch.length - 1;
    const itemLabel = batch.length > 1 ? `${baseLabel} ${i + 1}` : baseLabel;
    showThemeImageStatus(`Uploading "${file.name}" (${i + 1}/${batch.length})...`, false);
    const form = new FormData();
    form.append('file', file);
    form.append('slot', slot);
    form.append('label', itemLabel);
    form.append('extract', (shouldAutoExtract && isLast) ? '1' : '0');
    try {
      const res = await apiFetch('/api/themes/upload-image', { method: 'POST', body: form });
      if (res.status === 401) { handleAuthExpired(); return; }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        showThemeImageStatus(data.error || `Could not process "${file.name}".`, true);
        continue;
      }
      const asset = data.asset || {
        slot,
        label: itemLabel,
        filename: data.bgImageFilename,
        url: data.bgImageUrl
      };
      currentThemeAssets.push(asset);
      uploadedCount += 1;
      if (data.suggestedPackage) lastPkg = data.suggestedPackage;
    } catch (err) {
      showThemeImageStatus(`Image upload error: ${err.message}`, true);
    }
  }

  renderThemeAssetsList();
  renderThemeLivePreview();

  if (uploadedCount > 0) {
    if (lastPkg) {
      applyThemePackageToForm(lastPkg, { fillNameIfEmpty: true });
      const via = lastPkg.extractor === 'gemini' ? 'Gemini AI' : 'local Pillow analysis';
      showThemeImageStatus(`Uploaded ${uploadedCount} graphic(s) into "${getSlotMeta(slot).label}" and built an editable theme package via ${via}.`, false);
    } else {
      showThemeImageStatus(`Uploaded ${uploadedCount} graphic(s) into "${getSlotMeta(slot).label}". Click "Build Theme" anytime to extract colors & fonts.`, false);
    }
  }
}

function openArchiveThemeModal(themeId) {
  const t = themesList.find(item => item.id === themeId);
  if (!t) return;
  activeArchiveThemeId = themeId;
  document.getElementById('archiveThemeError').classList.add('hidden');
  document.getElementById('archiveThemeSummary').textContent = `${t.name} · ${formatDateShort(t.startDate)} – ${formatDateShort(t.endDate)}`;
  document.getElementById('archiveThemeEndDateInput').value = getChurchTodayStr();
  document.getElementById('archiveThemeModal').classList.remove('hidden');
}

function openUnarchiveThemeModal(themeId) {
  const t = themesList.find(item => item.id === themeId);
  if (!t) return;
  activeUnarchiveThemeId = themeId;
  const today = getChurchTodayStr();
  document.getElementById('unarchiveThemeError').classList.add('hidden');
  document.getElementById('unarchiveThemeSummary').textContent = `${t.name} (Previously ${formatDateShort(t.startDate)} – ${formatDateShort(t.endDate)})`;
  document.getElementById('unarchiveThemeStartInput').value = today;
  document.getElementById('unarchiveThemeEndInput').value = addDaysDateStr(today, 6);
  document.getElementById('unarchiveThemeModal').classList.remove('hidden');
}

// Theme Builder Event Listeners
document.getElementById('themeStarterButtons').addEventListener('click', (e) => {
  const btn = e.target.closest('[data-starter-theme]');
  if (!btn) return;
  const preset = starterThemePresets.find(p => p.id === btn.getAttribute('data-starter-theme'));
  if (!preset) return;
  applyThemePackageToForm(preset, { forceMeta: !document.getElementById('themeEditId').value });
  showAdminToast(`Applied "${preset.label}" starter palette & fonts.`);
});

document.querySelectorAll('[data-swatch-target]').forEach(btn => {
  btn.addEventListener('click', () => {
    activeSwatchTarget = btn.getAttribute('data-swatch-target');
    document.querySelectorAll('[data-swatch-target]').forEach(b => {
      b.className = b.getAttribute('data-swatch-target') === activeSwatchTarget
        ? 'px-2 py-0.5 rounded bg-indigo-600 text-white font-semibold'
        : 'px-2 py-0.5 rounded text-slate-300 hover:text-white font-semibold';
    });
    renderThemeExtractedSwatches();
  });
});

document.getElementById('themeExtractedSwatches').addEventListener('click', (e) => {
  const btn = e.target.closest('[data-extracted-hex]');
  if (!btn) return;
  const hex = btn.getAttribute('data-extracted-hex');
  if (activeSwatchTarget === 'banner') {
    document.getElementById('themeBannerPicker').value = hex;
    document.getElementById('themeBannerHex').value = hex;
  } else if (activeSwatchTarget === 'accent') {
    document.getElementById('themeAccentPicker').value = hex;
    document.getElementById('themeAccentHex').value = hex;
  } else if (activeSwatchTarget === 'card') {
    document.getElementById('themeCardBgPicker').value = hex;
    document.getElementById('themeCardBgHex').value = hex;
  } else if (activeSwatchTarget === 'overlay') {
    document.getElementById('themePageBgPicker').value = hex;
    document.getElementById('themePageBgHex').value = hex;
  }
  renderThemeLivePreview();
});

document.querySelectorAll('[data-guide-slot]').forEach(btn => {
  btn.addEventListener('click', () => {
    const slotId = btn.getAttribute('data-guide-slot');
    const sel = document.getElementById('themeUploadSlotSelect');
    if (sel) sel.value = slotId;
    syncUploadLabelForSlot(slotId, false);
    highlightGuideSlot(slotId);
  });
});

document.getElementById('themeUploadSlotSelect').addEventListener('change', (e) => {
  const slotId = e.target.value;
  syncUploadLabelForSlot(slotId, false);
  highlightGuideSlot(slotId);
});

document.getElementById('themeImageInput').addEventListener('change', (e) => {
  handleThemeImageUploads(e.target.files);
  e.target.value = '';
});
const themeDropZone = document.getElementById('themeImageDropZone');
themeDropZone.addEventListener('dragover', (e) => { e.preventDefault(); themeDropZone.classList.add('border-indigo-500'); });
themeDropZone.addEventListener('dragleave', () => themeDropZone.classList.remove('border-indigo-500'));
themeDropZone.addEventListener('drop', (e) => {
  e.preventDefault();
  themeDropZone.classList.remove('border-indigo-500');
  handleThemeImageUploads(e.dataTransfer.files);
});

document.getElementById('themeExtractAllBtn').addEventListener('click', () => {
  if (!currentThemeAssets.length) return;
  extractThemePackageFromFilenames(
    currentThemeAssets.map(a => a.filename),
    currentThemeAssets.length > 1 ? `all ${currentThemeAssets.length} graphics` : `"${currentThemeAssets[0].label}"`
  );
});

document.getElementById('themeAssetsList').addEventListener('input', (e) => {
  const idxStr = e.target.getAttribute('data-asset-label');
  if (idxStr !== null) {
    const idx = Number(idxStr);
    if (currentThemeAssets[idx]) currentThemeAssets[idx].label = e.target.value;
  }
});

document.getElementById('themeAssetsList').addEventListener('change', (e) => {
  const idxStr = e.target.getAttribute('data-asset-slot');
  if (idxStr !== null) {
    const idx = Number(idxStr);
    if (currentThemeAssets[idx]) {
      const oldSlot = currentThemeAssets[idx].slot;
      const newSlot = e.target.value;
      currentThemeAssets[idx].slot = newSlot;
      if (!currentThemeAssets[idx].label || currentThemeAssets[idx].label === getSlotMeta(oldSlot).defaultLabel) {
        currentThemeAssets[idx].label = getSlotMeta(newSlot).defaultLabel;
        renderThemeAssetsList();
      }
      renderThemeLivePreview();
    }
  }
});

document.getElementById('themeAssetsList').addEventListener('click', (e) => {
  const extBtn = e.target.closest('[data-asset-extract]');
  if (extBtn) {
    const idx = Number(extBtn.getAttribute('data-asset-extract'));
    const asset = currentThemeAssets[idx];
    if (asset) extractThemePackageFromFilenames([asset.filename], `"${asset.label || asset.slot}"`);
    return;
  }
  const remBtn = e.target.closest('[data-asset-remove]');
  if (remBtn) {
    const idx = Number(remBtn.getAttribute('data-asset-remove'));
    currentThemeAssets.splice(idx, 1);
    if (!currentThemeAssets.length) {
      currentThemeExtractedPalette = [];
      showThemeImageStatus('');
      renderThemeExtractedSwatches();
    }
    renderThemeAssetsList();
    renderThemeLivePreview();
  }
});

document.getElementById('themeApplyAllRoomsCheck').addEventListener('change', () => renderThemeRoomChecklist());
document.getElementById('themeSelectAllRoomsBtn').addEventListener('click', () => renderThemeRoomChecklist(roomsList.map(r => r.id)));
document.getElementById('themeClearRoomsBtn').addEventListener('click', () => renderThemeRoomChecklist([]));
document.getElementById('themeResetFormBtn').addEventListener('click', resetThemeForm);

[
  ['themeBannerPicker', 'themeBannerHex'],
  ['themeAccentPicker', 'themeAccentHex'],
  ['themeCardBgPicker', 'themeCardBgHex'],
  ['themePageBgPicker', 'themePageBgHex']
].forEach(([pId, hId]) => {
  document.getElementById(pId).addEventListener('input', (e) => {
    document.getElementById(hId).value = e.target.value;
    renderThemeLivePreview();
  });
  document.getElementById(hId).addEventListener('input', (e) => {
    if (/^#[0-9a-f]{6}$/i.test(e.target.value.trim())) {
      document.getElementById(pId).value = e.target.value.trim();
    }
    renderThemeLivePreview();
  });
});

['themeCustomBadgeInput', 'themeOverrideBannerCheck', 'themeReplaceChurchLogoCheck', 'themeCardSurfaceSelect', 'themeCardOpacityInput', 'themeOverlayOpacityInput', 'themeFontHeadingSelect', 'themeFontBodySelect'].forEach(id => {
  const node = document.getElementById(id);
  if (!node) return;
  node.addEventListener('input', renderThemeLivePreview);
  node.addEventListener('change', () => {
    if (id === 'themeCardSurfaceSelect') {
      const surf = node.value;
      const defaultHex = surf === 'light' ? '#ffffff' : '#1e293b';
      document.getElementById('themeCardBgPicker').value = defaultHex;
      document.getElementById('themeCardBgHex').value = defaultHex;
    }
    renderThemeLivePreview();
  });
});

document.getElementById('themeBuilderForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const editId = document.getElementById('themeEditId').value.trim();
  const editVer = document.getElementById('themeEditVersion').value.trim();
  const applyAllRooms = document.getElementById('themeApplyAllRoomsCheck').checked;
  const roomIds = applyAllRooms
    ? []
    : [...document.querySelectorAll('#themeRoomChecklistWrap input[data-theme-room-check]:checked')].map(i => i.value);

  const bannerBg = document.getElementById('themeBannerHex').value.trim();
  const pageBg = document.getElementById('themePageBgHex').value.trim();
  const firstBgAsset = currentThemeAssets.find(a => a.slot === 'background');
  const payload = {
    name: document.getElementById('themeNameInput').value.trim(),
    customBadge: document.getElementById('themeCustomBadgeInput').value.trim(),
    startDate: document.getElementById('themeStartDateInput').value,
    endDate: document.getElementById('themeEndDateInput').value,
    applyAllRooms,
    roomIds,
    overrideAgeBanner: document.getElementById('themeOverrideBannerCheck').checked,
    replaceChurchLogo: document.getElementById('themeReplaceChurchLogoCheck').checked,
    bannerBg,
    bannerText: pickAutoTextColor(bannerBg),
    accentColor: document.getElementById('themeAccentHex').value.trim(),
    cardSurface: document.getElementById('themeCardSurfaceSelect').value,
    cardBg: document.getElementById('themeCardBgHex').value.trim(),
    cardOpacity: Number(document.getElementById('themeCardOpacityInput').value || 84) / 100,
    pageBg,
    bgOverlayColor: pageBg,
    bgOverlayOpacity: Number(document.getElementById('themeOverlayOpacityInput').value || 45) / 100,
    fontHeading: document.getElementById('themeFontHeadingSelect').value,
    fontBody: document.getElementById('themeFontBodySelect').value,
    bgImageFilename: firstBgAsset ? firstBgAsset.filename : null,
    assets: currentThemeAssets.map((a, idx) => ({
      slot: a.slot,
      label: (a.label || '').trim() || getSlotMeta(a.slot).defaultLabel,
      filename: a.filename,
      sortOrder: idx
    })),
    extractedPalette: currentThemeExtractedPalette
  };
  if (editId && editVer) payload.version = Number(editVer);

  const url = editId ? `/api/themes/${editId}` : '/api/themes';
  const method = editId ? 'PATCH' : 'POST';
  const res = await apiFetch(url, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAdminToast(data.error || 'Could not save room theme.', { isError: true });
    return;
  }
  resetThemeForm();
  lastStateEtag = null;
  await fetchServerState(true);
  await fetchThemesDetailed();
  const overlapNote = (data.overlaps && data.overlaps.length)
    ? ` Note: overlaps "${data.overlaps[0].name}" on shared room(s).`
    : '';
  showAdminToast(`${editId ? 'Updated' : 'Created'} theme "${data.theme.name}".${overlapNote}`);
});

async function handleThemeTableClick(e) {
  const editBtn = e.target.closest('[data-theme-edit]');
  if (editBtn) {
    const t = themesList.find(item => item.id === Number(editBtn.getAttribute('data-theme-edit')));
    if (t) {
      populateThemeFormForEdit(t, false);
      const formEl = document.getElementById('themeBuilderForm');
      if (formEl && formEl.scrollIntoView) formEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    return;
  }
  const dupBtn = e.target.closest('[data-theme-dup]');
  if (dupBtn) {
    const t = themesList.find(item => item.id === Number(dupBtn.getAttribute('data-theme-dup')));
    if (t) {
      populateThemeFormForEdit(t, true);
      const formEl = document.getElementById('themeBuilderForm');
      if (formEl && formEl.scrollIntoView) formEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    return;
  }
  const archBtn = e.target.closest('[data-theme-archive]');
  if (archBtn) {
    openArchiveThemeModal(Number(archBtn.getAttribute('data-theme-archive')));
    return;
  }
  const unarchBtn = e.target.closest('[data-theme-unarchive]');
  if (unarchBtn) {
    openUnarchiveThemeModal(Number(unarchBtn.getAttribute('data-theme-unarchive')));
    return;
  }
  const delBtn = e.target.closest('[data-theme-delete]');
  if (delBtn) {
    const tid = Number(delBtn.getAttribute('data-theme-delete'));
    const t = themesList.find(item => item.id === tid);
    if (!t) return;
    if (!window.confirm(`Permanently delete theme "${t.name}"?`)) return;
    const res = await apiFetch(`/api/themes/${tid}`, { method: 'DELETE' });
    if (res.status === 401) { handleAuthExpired(); return; }
    if (!res.ok) { showAdminToast('Could not delete theme.', { isError: true }); return; }
    lastStateEtag = null;
    await fetchServerState(true);
    await fetchThemesDetailed();
    showAdminToast(`Deleted theme "${t.name}".`);
  }
}

document.getElementById('adminActiveThemesBody').addEventListener('click', handleThemeTableClick);
document.getElementById('adminArchivedThemesBody').addEventListener('click', handleThemeTableClick);

function setupCollapsiblePanels() {
  const togglePanel = (bodyId) => {
    const body = document.getElementById(bodyId);
    if (!body) return;
    const willOpen = body.classList.contains('hidden');
    body.classList.toggle('hidden', !willOpen);
    document.querySelectorAll(`[data-collapse-toggle="${bodyId}"]`).forEach(btn => {
      btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
      const lbl = btn.querySelector('[data-collapse-label]');
      if (lbl) lbl.textContent = willOpen ? 'Collapse' : 'Expand';
      const chev = btn.querySelector('[data-collapse-chevron]');
      if (chev) chev.classList.toggle('rotate-180', willOpen);
    });
  };

  document.querySelectorAll('[data-collapse-header]').forEach(hdr => {
    hdr.addEventListener('click', (e) => {
      // Let interactive controls inside the header (like Refresh) work without toggling unless it's the toggle button itself
      const clickedToggle = e.target.closest('[data-collapse-toggle]');
      if (!clickedToggle && e.target.closest('button, a, input, select, label')) return;
      togglePanel(hdr.getAttribute('data-collapse-header'));
    });
  });
}

document.getElementById('closeArchiveThemeModalBtn').addEventListener('click', () => document.getElementById('archiveThemeModal').classList.add('hidden'));
document.getElementById('cancelArchiveThemeModalBtn').addEventListener('click', () => document.getElementById('archiveThemeModal').classList.add('hidden'));
document.getElementById('archiveThemeForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!activeArchiveThemeId) return;
  const errEl = document.getElementById('archiveThemeError');
  errEl.classList.add('hidden');
  const prevTheme = themesList.find(t => t.id === activeArchiveThemeId);
  const endDateVal = document.getElementById('archiveThemeEndDateInput').value || getChurchTodayStr();
  const res = await apiFetch(`/api/themes/${activeArchiveThemeId}/archive`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ endDate: endDateVal })
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    errEl.textContent = data.error || 'Could not archive theme.';
    errEl.classList.remove('hidden');
    return;
  }
  const archivedId = activeArchiveThemeId;
  document.getElementById('archiveThemeModal').classList.add('hidden');
  activeArchiveThemeId = null;
  lastStateEtag = null;
  await fetchServerState(true);
  await fetchThemesDetailed();
  showAdminToast(`Archived theme "${data.theme.name}" (ended ${data.theme.endDate}).`, {
    onUndo: prevTheme ? async () => {
      const undoRes = await apiFetch(`/api/themes/${archivedId}/unarchive`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ startDate: prevTheme.startDate, endDate: prevTheme.endDate })
      });
      if (undoRes.ok) {
        lastStateEtag = null;
        await fetchServerState(true);
        await fetchThemesDetailed();
      }
    } : null
  });
});

document.getElementById('closeUnarchiveThemeModalBtn').addEventListener('click', () => document.getElementById('unarchiveThemeModal').classList.add('hidden'));
document.getElementById('cancelUnarchiveThemeModalBtn').addEventListener('click', () => document.getElementById('unarchiveThemeModal').classList.add('hidden'));
document.getElementById('unarchiveThemeForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!activeUnarchiveThemeId) return;
  const errEl = document.getElementById('unarchiveThemeError');
  errEl.classList.add('hidden');
  const startDate = document.getElementById('unarchiveThemeStartInput').value;
  const endDate = document.getElementById('unarchiveThemeEndInput').value;
  const res = await apiFetch(`/api/themes/${activeUnarchiveThemeId}/unarchive`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ startDate, endDate })
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    errEl.textContent = data.error || 'Could not restore theme.';
    errEl.classList.remove('hidden');
    return;
  }
  document.getElementById('unarchiveThemeModal').classList.add('hidden');
  activeUnarchiveThemeId = null;
  lastStateEtag = null;
  await fetchServerState(true);
  await fetchThemesDetailed();
  showAdminToast(`Restored theme "${data.theme.name}" (${startDate} – ${endDate}).`);
});

function syncExceptionFormDefaults() {
  const dateEl = document.getElementById('exceptionDate');
  if (dateEl && !dateEl.value) dateEl.value = getChurchTodayStr();
  updateExceptionFormVisibility();
  updateNoticeFormVisibility();
}

function updateExceptionFormVisibility() {
  const scope = document.getElementById('exceptionScope');
  const room = document.getElementById('exceptionRoom');
  const kind = document.getElementById('exceptionKind');
  const slotsWrap = document.getElementById('exceptionSlotsWrap');
  if (!scope || !kind) return;
  if (scope.value === 'org') {
    kind.value = 'closed';
    kind.disabled = true;
    if (room) room.disabled = true;
  } else {
    kind.disabled = false;
    if (room) room.disabled = false;
  }
  const showSlots = scope.value === 'room' && kind.value === 'override';
  if (slotsWrap) slotsWrap.classList.toggle('hidden', !showSlots);
  if (showSlots && document.getElementById('exceptionSlotsList') && !document.getElementById('exceptionSlotsList').children.length) {
    addExceptionSlotRow();
  }
}

function updateNoticeFormVisibility() {
  const scope = document.getElementById('noticeScope');
  const room = document.getElementById('noticeRoom');
  const preset = document.getElementById('noticeExpiryPreset');
  const custom = document.getElementById('noticeExpiresLocal');
  if (room && scope) room.disabled = scope.value !== 'room';
  if (custom && preset) custom.disabled = preset.value !== 'custom';
}

function addExceptionSlotRow(slot = {}) {
  const list = document.getElementById('exceptionSlotsList');
  if (!list) return;
  const ageSelect = el('select', {
    className: 'w-full bg-slate-900 text-slate-100 text-sm rounded-lg px-2.5 py-1.5 border border-slate-700',
    'data-slot-age': '1'
  });
  const selectedRoomId = (document.getElementById('exceptionRoom') || {}).value;
  const selectedRoom = selectedRoomId ? roomsMap[selectedRoomId] : null;
  const fallbackAgeId = slot.ageGroupId
    || (selectedRoom && (selectedRoom.overrideAgeGroupId || selectedRoom.defaultAgeGroupId))
    || ((ageGroups.find(ag => ag.isDefault) || ageGroups[0] || {}).id)
    || '';
  ageGroups.forEach(ag => ageSelect.appendChild(el('option', {
    value: ag.id,
    text: ag.label,
    selected: fallbackAgeId === ag.id
  })));
  const row = el('div', { className: 'grid grid-cols-1 sm:grid-cols-6 gap-2 items-end rounded-xl bg-slate-900/70 border border-slate-700 p-3' }, [
    el('label', { className: 'block text-xs text-slate-400 sm:col-span-2' }, [
      el('span', { className: 'block mb-1 text-slate-300', text: 'Title' }),
      el('input', { type: 'text', value: slot.title || '', 'data-slot-title': '1', className: 'w-full bg-slate-900 text-slate-100 text-sm rounded-lg px-2.5 py-1.5 border border-slate-700' })
    ]),
    el('label', { className: 'block text-xs text-slate-400' }, [
      el('span', { className: 'block mb-1 text-slate-300', text: 'Start' }),
      el('input', { type: 'time', value: slot.start || '09:30', 'data-slot-start': '1', className: 'w-full bg-slate-900 text-slate-100 text-sm rounded-lg px-2.5 py-1.5 border border-slate-700' })
    ]),
    el('label', { className: 'block text-xs text-slate-400' }, [
      el('span', { className: 'block mb-1 text-slate-300', text: 'End' }),
      el('input', { type: 'time', value: slot.end || '10:45', 'data-slot-end': '1', className: 'w-full bg-slate-900 text-slate-100 text-sm rounded-lg px-2.5 py-1.5 border border-slate-700' })
    ]),
    el('label', { className: 'block text-xs text-slate-400' }, [
      el('span', { className: 'block mb-1 text-slate-300', text: 'Age Group' }),
      ageSelect
    ]),
    el('button', { type: 'button', className: 'px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-rose-600/30 text-slate-300 border border-slate-700', text: 'Remove' })
  ]);
  row.querySelector('button').addEventListener('click', () => row.remove());
  list.appendChild(row);
}

function collectExceptionSlots() {
  const rows = [...document.querySelectorAll('#exceptionSlotsList > div')];
  return rows.map(row => ({
    title: (row.querySelector('[data-slot-title]') || {}).value || '',
    start: (row.querySelector('[data-slot-start]') || {}).value || '',
    end: (row.querySelector('[data-slot-end]') || {}).value || '',
    ageGroupId: (row.querySelector('[data-slot-age]') || {}).value || ''
  }));
}

function resetExceptionForm() {
  document.getElementById('editExceptionId').value = '';
  document.getElementById('exceptionDate').value = getChurchTodayStr();
  document.getElementById('exceptionScope').value = 'org';
  document.getElementById('exceptionKind').value = 'closed';
  document.getElementById('exceptionLabel').value = '';
  document.getElementById('exceptionSlotsList').replaceChildren();
  document.getElementById('saveExceptionBtn').textContent = '+ Add Exception';
  document.getElementById('cancelExceptionEditBtn').classList.add('hidden');
  updateExceptionFormVisibility();
}

function resetNoticeForm() {
  document.getElementById('editNoticeId').value = '';
  document.getElementById('noticeMessage').value = '';
  document.getElementById('noticeScope').value = 'org';
  document.getElementById('noticeExpiryPreset').value = 'end_of_today';
  document.getElementById('noticeExpiresLocal').value = '';
  document.getElementById('saveNoticeBtn').textContent = '+ Post Notice';
  document.getElementById('cancelNoticeEditBtn').classList.add('hidden');
  updateNoticeFormVisibility();
}

function renderDatesAndNoticesPanel() {
  const today = getChurchTodayStr();
  const exceptionsWrap = document.getElementById('adminExceptionsList');
  const activeWrap = document.getElementById('adminActiveNoticesList');
  const expiredWrap = document.getElementById('adminExpiredNoticesList');
  if (!exceptionsWrap || !activeWrap || !expiredWrap) return;

  const exceptions = [...(scheduleExceptions || [])].sort((a, b) => String(a.date).localeCompare(String(b.date)) || (a.id - b.id));
  document.getElementById('exceptionsCountBadge').textContent = String(exceptions.length);
  exceptionsWrap.replaceChildren();
  if (!exceptions.length) {
    exceptionsWrap.appendChild(el('p', { className: 'px-6 py-4 text-sm text-slate-400', text: 'No date-specific exceptions yet.' }));
  }
  exceptions.forEach(item => {
    const past = item.date < today;
    const scopeLabel = item.scope === 'org' ? 'All rooms' : ((roomsMap[item.roomId] && roomsMap[item.roomId].name) || item.roomId);
    const kindLabel = item.kind === 'override' ? 'Special schedule' : 'Closed / Cancelled';
    const slotText = item.kind === 'override'
      ? (item.slots || []).map(s => `${s.title} ${formatTime12h(s.start)}–${formatTime12h(s.end)}`).join(' · ')
      : '';
    const row = el('div', { className: `px-6 py-4 flex flex-wrap items-start justify-between gap-3 ${past ? 'opacity-60' : ''}` }, [
      el('div', { className: 'space-y-1 min-w-0' }, [
        el('div', { className: 'flex flex-wrap items-center gap-2' }, [
          el('span', { className: 'text-sm font-semibold text-white', text: formatDateShort(item.date) }),
          el('span', { className: 'px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-slate-800 text-slate-300 border border-slate-700', text: past ? 'Past' : (item.date === today ? 'Today' : 'Upcoming') }),
          el('span', { className: 'px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-indigo-500/15 text-indigo-300 border border-indigo-500/30', text: kindLabel })
        ]),
        el('p', { className: 'text-sm text-slate-300', text: `${scopeLabel}${item.label ? ` — ${item.label}` : ''}` }),
        slotText ? el('p', { className: 'text-xs text-slate-400', text: slotText }) : null
      ]),
      el('div', { className: 'flex items-center gap-2' }, [
        el('button', { type: 'button', className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700', text: 'Edit' }),
        el('button', { type: 'button', className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-rose-600/30 text-slate-300 border border-slate-700', text: 'Delete' })
      ])
    ]);
    const [editBtn, deleteBtn] = row.querySelectorAll('button');
    editBtn.addEventListener('click', () => beginEditException(item));
    deleteBtn.addEventListener('click', () => deleteException(item.id));
    exceptionsWrap.appendChild(row);
  });

  const notices = [...(roomNotices || [])];
  const active = notices.filter(n => isNoticeCurrentlyActive(n));
  const expired = notices.filter(n => !isNoticeCurrentlyActive(n));
  document.getElementById('activeNoticesCountBadge').textContent = String(active.length);
  renderNoticeRows(activeWrap, active, 'No active notices.');
  renderNoticeRows(expiredWrap, expired, 'No expired notices.');
}

function renderNoticeRows(wrap, notices, emptyText) {
  wrap.replaceChildren();
  if (!notices.length) {
    wrap.appendChild(el('p', { className: 'px-6 py-4 text-sm text-slate-400', text: emptyText }));
    return;
  }
  notices.forEach(item => {
    const scopeLabel = item.scope === 'org' ? 'All rooms' : ((roomsMap[item.roomId] && roomsMap[item.roomId].name) || item.roomId);
    const row = el('div', { className: 'px-6 py-4 flex flex-wrap items-start justify-between gap-3' }, [
      el('div', { className: 'space-y-1 min-w-0' }, [
        el('p', { className: 'text-sm font-semibold text-white', text: item.message }),
        el('p', { className: 'text-xs text-slate-400', text: `${scopeLabel} · expires ${formatNoticeExpiry(item.expiresAt)}` })
      ]),
      el('div', { className: 'flex items-center gap-2' }, [
        el('button', { type: 'button', className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700', text: 'Edit' }),
        el('button', { type: 'button', className: 'px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-rose-600/30 text-slate-300 border border-slate-700', text: 'Delete' })
      ])
    ]);
    const [editBtn, deleteBtn] = row.querySelectorAll('button');
    editBtn.addEventListener('click', () => beginEditNotice(item));
    deleteBtn.addEventListener('click', () => deleteNotice(item.id));
    wrap.appendChild(row);
  });
}

function beginEditException(item) {
  document.getElementById('editExceptionId').value = String(item.id);
  document.getElementById('exceptionDate').value = item.date;
  document.getElementById('exceptionScope').value = item.scope;
  document.getElementById('exceptionKind').value = item.kind;
  document.getElementById('exceptionLabel').value = item.label || '';
  if (item.roomId && document.getElementById('exceptionRoom')) document.getElementById('exceptionRoom').value = item.roomId;
  document.getElementById('exceptionSlotsList').replaceChildren();
  (item.slots || []).forEach(slot => addExceptionSlotRow(slot));
  document.getElementById('saveExceptionBtn').textContent = 'Save Exception';
  document.getElementById('cancelExceptionEditBtn').classList.remove('hidden');
  updateExceptionFormVisibility();
}

function beginEditNotice(item) {
  document.getElementById('editNoticeId').value = String(item.id);
  document.getElementById('noticeMessage').value = item.message || '';
  document.getElementById('noticeScope').value = item.scope;
  if (item.roomId && document.getElementById('noticeRoom')) document.getElementById('noticeRoom').value = item.roomId;
  document.getElementById('noticeExpiryPreset').value = 'custom';
  const local = expiresAtToLocalInput(item.expiresAt);
  document.getElementById('noticeExpiresLocal').value = local;
  document.getElementById('saveNoticeBtn').textContent = 'Save Notice';
  document.getElementById('cancelNoticeEditBtn').classList.remove('hidden');
  updateNoticeFormVisibility();
}

function expiresAtToLocalInput(expiresAt) {
  const ms = Date.parse(expiresAt);
  if (Number.isNaN(ms)) return '';
  const tz = (appSettings && appSettings.timezone) || 'America/Chicago';
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: tz,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23'
    }).formatToParts(new Date(ms));
    const get = type => (parts.find(p => p.type === type) || {}).value || '';
    return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}`;
  } catch (err) {
    return '';
  }
}

async function deleteException(exceptionId) {
  if (!window.confirm('Delete this date-specific exception? Weekly classes will show again on that date.')) return;
  const res = await apiFetch(`/api/schedule-exceptions/${exceptionId}`, { method: 'DELETE' });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { showAdminToast(data.error || 'Could not delete exception.', { isError: true }); return; }
  lastStateEtag = null;
  await fetchServerState(true);
  showAdminToast('Deleted schedule exception.');
}

async function deleteNotice(noticeId) {
  if (!window.confirm('Delete this door notice?')) return;
  const res = await apiFetch(`/api/room-notices/${noticeId}`, { method: 'DELETE' });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { showAdminToast(data.error || 'Could not delete notice.', { isError: true }); return; }
  lastStateEtag = null;
  await fetchServerState(true);
  showAdminToast('Deleted door notice.');
}

document.getElementById('exceptionScope').addEventListener('change', updateExceptionFormVisibility);
document.getElementById('exceptionKind').addEventListener('change', updateExceptionFormVisibility);
document.getElementById('noticeScope').addEventListener('change', updateNoticeFormVisibility);
document.getElementById('noticeExpiryPreset').addEventListener('change', updateNoticeFormVisibility);
document.getElementById('addExceptionSlotBtn').addEventListener('click', () => addExceptionSlotRow());
document.getElementById('cancelExceptionEditBtn').addEventListener('click', resetExceptionForm);
document.getElementById('cancelNoticeEditBtn').addEventListener('click', resetNoticeForm);

document.getElementById('createExceptionForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const editId = document.getElementById('editExceptionId').value;
  const scope = document.getElementById('exceptionScope').value;
  const kind = scope === 'org' ? 'closed' : document.getElementById('exceptionKind').value;
  const payload = {
    date: document.getElementById('exceptionDate').value,
    scope,
    kind,
    label: document.getElementById('exceptionLabel').value.trim()
  };
  if (scope === 'room') payload.roomId = document.getElementById('exceptionRoom').value;
  if (kind === 'override') payload.slots = collectExceptionSlots();
  const res = await apiFetch(editId ? `/api/schedule-exceptions/${editId}` : '/api/schedule-exceptions', {
    method: editId ? 'PATCH' : 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { showAdminToast(data.error || 'Could not save exception.', { isError: true }); return; }
  resetExceptionForm();
  lastStateEtag = null;
  await fetchServerState(true);
  showAdminToast(editId ? 'Updated schedule exception.' : 'Saved schedule exception.');
});

document.getElementById('createNoticeForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const editId = document.getElementById('editNoticeId').value;
  const scope = document.getElementById('noticeScope').value;
  const preset = document.getElementById('noticeExpiryPreset').value;
  const payload = {
    scope,
    message: document.getElementById('noticeMessage').value.trim()
  };
  if (scope === 'room') payload.roomId = document.getElementById('noticeRoom').value;
  if (preset === 'custom') payload.expiresLocal = document.getElementById('noticeExpiresLocal').value;
  else payload.expiresPreset = preset;
  const res = await apiFetch(editId ? `/api/room-notices/${editId}` : '/api/room-notices', {
    method: editId ? 'PATCH' : 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (res.status === 401) { handleAuthExpired(); return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { showAdminToast(data.error || 'Could not save notice.', { isError: true }); return; }
  resetNoticeForm();
  lastStateEtag = null;
  await fetchServerState(true);
  showAdminToast(editId ? 'Updated door notice.' : 'Posted door notice.');
});

(async function init() {
  applyNeutralBranding();
  setupNoAutofillGuards();
  setupCollapsiblePanels();
  const params = new URLSearchParams(window.location.search);
  const resetToken = params.get('reset');
  if (params.get('kiosk') === '1') {
    setLiveClock(true);
    setKioskMode(true, { hideExit: true });
  }
  await Promise.all([checkAuthStatus(), fetchServerState(true), loadTenantBrand()]);
  if (resetToken && params.get('kiosk') !== '1') {
    await startPasswordRecoveryFlow(resetToken);
  }
  // Tick live clock, countdowns & overnight blackout check every 5 seconds without hitting the network
  setInterval(() => {
    if (currentTab === 'display') renderDisplay();
    if (currentTab === 'admin' && activeAdminSubTab === 'settings') updateOvernightLiveStatusUI();
    if (currentTab === 'admin' && activeAdminSubTab === 'dates') renderDatesAndNoticesPanel();
  }, 5000);
  // Poll server every 15 seconds using ETag (304 Not Modified when unchanged)
  setInterval(() => {
    if (currentTab === 'display') fetchServerState(false);
  }, 15000);
})();
  