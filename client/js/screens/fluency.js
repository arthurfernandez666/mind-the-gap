// Fluidité 4/3/2 : la même histoire en 3 tours de plus en plus courts, sans correction entre les tours.
// À la fin : débit, pauses et hésitations par tour, puis 1 ou 2 remarques.

import { api } from '../api.js';
import { navigate } from '../app.js';
import { analysisParts, fill } from '../feedback.js';
import { t } from '../i18n.js';
import { recordingSupported, startRecording } from '../recorder.js';
import { busy, h, icon, showError, stations } from '../ui.js';
import { speakButtons, stopSpeaking } from '../voice.js';

function fmt(seconds) {
  const s = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function spinner(label) {
  return h('div', { class: 'card center', role: 'status' }, h('div', { class: 'spinner' }), h('p', { class: 'muted' }, label));
}

// Petit signal sonore au changement de tour
function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = 880;
    gain.gain.setValueAtTime(0.2, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.4);
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.4);
    osc.onended = () => ctx.close();
  } catch { /* pas de son, sans gravité */ }
}

export function renderFluency(root) {
  let session = null;
  let recording = null;
  let tick = null;
  const uploads = [];

  const head = h('div', { class: 'header' },
    h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('quit'), onclick: quit }, icon('close')),
    h('h1', { style: 'flex:1;font-size:1.2rem' }, t('sessionTypes').fluency[0]),
  );
  const body = h('div');
  root.append(head, body);

  function quit() {
    clearInterval(tick);
    recording?.cancel();
    stopSpeaking();
    navigate('sessions');
  }

  function show(...nodes) {
    body.replaceChildren(...nodes.filter(Boolean));
    window.scrollTo(0, 0);
  }

  async function load() {
    show(spinner(t('tellLoading')));
    try {
      session = await api('POST', '/sessions', { kind: 'fluency' });
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(msg, h('button', { class: 'btn block', type: 'button', onclick: load }, t('retry')));
      return;
    }
    intro();
  }

  function topicCard() {
    const tp = session.topic;
    const hints = h('ul', { class: 'hints', hidden: true }, tp.expressions.map(x => h('li', {}, x, speakButtons(x))));
    const helpBtn = h('button', { class: 'btn small', type: 'button', onclick: () => { hints.hidden = false; helpBtn.remove(); } }, t('help'));
    return h('div', { class: 'card' },
      h('div', { class: 'row', style: 'justify-content:space-between' },
        h('h2', { style: 'margin:.2rem 0' }, tp.title), speakButtons(`${tp.title}. ${tp.questions.join(' ')}`)),
      h('ul', { class: 'questions' }, tp.questions.map(q => h('li', {}, q))),
      helpBtn, hints,
    );
  }

  const minutes = secs => (secs % 60 ? (secs / 60).toFixed(1).replace('.', ',') : String(secs / 60));

  function intro() {
    const rounds = session.topic.rounds;
    if (!recordingSupported()) {
      show(topicCard(), h('p', { class: 'notice warn' }, t('fluencyNeedsMic')));
      return;
    }
    show(
      topicCard(),
      h('p', { class: 'muted small' }, fill(t('fluencyIntro'), { a: minutes(rounds[0]), b: minutes(rounds[1]), c: minutes(rounds[2]) })),
      h('button', { class: 'btn primary block', type: 'button', onclick: () => round(0) }, icon('mic'), fill(t('startRound'), { n: 1 })),
    );
  }

  async function round(i) {
    const total = session.topic.rounds[i];
    const timer = h('div', { class: 'timer big' }, fmt(total));
    const bar = h('div', { class: 'level' }, h('span'));
    const level = h('div', { class: 'level' }, h('span'));
    const stop = h('button', { class: 'mic on', type: 'button', 'aria-label': t('tapToStop') }, icon('stop'));
    const msg = h('div');
    show(
      stations(i + 1, session.topic.rounds.length, fill(t('roundOf'), { n: i + 1, total: session.topic.rounds.length })),
      h('p', { class: 'center muted' }, fill(t('roundOf'), { n: i + 1, total: session.topic.rounds.length })),
      h('div', { class: 'card center' }, timer, bar, stop, h('p', { class: 'small muted' }, t('fluencyKeepGoing')), level, msg),
      h('details', { class: 'card' }, h('summary', {}, t('topicReminder')), topicCard()),
    );
    try {
      recording = await startRecording({ onLevel: v => { level.firstChild.style.width = `${Math.round(v * 100)}%`; } });
    } catch (err) {
      msg.replaceChildren(h('p', { class: 'notice bad' }, err?.name === 'NotAllowedError' ? t('micDenied') : t('micUnsupported')));
      return;
    }
    beep();
    const started = Date.now();
    tick = setInterval(() => {
      const elapsed = (Date.now() - started) / 1000;
      timer.textContent = fmt(total - elapsed);
      bar.firstChild.style.width = `${Math.min(100, (elapsed / total) * 100)}%`;
      if (elapsed >= total) finishRound(i);
    }, 250);
    stop.addEventListener('click', () => finishRound(i));
  }

  async function finishRound(i) {
    clearInterval(tick);
    const rec = recording;
    recording = null;
    if (!rec) return;
    beep();
    const blob = await rec.stop();
    const form = new FormData();
    form.append('audio', blob, `round${i + 1}${rec.ext}`);
    // Envoi en arrière-plan : on enchaîne sans attendre la transcription.
    const p = api('POST', `/sessions/${session.id}/turns/audio`, form);
    p.catch(() => {});
    uploads[i] = p;
    if (i + 1 < session.topic.rounds.length) between(i + 1);
    else results();
  }

  function between(i) {
    show(
      h('div', { class: 'card center' },
        h('h2', {}, fill(t('roundDone'), { n: i })),
        h('p', {}, fill(t('nextRound'), { n: i + 1, min: minutes(session.topic.rounds[i]) })),
        h('p', { class: 'small muted' }, t('fluencySameStory')),
      ),
      h('button', { class: 'btn primary block', type: 'button', onclick: () => round(i) }, icon('mic'), fill(t('startRound'), { n: i + 1 })),
    );
  }

  async function results() {
    show(spinner(t('transcribing')));
    const turns = [];
    for (const p of uploads) {
      try { turns.push(await p); } catch (err) { turns.push(null); }
    }
    let sum;
    try {
      sum = await api('POST', `/sessions/${session.id}/end`);
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(msg, h('button', { class: 'btn block', type: 'button', onclick: results }, t('retry')));
      return;
    }
    const rounds = sum.rounds || [];
    const maxWpm = Math.max(1, ...rounds.map(r => r.wpm || 0));
    const rows = (label, key, better) => h('tr', {}, h('th', { scope: 'row' }, label), rounds.map(r => h('td', {}, r[key] ?? '–')), h('td', { class: 'small muted' }, better));
    const last = turns.filter(Boolean).at(-1);
    const detail = last
      ? h('button', { class: 'btn block', type: 'button', onclick: e => busy(e.currentTarget, async () => {
          const a = await api('POST', `/turns/${last.id}/analysis`);
          body.append(...analysisParts(a));
          e.target.remove?.();
        }) }, t('lastRoundCorrections'))
      : null;
    const failed = turns.length - turns.filter(Boolean).length;
    show(
      h('h2', {}, t('fluencyResults')),
      failed ? h('p', { class: 'notice warn small' }, fill(t('roundsLost'), { n: failed })) : null,
      h('div', { class: 'card' },
        h('p', { class: 'small muted', style: 'margin-top:0' }, t('wpmByRound')),
        rounds.map((r, i) => h('div', { class: 'bar-row' },
          h('span', { class: 'small' }, fill(t('roundN'), { n: i + 1 })),
          h('span', { class: 'bar' }, h('span', { style: `width:${Math.round(((r.wpm || 0) / maxWpm) * 100)}%` })),
          h('strong', {}, r.wpm ?? '–'),
        )),
        h('table', { class: 'metrics' },
          h('thead', {}, h('tr', {}, h('th', {}), rounds.map((_, i) => h('th', { scope: 'col' }, fill(t('roundN'), { n: i + 1 }))), h('th', {}))),
          h('tbody', {},
            rows(t('longPauses'), 'long_pauses', '↓'),
            rows(t('fillers'), 'fillers', '↓'),
            rounds.some(r => r.long_pauses) ? rows(t('meanRun'), 'mean_run', '↑') : null,
          ),
        ),
      ),
      sum.remarks?.length ? h('div', { class: 'card' }, h('ul', {}, sum.remarks.map(r => h('li', {}, r)))) : null,
      h('div', { class: 'stack' },
        detail,
        h('button', { class: 'btn primary block', type: 'button', onclick: () => navigate('today') }, t('backHome')),
      ),
    );
  }

  load();
}
