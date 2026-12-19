// Accueil du premier login : langue des explications, thèmes, accent, statistiques anonymes.

import { api } from '../api.js';
import { applySettings, render, state } from '../app.js';
import { setLang, t } from '../i18n.js';
import { busy, h, showError } from '../ui.js';

export const THEMES = ['daily', 'travel', 'work', 'business', 'finance', 'tech', 'abroad', 'exams'];

export function choice(title, help, pressed, onclick) {
  return h('button', { class: 'choice', type: 'button', 'aria-pressed': pressed ? 'true' : 'false', onclick },
    h('strong', {}, title), help ? h('span', {}, help) : null);
}

export function renderWelcome(root) {
  const answers = {
    explanation_lang: state.settings?.explanation_lang ?? null,
    themes: [...(state.settings?.themes ?? [])],
    accent: state.settings?.accent ?? null,
    stats_consent: null,
  };
  let step = 0;
  const steps = [stepLang, stepThemes, stepAccent, stepStats];

  function draw() {
    root.replaceChildren(
      h('p', { class: 'muted small' }, `${step + 1} / ${steps.length}`),
      ...steps[step](),
    );
  }

  function nextButton(validate, label = t('continue')) {
    const errors = h('div');
    const btn = h('button', {
      class: 'btn primary block',
      type: 'button',
      onclick: () => {
        const problem = validate();
        if (problem) {
          errors.replaceChildren(h('p', { class: 'field-error', role: 'alert' }, problem));
          return;
        }
        if (step < steps.length - 1) {
          step += 1;
          draw();
        } else {
          save(btn, errors);
        }
      },
    }, label);
    return [errors, h('div', { style: 'margin-top:20px' }, btn)];
  }

  function stepLang() {
    return [
      h('h1', {}, t('q1')),
      h('p', { class: 'muted' }, t('q1Help')),
      h('div', { class: 'choices' },
        choice(t('langEn'), t('langEnHelp'), answers.explanation_lang === 'en', () => { answers.explanation_lang = 'en'; setLang('en'); draw(); }),
        choice(t('langFr'), t('langFrHelp'), answers.explanation_lang === 'fr', () => { answers.explanation_lang = 'fr'; setLang('fr'); draw(); }),
      ),
      ...nextButton(() => (answers.explanation_lang ? null : t('pickOne'))),
    ];
  }

  function stepThemes() {
    const list = t('themesList');
    return [
      h('h1', {}, t('q2')),
      h('p', { class: 'muted' }, t('q2Help')),
      h('div', { class: 'choices' },
        THEMES.map(key => choice(list[key][0], list[key][1], answers.themes.includes(key), () => {
          if (answers.themes.includes(key)) answers.themes = answers.themes.filter(k => k !== key);
          else if (answers.themes.length < 3) answers.themes.push(key);
          draw();
        })),
      ),
      ...nextButton(() => (answers.themes.length ? null : t('pickThemes'))),
    ];
  }

  function stepAccent() {
    return [
      h('h1', {}, t('q3')),
      h('div', { class: 'choices' },
        choice(t('accentUs'), null, answers.accent === 'us', () => { answers.accent = 'us'; draw(); }),
        choice(t('accentUk'), null, answers.accent === 'uk', () => { answers.accent = 'uk'; draw(); }),
      ),
      ...nextButton(() => (answers.accent ? null : t('pickOne'))),
    ];
  }

  function stepStats() {
    return [
      h('h1', {}, t('q4')),
      h('p', { class: 'muted' }, t('q4Help')),
      h('div', { class: 'choices' },
        choice(t('yesHelp'), null, answers.stats_consent === true, () => { answers.stats_consent = true; draw(); }),
        choice(t('noThanks'), null, answers.stats_consent === false, () => { answers.stats_consent = false; draw(); }),
      ),
      ...nextButton(() => (answers.stats_consent === null ? t('pickOne') : null)),
    ];
  }

  async function save(btn, errors) {
    await busy(btn, async () => {
      try {
        applySettings(await api('PATCH', '/me/settings', answers));
        location.hash = '#/today';
        render();
      } catch (err) {
        showError(errors, err);
      }
    });
  }

  draw();
}
