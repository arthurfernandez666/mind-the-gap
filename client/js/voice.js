// Voix de l'appli : synthèse vocale du navigateur, à la vitesse choisie dans les réglages.
// (La voix neuronale du serveur viendra plus tard ; celle-ci reste le secours.)

import { state } from './app.js';
import { h, icon } from './ui.js';
import { t } from './i18n.js';

let voices = [];
function loadVoices() {
  if ('speechSynthesis' in window) voices = speechSynthesis.getVoices();
}
loadVoices();
if ('speechSynthesis' in window) speechSynthesis.addEventListener?.('voiceschanged', loadVoices);

const BETTER = /premium|enhanced|neural|natural|siri/i;
let current = null; // phrase en cours (voir speak)

function pickVoice(lang) {
  const norm = v => v.lang.replace('_', '-').toLowerCase();
  const exact = voices.filter(v => norm(v) === lang.toLowerCase());
  const close = exact.length ? exact : voices.filter(v => norm(v).startsWith(lang.slice(0, 2)));
  return close.find(v => BETTER.test(v.name)) || close.find(v => v.localService) || close[0] || null;
}

export function canSpeak() {
  return 'speechSynthesis' in window;
}

export function stopSpeaking() {
  if (canSpeak()) speechSynthesis.cancel();
}

// lang : 'en' (accent des réglages) ou 'fr'. rate : multiplicateur, par défaut la vitesse des réglages.
export function speak(text, { lang = 'en', rate } = {}) {
  if (!canSpeak() || !text) return Promise.resolve();
  stopSpeaking();
  const s = state.settings || {};
  const code = lang === 'fr' ? 'fr-FR' : s.accent === 'uk' ? 'en-GB' : 'en-US';
  const u = new SpeechSynthesisUtterance(text);
  u.lang = code;
  const voice = pickVoice(code);
  if (voice) u.voice = voice;
  u.rate = Math.min(2, Math.max(0.5, rate ?? s.voice_rate ?? 1));
  // Chrome peut « oublier » une phrase en cours (fin jamais signalée) : on garde une référence,
  // et un délai de secours, calculé sur la longueur du texte, termine l'attente.
  current = u;
  const words = text.split(/\s+/).length;
  const safety = (words / (2.6 * u.rate)) * 1000 + 2500;
  return new Promise(resolve => {
    let timer;
    const done = () => { clearTimeout(timer); if (current === u) current = null; resolve(); };
    u.onend = done;
    u.onerror = done;
    timer = setTimeout(done, safety);
    speechSynthesis.speak(u);
  });
}

// Boutons ▶ (vitesse réglée) et ralenti (une fois, plus lent)
export function speakButtons(text, { lang = 'en', pronunciation = false } = {}) {
  const base = () => (pronunciation ? state.settings?.pronunciation_rate : state.settings?.voice_rate) ?? 1;
  return h('span', { class: 'speak-btns' },
    h('button', { class: 'icon-btn small', type: 'button', 'aria-label': t('listen'), title: t('listen'), onclick: () => speak(text, { lang, rate: base() }) }, icon('play')),
    h('button', { class: 'icon-btn small', type: 'button', 'aria-label': t('slow'), title: t('slow'), onclick: () => speak(text, { lang, rate: base() * 0.7 }) }, icon('slow')),
  );
}
