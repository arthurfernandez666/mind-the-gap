// Réponse courte à un exercice : au micro (toucher pour parler, toucher pour envoyer) ou au clavier.
// Mode mains libres (réglage) : la réponse part toute seule après un blanc ; autoStart lance le micro
// sans qu'on le touche (conversations, après la réplique lue à voix haute).

import { state } from './app.js';
import { t } from './i18n.js';
import { recordingSupported, startRecording, unlockAudio } from './recorder.js';
import { h, icon } from './ui.js';

const MAX_SECONDS = 30;
const SPEECH_MS = 300; // durée de voix nécessaire avant de guetter le blanc
const MIN_LEVEL = 0.08; // seuil de voix (volume 0..1), relevé si le bruit de fond est fort

// onSubmit({ audio, ext } | { text }, durationMs) : appelé une fois par réponse.
// voiceOnly : pas de clavier (prononciation).
export function answerBox({
  onSubmit, voiceOnly = false, placeholder = '', maxSeconds = MAX_SECONDS, multiline = false,
  handsFree = Boolean(state.settings?.hands_free), autoStart = false,
}) {
  const shownAt = performance.now();
  const silenceMs = Math.round((state.settings?.silence_seconds || 2) * 1000);
  let rec = null;
  let timer = null;
  let done = false;
  let gen = 0; // change à chaque annulation : un démarrage en cours devient caduc
  const canRecord = recordingSupported();

  const mic = h('button', { class: 'mic small', type: 'button', 'aria-label': t('tapToStart') }, icon('mic'));
  const status = h('p', { class: 'small muted', 'aria-live': 'polite' }, canRecord ? t(handsFree ? 'tapToAnswerHandsFree' : 'tapToAnswer') : '');
  const level = h('div', { class: 'level', hidden: true }, h('span'));
  const input = multiline
    ? h('textarea', { rows: 5, placeholder, 'aria-label': placeholder || t('typeInstead') })
    : h('input', { type: 'text', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder, enterkeyhint: 'send', 'aria-label': placeholder || t('typeInstead') });
  const send = h('button', { class: 'btn primary', type: 'submit' }, t('sendAnswer'));
  const form = h('form', { class: multiline ? 'stack answer-text' : 'row answer-text', hidden: canRecord },
    input, send);
  const typeBtn = h('button', { class: 'linkish small', type: 'button', onclick: () => { pause(); form.hidden = false; typeBtn.remove(); input.focus(); } }, t('typeInstead'));
  const pauseBtn = h('button', { class: 'linkish small', type: 'button', hidden: true, onclick: () => pause() }, t('pause'));

  const finish = (answer) => {
    if (done) return;
    done = true;
    clearInterval(timer);
    mic.disabled = true;
    send.disabled = true;
    pauseBtn.hidden = true;
    level.hidden = true;
    onSubmit(answer, Math.round(performance.now() - shownAt));
  };

  form.addEventListener('submit', e => {
    e.preventDefault();
    if (input.value.trim()) finish({ text: input.value.trim() });
  });

  async function stopAndSend() {
    if (!rec) return;
    const r = rec;
    rec = null;
    mic.classList.remove('on');
    clearInterval(timer);
    const blob = await r.stop();
    finish({ audio: blob, ext: r.ext });
  }

  // Arrête l'écoute sans rien envoyer (mains libres : on reprend en touchant le micro)
  function pause() {
    if (!rec) return;
    rec.cancel();
    rec = null;
    clearInterval(timer);
    mic.classList.remove('on');
    mic.setAttribute('aria-label', t('tapToStart'));
    pauseBtn.hidden = true;
    level.hidden = true;
    status.textContent = t('paused');
  }

  // Guette un blanc : après un peu de voix, un silence de silenceMs envoie la réponse.
  function silenceWatcher() {
    let floor = null;
    let voiced = 0;
    let quietSince = null;
    let last = performance.now();
    return v => {
      const now = performance.now();
      const dt = now - last;
      last = now;
      // Bruit de fond : suit vite les baisses, très lentement les hausses
      floor = floor === null || v < floor ? v : floor + (v - floor) * 0.002;
      const threshold = Math.max(MIN_LEVEL, floor * 3);
      level.firstChild.style.width = `${Math.round(v * 100)}%`;
      if (v > threshold) {
        voiced += dt;
        quietSince = null;
      } else if (voiced >= SPEECH_MS) {
        quietSince ??= now;
        if (now - quietSince >= silenceMs) stopAndSend();
      }
    };
  }

  async function start() {
    if (rec || done || !el.isConnected) return;
    const g = gen;
    let r;
    try {
      r = await startRecording({ onLevel: handsFree ? silenceWatcher() : undefined });
    } catch {
      status.textContent = t('micDenied');
      form.hidden = voiceOnly;
      return;
    }
    if (done || g !== gen || !el.isConnected) { r.cancel(); return; }
    rec = r;
    mic.classList.add('on');
    mic.setAttribute('aria-label', t('tapToSend'));
    pauseBtn.hidden = !handsFree;
    level.hidden = !handsFree;
    const startedAt = Date.now();
    status.textContent = handsFree ? t('listeningHandsFree') : t('listening');
    timer = setInterval(() => {
      const left = maxSeconds - (Date.now() - startedAt) / 1000;
      if (maxSeconds > MAX_SECONDS) status.textContent = `${t('listening')} ${Math.max(0, Math.ceil(left))} s`;
      if (left <= 0) stopAndSend();
    }, 500);
  }

  mic.addEventListener('click', () => {
    unlockAudio();
    if (rec) stopAndSend();
    else start();
  });

  const el = h('div', { class: 'answer-box center' },
    canRecord ? mic : null,
    status,
    canRecord && handsFree ? level : null,
    canRecord && handsFree ? pauseBtn : null,
    canRecord && !voiceOnly ? typeBtn : null,
    voiceOnly ? (canRecord ? null : h('p', { class: 'notice warn' }, t('micUnsupported'))) : form,
  );
  if (canRecord && handsFree && autoStart) setTimeout(start, 150);
  return { el, cancel: () => { gen += 1; rec?.cancel(); rec = null; clearInterval(timer); } };
}
