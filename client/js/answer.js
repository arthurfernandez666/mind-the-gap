// Réponse courte à un exercice : au micro (toucher pour parler, toucher pour envoyer) ou au clavier.

import { t } from './i18n.js';
import { recordingSupported, startRecording } from './recorder.js';
import { h, icon } from './ui.js';

const MAX_SECONDS = 30;

// onSubmit({ audio, ext } | { text }, durationMs) : appelé une fois par réponse.
// voiceOnly : pas de clavier (prononciation).
export function answerBox({ onSubmit, voiceOnly = false, placeholder = '', maxSeconds = MAX_SECONDS, multiline = false }) {
  const shownAt = performance.now();
  let rec = null;
  let timer = null;
  let done = false;
  const canRecord = recordingSupported();

  const mic = h('button', { class: 'mic small', type: 'button', 'aria-label': t('tapToStart') }, icon('mic'));
  const status = h('p', { class: 'small muted', 'aria-live': 'polite' }, canRecord ? t('tapToAnswer') : '');
  const input = multiline
    ? h('textarea', { rows: 5, placeholder, 'aria-label': placeholder || t('typeInstead') })
    : h('input', { type: 'text', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder, enterkeyhint: 'send', 'aria-label': placeholder || t('typeInstead') });
  const send = h('button', { class: 'btn primary', type: 'submit' }, t('sendAnswer'));
  const form = h('form', { class: multiline ? 'stack answer-text' : 'row answer-text', hidden: canRecord },
    input, send);
  const typeBtn = h('button', { class: 'linkish small', type: 'button', onclick: () => { form.hidden = false; typeBtn.remove(); input.focus(); } }, t('typeInstead'));

  const finish = (answer) => {
    if (done) return;
    done = true;
    clearInterval(timer);
    mic.disabled = true;
    send.disabled = true;
    onSubmit(answer, Math.round(performance.now() - shownAt));
  };

  form.addEventListener('submit', e => {
    e.preventDefault();
    if (input.value.trim()) finish({ text: input.value.trim() });
  });

  mic.addEventListener('click', async () => {
    if (rec) {
      const r = rec;
      rec = null;
      mic.classList.remove('on');
      const blob = await r.stop();
      finish({ audio: blob, ext: r.ext });
      return;
    }
    try {
      rec = await startRecording();
    } catch {
      status.textContent = t('micDenied');
      form.hidden = voiceOnly;
      return;
    }
    mic.classList.add('on');
    mic.setAttribute('aria-label', t('tapToSend'));
    const start = Date.now();
    status.textContent = t('listening');
    timer = setInterval(() => {
      const left = maxSeconds - (Date.now() - start) / 1000;
      if (maxSeconds > MAX_SECONDS) status.textContent = `${t('listening')} ${Math.max(0, Math.ceil(left))} s`;
      if (left <= 0) mic.click();
    }, 500);
  });

  const el = h('div', { class: 'answer-box center' },
    canRecord ? mic : null,
    status,
    canRecord && !voiceOnly ? typeBtn : null,
    voiceOnly ? (canRecord ? null : h('p', { class: 'notice warn' }, t('micUnsupported'))) : form,
  );
  return { el, cancel: () => { rec?.cancel(); rec = null; clearInterval(timer); } };
}
