// Les quatre onglets. Les séances arrivent à l'étape 2 de la V1 : pour l'instant, la structure.

import { navigate, state } from '../app.js';
import { t } from '../i18n.js';
import { h, icon } from '../ui.js';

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
  return h('div', { class: 'card' },
    h('div', { class: 'session-type' },
      h('div', { class: 'ico' }, icon(SESSION_ICONS[key])),
      h('div', {},
        h('h3', {}, title),
        h('p', { class: 'muted small' }, help),
        h('p', { class: 'small muted' }, h('span', { class: 'pill' }, t('comingSoon'))),
      ),
    ),
    primary ? h('button', { class: 'btn primary block', type: 'button', disabled: true, style: 'margin-top:8px' }, icon('play'), t('todayTitle')) : null,
  );
}

export function renderToday(root) {
  const name = state.user?.first_name;
  root.append(
    header(name ? `${t('hello')} ${name}` : t('tabToday')),
    sessionCard('daily', true),
    h('div', { class: 'card row', style: 'justify-content:space-between' }, h('span', {}, t('dueCards')), h('strong', {}, '0')),
  );
}

export function renderSessions(root) {
  root.append(
    header(t('sessionsTitle')),
    ...['tell', 'fluency', 'roleplay', 'listen', 'pronunciation', 'vocabulary', 'grammar'].map(k => sessionCard(k)),
  );
}

export function renderReview(root) {
  root.append(header(t('reviewTitle')), h('div', { class: 'card' }, h('p', { class: 'muted' }, t('reviewEmpty'))));
}

export function renderProgress(root) {
  root.append(header(t('progressTitle')), h('div', { class: 'card' }, h('p', { class: 'muted' }, t('progressEmpty'))));
}
