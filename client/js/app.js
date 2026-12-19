// Point d'entrée : état de l'appli, navigation par l'adresse (#...) et barre d'onglets.

import { api, ApiError, hasSession, setServerUrl } from './api.js';
import { setLang, t } from './i18n.js';
import { h, icon } from './ui.js';
import { renderLogin } from './screens/login.js';
import { renderCredentials } from './screens/credentials.js';
import { renderWelcome } from './screens/welcome.js';
import { renderToday, renderSessions, renderReview, renderProgress } from './screens/home.js';
import { renderSettings } from './screens/settings.js';
import { renderAdmin } from './screens/admin.js';
import { renderTell } from './screens/tell.js';
import { renderExercise } from './screens/exercise.js';
import { renderFluency } from './screens/fluency.js';
import { renderListen } from './screens/listen.js';
import { renderRoleplay } from './screens/roleplay.js';
import { renderChat } from './screens/chat.js';
import { renderLesson, renderLessons } from './screens/lessons.js';

export const state = { user: null, settings: null, offline: false };

const main = document.getElementById('app');
const tabs = document.getElementById('tabs');
const banner = document.getElementById('banner');

const TABS = [
  ['today', 'home', 'tabToday'],
  ['sessions', 'list', 'tabSessions'],
  ['lessons', 'school', 'tabLessons'],
  ['review', 'cards', 'tabReview'],
  ['progress', 'chart', 'tabProgress'],
];

const SCREENS = {
  today: renderToday,
  sessions: renderSessions,
  review: renderReview,
  progress: renderProgress,
  settings: renderSettings,
  admin: renderAdmin,
  tell: renderTell,
  vocabulary: renderExercise('vocabulary'),
  grammar: renderExercise('grammar'),
  pronunciation: renderExercise('pronunciation'),
  fluency: renderFluency,
  listen: renderListen,
  roleplay: renderRoleplay,
  chat: renderChat,
  lessons: renderLessons,
  lesson: renderLesson,
};

export function navigate(route) {
  if (location.hash === `#/${route}`) render();
  else location.hash = `#/${route}`;
}

export function applySettings(settings) {
  state.settings = settings;
  if (settings?.explanation_lang) setLang(settings.explanation_lang);
}

export async function loadMe() {
  const me = await api('GET', '/me');
  state.user = me.user;
  applySettings(me.settings);
  state.offline = false;
  hideBanner();
  return me;
}

function showOfflineBanner() {
  banner.className = 'banner';
  banner.replaceChildren(
    t('serverDown'),
    h('button', { class: 'btn small', onclick: () => start() }, t('retry')),
  );
  banner.hidden = false;
}

function hideBanner() {
  banner.hidden = true;
}

function renderTabs(current) {
  tabs.replaceChildren(
    ...TABS.map(([route, ico, label]) =>
      h('a', { href: `#/${route}`, 'aria-current': current === route ? 'page' : false }, icon(ico), t(label)),
    ),
  );
  tabs.hidden = false;
  main.classList.remove('no-tabs');
}

function hideTabs() {
  tabs.hidden = true;
  main.classList.add('no-tabs');
}

const SESSION_ROUTES = new Set(['tell', 'fluency', 'roleplay', 'chat', 'listen', 'pronunciation', 'vocabulary', 'grammar']);

function screen(fn, withTabs, route) {
  if (withTabs) renderTabs(route); else hideTabs();
  main.replaceChildren();
  // Couleur de ligne de l'écran (styles.css : main[data-route])
  if (route) main.dataset.route = route; else delete main.dataset.route;
  if (SESSION_ROUTES.has(route)) main.dataset.session = ''; else delete main.dataset.session;
  fn(main, route);
  window.scrollTo(0, 0);
}

export function render() {
  const hash = location.hash || '';
  // Liens reçus par e-mail
  const link = hash.match(/^#(invite|reset)=([A-Za-z0-9_-]+)(?:&server=([^&]+))?$/);
  if (link) {
    // Le lien indique quel serveur joindre (adresse Tailscale du Mac)
    if (link[3]) {
      const server = decodeURIComponent(link[3]);
      if (/^https:\/\//.test(server) || /^http:\/\/localhost(:\d+)?$/.test(server)) setServerUrl(server);
    }
    // Le jeton disparaît tout de suite de l'adresse (et de l'historique)
    history.replaceState(null, '', location.pathname + location.search);
    screen(el => renderCredentials(el, link[1], link[2]), false);
    return;
  }
  if (!hasSession() || !state.user) {
    screen(renderLogin, false);
    return;
  }
  if (!state.settings?.onboarding_done) {
    screen(renderWelcome, false);
    return;
  }
  let route = hash.replace(/^#\/?/, '') || 'today';
  if (route.startsWith('lesson/')) route = 'lesson';  // #/lesson/<id> : l'écran lit l'identifiant
  if (!SCREENS[route] || (route === 'admin' && state.user.role !== 'admin')) route = 'today';
  const withTabs = TABS.some(([r]) => r === route);
  screen(SCREENS[route], withTabs, route);
}

export async function start() {
  if (/^#(invite|reset)=/.test(location.hash) || !hasSession()) {
    render();
    return;
  }
  try {
    await loadMe();
  } catch (err) {
    if (err instanceof ApiError && err.code === 'server_unreachable') {
      state.offline = true;
      showOfflineBanner();
    }
    // Session expirée ou serveur injoignable sans données en cache : écran de connexion
  }
  render();
}

window.addEventListener('hashchange', render);

if ('serviceWorker' in navigator && location.protocol === 'https:') {
  navigator.serviceWorker.register('service-worker.js').catch(() => {});
}

start();
