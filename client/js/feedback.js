// Affichage d'une analyse détaillée (Raconter, Écouter et reformuler, Conversation) :
// corrections prioritaires, version plus naturelle, prononciation, points forts, détails.

import { api } from './api.js';
import { state } from './app.js';
import { t } from './i18n.js';
import { h } from './ui.js';
import { speak, speakButtons, stopSpeaking } from './voice.js';

export function fill(text, values) {
  return text.replace(/\{(\w+)\}/g, (_, k) => values[k] ?? '');
}

export function correctionCard(c) {
  const contest = h('button', {
    class: 'linkish small', type: 'button',
    onclick: async e => {
      const b = e.currentTarget;
      try { await api('POST', `/observations/${c.id}/contest`); b.replaceWith(h('span', { class: 'small muted' }, t('contested'))); } catch { /* sans gravité */ }
    },
  }, t('contest'));
  return h('div', { class: 'card correction' },
    h('div', { class: 'row', style: 'justify-content:space-between' }, h('span', { class: 'pill' }, c.skill), contest),
    h('p', { class: 'wrong' }, c.original),
    h('p', { class: 'right' }, c.corrected, speakButtons(c.corrected)),
    h('p', { class: 'small' }, c.explanation),
  );
}

// Renvoie la liste des blocs à afficher ; lit la version naturelle si « lecture auto » est activée.
export function analysisParts(a) {
  stopSpeaking();
  const parts = [h('h2', {}, t('corrections'))];
  if (a.economy) parts.push(h('p', { class: 'notice warn small' }, t('economyNotice')));
  else if (a.budget_warning) parts.push(h('p', { class: 'notice warn small' }, t('budgetWarning')));
  if (a.corrections.length) parts.push(...a.corrections.map(correctionCard));
  else parts.push(h('div', { class: 'card' }, h('p', {}, t('noCorrections'))));

  parts.push(
    h('h2', {}, t('naturalVersion')),
    h('div', { class: 'card' }, h('p', { class: 'transcript', style: 'white-space:pre-line' }, a.natural_version), speakButtons(a.natural_version)),
  );
  if (a.pronunciation.length) {
    const tip = h('p', { class: 'small', hidden: true });
    parts.push(
      h('h2', {}, t('pronunciation')),
      h('div', { class: 'card' },
        h('p', { class: 'small muted', style: 'margin-top:0' }, t('pronunciationHelp')),
        h('div', { class: 'chips' }, a.pronunciation.map(p => h('button', {
          class: 'chip', type: 'button',
          onclick: () => {
            speak(p.word, { rate: state.settings?.pronunciation_rate });
            tip.hidden = false;
            tip.textContent = `${p.word} · ${p.skill} : ${p.tip}`;
          },
        }, p.word))),
        tip,
      ),
    );
  }
  if (a.positives.length) {
    parts.push(h('h2', {}, t('positives')), h('div', { class: 'card' }, h('ul', {}, a.positives.map(x => h('li', {}, x)))));
  }
  if (a.details.length) {
    parts.push(h('details', { class: 'card' }, h('summary', {}, `${t('details')} (${a.details.length})`), ...a.details.map(correctionCard)));
  }
  if (a.cards_created) parts.push(h('p', { class: 'notice ok small' }, fill(t('cardsAdded'), { n: a.cards_created })));
  if (state.settings?.auto_read) speak(a.natural_version);
  else if (a.corrections[0] && state.settings?.read_explanations) speak(a.corrections[0].explanation, { lang: state.settings?.explanation_lang || 'en' });
  return parts;
}
