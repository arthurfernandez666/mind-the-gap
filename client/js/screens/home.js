// Les quatre onglets. Toutes les séances marchent sauf la Séance du jour (étape 5).

import { navigate, state } from '../app.js';
import { t } from '../i18n.js';
import { api } from '../api.js';
import { h, icon } from '../ui.js';
import { renderReviewSession } from './review.js';

const READY = new Set(['chat', 'tell', 'fluency', 'roleplay', 'listen', 'pronunciation', 'vocabulary', 'grammar']);

const SESSION_ICONS = {
  daily: 'sun', chat: 'talk', tell: 'mic', fluency: 'bolt', roleplay: 'chat',
  listen: 'ear', pronunciation: 'spell', vocabulary: 'book', grammar: 'list',
};

function header(title, brand = false) {
  return h('div', {},
    h('div', { class: 'header' },
      h('div', {},
        brand ? h('div', { class: 'brand', 'aria-hidden': 'true' }, 'Mind', h('span', { class: 'gapbar' }), 'the gap') : null,
        h('h1', {}, title),
      ),
      h('div', { class: 'row' },
        state.user?.role === 'admin'
          ? h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('admin'), title: t('admin'), onclick: () => navigate('admin') }, icon('shield'))
          : null,
        h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('settings'), title: t('settings'), onclick: () => navigate('settings') }, icon('settings')),
      ),
    ),
    h('div', { class: 'edge', 'aria-hidden': 'true' }),
  );
}

function sessionCard(key, primary = false) {
  const [title, help] = t('sessionTypes')[key];
  const ready = READY.has(key);
  return h(ready ? 'button' : 'div', {
    class: `card line-card ${ready ? 'tappable' : 'soon'} ${primary ? 'hero' : ''}`,
    'data-line': key, type: ready ? 'button' : null, onclick: ready ? () => navigate(key) : null,
  },
    h('div', { class: 'session-type' },
      h('div', { class: 'ico' }, icon(SESSION_ICONS[key])),
      h('div', {},
        h('h3', {}, title),
        h('p', { class: 'muted small' }, help),
        ready ? null : h('p', { class: 'small', style: 'margin-top:6px' }, h('span', { class: 'pill' }, t('comingSoon'))),
      ),
    ),
  );
}

export function renderToday(root) {
  const name = state.user?.first_name;
  const due = h('strong', {}, '…');
  root.append(
    header(name ? `${t('hello')} ${name}` : t('tabToday'), true),
    h('button', { class: 'board', type: 'button', onclick: () => navigate('review') },
      h('span', { class: 'blink', 'aria-hidden': 'true' }), h('span', {}, t('dueCards')), h('span', { class: 'dots', 'aria-hidden': 'true' }), due),
    sessionCard('daily', true),
    h('p', { class: 'label' }, t('quickStart')),
    sessionCard('chat'),
    sessionCard('tell'),
  );
  api('GET', '/today').then(r => { due.textContent = String(r.cards_due); }).catch(() => { due.textContent = '–'; });
}

export function renderSessions(root) {
  root.append(
    header(t('sessionsTitle')),
    h('p', { class: 'label' }, t('linesSpeak')),
    ...['chat', 'tell', 'fluency', 'roleplay'].map(k => sessionCard(k)),
    h('p', { class: 'label' }, t('linesListen')),
    sessionCard('listen'),
    h('p', { class: 'label' }, t('linesBuild')),
    ...['pronunciation', 'vocabulary', 'grammar'].map(k => sessionCard(k)),
  );
}

export function renderReview(root) {
  renderReviewSession(root, header(t('reviewTitle')));
}

export function renderProgress(root) {
  root.append(header(t('progressTitle')), h('div', { class: 'card' }, h('p', { class: 'muted' }, t('progressEmpty'))));
}
