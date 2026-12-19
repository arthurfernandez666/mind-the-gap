// Les quatre onglets. Raconter, Vocabulaire, Grammaire, Prononciation et les révisions marchent ; les autres séances arrivent ensuite.

import { navigate, state } from '../app.js';
import { t } from '../i18n.js';
import { api } from '../api.js';
import { h, icon } from '../ui.js';
import { renderReviewSession } from './review.js';

const READY = new Set(['tell', 'vocabulary', 'grammar', 'pronunciation']);

const SESSION_ICONS = {
  daily: 'sun', tell: 'mic', fluency: 'bolt', roleplay: 'chat',
  listen: 'ear', pronunciation: 'spell', vocabulary: 'book', grammar: 'list',
};

function header(title) {
  return h('div', { class: 'header' },
    h('h1', {}, title),
    h('div', { class: 'row' },
      state.user?.role === 'admin'
        ? h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('admin'), title: t('admin'), onclick: () => navigate('admin') }, icon('shield'))
        : null,
      h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('settings'), title: t('settings'), onclick: () => navigate('settings') }, icon('settings')),
    ),
  );
}

function sessionCard(key, primary = false) {
  const [title, help] = t('sessionTypes')[key];
  const ready = READY.has(key);
  const card = h(ready ? 'button' : 'div', { class: `card ${ready ? 'tappable' : ''}`, type: ready ? 'button' : null, onclick: ready ? () => navigate(key) : null },
    h('div', { class: 'session-type' },
      h('div', { class: 'ico' }, icon(SESSION_ICONS[key])),
      h('div', {},
        h('h3', {}, title),
        h('p', { class: 'muted small' }, help),
        ready ? null : h('p', { class: 'small muted' }, h('span', { class: 'pill' }, t('comingSoon'))),
      ),
    ),
    primary ? h('button', { class: 'btn primary block', type: 'button', disabled: true, style: 'margin-top:8px' }, icon('play'), t('todayTitle')) : null,
  );
  return card;
}

export function renderToday(root) {
  const name = state.user?.first_name;
  const due = h('strong', {}, '…');
  root.append(
    header(name ? `${t('hello')} ${name}` : t('tabToday')),
    h('button', { class: 'card tappable row', type: 'button', style: 'justify-content:space-between', onclick: () => navigate('review') },
      h('span', {}, t('dueCards')), due),
    sessionCard('tell'),
    sessionCard('daily', true),
  );
  api('GET', '/today').then(r => { due.textContent = String(r.cards_due); }).catch(() => { due.textContent = '–'; });
}

export function renderSessions(root) {
  root.append(
    header(t('sessionsTitle')),
    ...['tell', 'fluency', 'roleplay', 'listen', 'pronunciation', 'vocabulary', 'grammar'].map(k => sessionCard(k)),
  );
}

export function renderReview(root) {
  renderReviewSession(root, header(t('reviewTitle')));
}

export function renderProgress(root) {
  root.append(header(t('progressTitle')), h('div', { class: 'card' }, h('p', { class: 'muted' }, t('progressEmpty'))));
}
