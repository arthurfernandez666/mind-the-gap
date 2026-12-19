// Petits outils d'interface : création d'éléments, icônes, messages, boutons occupés.

import { t } from './i18n.js';

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v === null || v === undefined) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'html') el.innerHTML = v; // réservé aux icônes internes, jamais à du contenu reçu
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

const PATHS = {
  home: '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
  cards: '<rect x="3" y="6" width="14" height="14" rx="2"/><path d="M7 2h12a2 2 0 0 1 2 2v12"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  back: '<path d="M15 18l-6-6 6-6"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  ear: '<path d="M6 9a6 6 0 1 1 12 0c0 4-4 5-4 9a3 3 0 0 1-6 0"/><path d="M10 9a2 2 0 1 1 4 0"/>',
  chat: '<path d="M4 5h16v11H9l-5 4z"/>',
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  book: '<path d="M4 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H4zM20 4h-3a3 3 0 0 0-3 3"/>',
  spell: '<path d="M4 18 8 6l4 12M5.5 14h5M14 18h6M15 12h4"/>',
  play: '<path d="M7 4v16l13-8z"/>',
  shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  slow: '<path d="M3 16a8 7 0 0 1 16 0z"/><path d="M7 11.5 11 16M15 11.5 11 16"/><path d="M19 15h1.5a1.5 1.5 0 0 0 0-3H18"/><path d="M6 16v2.5M16 16v2.5"/>',
  redo: '<path d="M4 4v6h6"/><path d="M5 15a8 8 0 1 0 2-8.5L4 10"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  school: '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11v5c3 2 9 2 12 0v-5M22 9v5"/>',
  talk: '<path d="M3 4h12v8H7l-4 3z"/><path d="M9 15h8l4 3V8h-3"/>',
  edit: '<path d="M4 20h4L20 8l-4-4L4 16z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
};

export function icon(name) {
  const span = document.createElement('span');
  span.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PATHS[name] || ''}</svg>`;
  return span.firstElementChild;
}

// Bouton qui affiche un état « occupé » pendant une action asynchrone
export async function busy(button, fn) {
  button.setAttribute('aria-busy', 'true');
  try {
    return await fn();
  } finally {
    button.removeAttribute('aria-busy');
  }
}

export function errorText(err) {
  if (err?.code === 'server_unreachable') return t('serverDown');
  const known = t(`err_${err?.code}`);
  if (known !== `err_${err?.code}`) return known;
  if (err?.message && err.status && err.status < 500 && err.code !== 'invalid_input') return err.message;
  return t('genericError');
}

export function showError(container, err) {
  container.replaceChildren(h('p', { class: 'notice bad', role: 'alert' }, errorText(err)));
}

export function toast(message) {
  const banner = document.getElementById('banner');
  banner.className = 'banner';
  banner.style.background = 'var(--ok-bg)';
  banner.style.color = 'var(--ok)';
  banner.textContent = message;
  banner.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { banner.hidden = true; banner.removeAttribute('style'); }, 1800);
}

export async function copyText(text, button) {
  try {
    await navigator.clipboard.writeText(text);
    const label = button.textContent;
    button.textContent = t('copied');
    setTimeout(() => { button.textContent = label; }, 1500);
  } catch {
    /* presse-papiers indisponible : le texte reste sélectionnable */
  }
}

// Progression façon ligne de métro : stations franchies, station actuelle, stations à venir.
export function stations(current, total, label = '') {
  const el = h('div', { class: 'stations', role: 'progressbar', 'aria-valuemin': 1, 'aria-valuemax': total, 'aria-valuenow': current, 'aria-label': label || `${current}/${total}` });
  for (let i = 1; i <= total; i++) {
    if (i > 1) el.append(h('span', { class: i <= current ? 'done' : '' }));
    el.append(h('i', { class: i < current ? 'done' : i === current ? 'now' : '' }));
  }
  return el;
}
