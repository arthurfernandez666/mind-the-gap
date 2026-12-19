// Onglet « Réviser » : fiches dues, planifiées par FSRS. Je me rappelle la réponse, puis je me note.

import { api } from '../api.js';
import { navigate } from '../app.js';
import { t } from '../i18n.js';
import { h, showError } from '../ui.js';
import { speak, speakButtons } from '../voice.js';

const RATINGS = [[1, 'again', 'bad'], [2, 'hard', 'warn'], [3, 'good', 'ok'], [4, 'easy', 'ok']];

export function renderReviewSession(root, header) {
  const body = h('div');
  root.append(header, body);
  let queue = [];
  let total = 0;
  let done = 0;

  async function load() {
    body.replaceChildren(h('div', { class: 'card center' }, h('div', { class: 'spinner' })));
    try {
      const res = await api('GET', '/reviews/due');
      queue = res.cards;
      total = res.total;
      next();
    } catch (err) {
      showError(body, err);
    }
  }

  function next() {
    const card = queue.shift();
    if (!card) {
      body.replaceChildren(h('div', { class: 'card center' },
        h('p', {}, done ? t('reviewDone') : t('reviewEmpty')),
        h('button', { class: 'btn primary', type: 'button', onclick: () => navigate('sessions') }, t('sessionTypes').tell[0]),
      ));
      return;
    }
    const shownAt = Date.now();
    const answer = h('div', { class: 'answer', hidden: true },
      h('p', { class: 'right big' }, card.back, speakButtons(card.back)),
      card.note ? h('p', { class: 'small muted' }, card.note) : null,
    );
    const rate = h('div', { class: 'ratings', hidden: true },
      RATINGS.map(([value, key, tone]) => h('button', {
        class: `btn ${tone}`, type: 'button',
        onclick: async e => {
          e.currentTarget.disabled = true;
          try {
            await api('POST', `/reviews/${card.id}`, { rating: value, duration_ms: Date.now() - shownAt });
            done += 1;
            if (value === 1) queue.push(card); // à revoir dans la même séance
            next();
          } catch (err) {
            showError(msg, err);
          }
        },
      }, t(key))),
    );
    const reveal = h('button', {
      class: 'btn primary block', type: 'button',
      onclick: () => {
        answer.hidden = false;
        rate.hidden = false;
        reveal.remove();
        speak(card.back);
      },
    }, t('showAnswer'));
    const msg = h('div');
    body.replaceChildren(
      h('p', { class: 'small muted' }, `${Math.min(done + 1, total)} / ${total}`),
      h('div', { class: 'card review-card' },
        h('span', { class: 'pill' }, t(`kind_${card.kind}`)),
        h('p', { class: 'big' }, card.front),
        answer,
      ),
      msg, reveal, rate,
      h('div', { class: 'row', style: 'justify-content:space-between;margin-top:16px' },
        h('button', { class: 'linkish small', type: 'button', onclick: () => navigate('today') }, t('later')),
        h('button', {
          class: 'linkish small', type: 'button',
          onclick: async () => {
            if (!confirm(t('deleteCardConfirm'))) return;
            try { await api('DELETE', `/cards/${card.id}`); total -= 1; next(); } catch (err) { showError(msg, err); }
          },
        }, t('deleteCard')),
      ),
    );
  }

  load();
}
