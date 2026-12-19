// Écouter et reformuler : un court texte lu par la voix, questions de compréhension, résumé à l'oral,
// puis le texte apparaît et on touche les mots inconnus pour en faire des fiches.

import { api } from '../api.js';
import { navigate, state } from '../app.js';
import { answerBox } from '../answer.js';
import { analysisParts, fill } from '../feedback.js';
import { t } from '../i18n.js';
import { busy, h, icon, showError } from '../ui.js';
import { speak, speakButtons, stopSpeaking } from '../voice.js';

const SPEEDS = [0.8, 1, 1.2];

function spinner(label) {
  return h('div', { class: 'card center', role: 'status' }, h('div', { class: 'spinner' }), h('p', { class: 'muted' }, label));
}

function sentences(text) {
  return text.match(/[^.!?]+[.!?]+["')\]]*\s*|[^.!?]+$/g)?.map(x => x.trim()).filter(Boolean) || [text];
}

export function renderListen(root) {
  let session = null;
  let box = null;
  let rate = state.settings?.voice_rate ?? 1;
  let parts = [];
  let at = 0;
  let playing = false;
  let plays = 0;
  let score = { ok: 0, total: 0 };

  const head = h('div', { class: 'header' },
    h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('quit'), onclick: quit }, icon('close')),
    h('h1', { style: 'flex:1;font-size:1.2rem' }, t('sessionTypes').listen[0]),
  );
  const body = h('div');
  root.append(head, body);

  function quit() {
    playing = false;
    stopSpeaking();
    box?.cancel();
    navigate('sessions');
  }

  function show(...nodes) {
    box?.cancel();
    body.replaceChildren(...nodes.filter(Boolean));
    window.scrollTo(0, 0);
  }

  async function load() {
    show(spinner(t('preparing')));
    try {
      session = await api('POST', '/sessions', { kind: 'listen' });
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(msg, h('button', { class: 'btn block', type: 'button', onclick: load }, t('retry')));
      return;
    }
    parts = sentences(session.topic.text);
    playerScreen();
  }

  // ------------------------------------------------------------ Lecteur
  function player() {
    const playBtn = h('button', { class: 'mic', type: 'button', 'aria-label': t('listen') }, icon('play'));
    const where = h('p', { class: 'small muted' });
    const chips = h('div', { class: 'chips', role: 'group', 'aria-label': t('speed') });

    const refresh = () => {
      playBtn.replaceChildren(icon(playing ? 'stop' : 'play'));
      playBtn.setAttribute('aria-label', playing ? t('pause') : t('listen'));
      where.textContent = fill(t('sentenceOf'), { n: Math.min(at + 1, parts.length), total: parts.length });
      chips.replaceChildren(...SPEEDS.map(v => h('button', {
        class: `chip ${Math.abs(v - rate) < 0.01 ? 'on' : ''}`, type: 'button', 'aria-pressed': String(Math.abs(v - rate) < 0.01),
        onclick: () => { rate = v; refresh(); },
      }, `${String(v).replace('.', ',')}×`)));
    };

    async function playFrom() {
      playing = true;
      refresh();
      if (at === 0) plays += 1;
      while (playing && at < parts.length) {
        await speak(parts[at], { rate });
        if (!playing) return;
        at += 1;
        refresh();
      }
      playing = false;
      if (at >= parts.length) at = 0;
      refresh();
    }

    playBtn.addEventListener('click', () => {
      if (playing) { playing = false; stopSpeaking(); refresh(); } else playFrom();
    });
    const back = h('button', { class: 'btn small', type: 'button', onclick: () => {
      const was = playing;
      playing = false;
      stopSpeaking();
      at = Math.max(0, at - 1);
      refresh();
      if (was) setTimeout(playFrom, 50);
    } }, t('previousSentence'));
    refresh();
    return h('div', { class: 'card center' }, playBtn, where, h('div', { class: 'row', style: 'justify-content:center;gap:8px;flex-wrap:wrap' }, back, chips));
  }

  function playerScreen() {
    show(
      h('p', { class: 'muted small' }, t('listenIntro')),
      h('div', { class: 'card' }, h('h2', { style: 'margin:0' }, session.topic.title)),
      player(),
      h('button', { class: 'btn primary block', type: 'button', onclick: () => { playing = false; stopSpeaking(); question(0); } }, t('toQuestions')),
    );
  }

  // ------------------------------------------------------------ Questions
  function question(i) {
    const qs = session.topic.questions;
    if (i >= qs.length) return retell();
    const q = qs[i];
    box = answerBox({ onSubmit: (a, ms) => answer(i, a, ms) });
    show(
      h('p', { class: 'center muted small' }, fill(t('questionOf'), { n: i + 1, total: qs.length })),
      h('div', { class: 'card' }, h('div', { class: 'row', style: 'justify-content:space-between' }, h('h2', { style: 'margin:0;font-size:1.15rem' }, q.question), speakButtons(q.question))),
      box.el,
      h('details', { class: 'card' }, h('summary', {}, t('listenAgain')), player()),
    );
    if (state.settings?.auto_read) speak(q.question);
  }

  async function send(step, index, a, ms) {
    if (a.audio) {
      const form = new FormData();
      form.append('step', step);
      form.append('index', String(index));
      form.append('duration_ms', String(ms));
      form.append('audio', a.audio, `answer${a.ext}`);
      return api('POST', `/sessions/${session.id}/answers/audio`, form);
    }
    return api('POST', `/sessions/${session.id}/answers`, { step, index, text: a.text, duration_ms: ms });
  }

  async function answer(i, a, ms) {
    show(spinner(t('checking')));
    let r;
    try {
      r = await send('question', i, a, ms);
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(msg, h('button', { class: 'btn block', type: 'button', onclick: () => question(i) }, t('retry')));
      return;
    }
    score.total += 1;
    if (r.result === 'correct') score.ok += 1;
    show(
      h('p', { class: `notice ${r.result === 'correct' ? 'ok' : 'bad'}` }, t(r.result === 'correct' ? 'resultCorrect' : 'resultWrong')),
      h('div', { class: 'card' },
        a.audio ? [h('p', { class: 'small muted' }, t('youSaid')), h('p', {}, r.heard)] : null,
        r.result !== 'correct' && r.expected?.[0] ? [h('p', { class: 'small muted' }, t('expectedAnswer')), h('p', {}, h('strong', {}, r.expected[0]))] : null,
        r.feedback ? h('p', { class: 'small' }, r.feedback) : null,
      ),
      h('button', { class: 'btn primary block', type: 'button', onclick: () => question(i + 1) }, t('next')),
    );
  }

  // ------------------------------------------------------------ Résumé
  function retell() {
    box = answerBox({ onSubmit: (a, ms) => retellSend(a, ms), maxSeconds: 150, multiline: true, placeholder: t('retellPlaceholder') });
    show(
      h('div', { class: 'card' }, h('h2', { style: 'margin:0 0 .3rem' }, t('retellTitle')), h('p', { class: 'small muted', style: 'margin:0' }, t('retellHelp'))),
      box.el,
    );
  }

  async function retellSend(a, ms) {
    show(spinner(a.audio ? t('transcribing') : t('checking')));
    let r;
    try {
      r = await send('retell', 0, a, ms);
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(msg, h('button', { class: 'btn block', type: 'button', onclick: retell }, t('retry')));
      return;
    }
    reveal(r);
  }

  // ------------------------------------------------------------ Texte et mots inconnus
  function reveal(r) {
    const picked = new Set();
    const addBtn = h('button', { class: 'btn block', type: 'button', disabled: true });
    const updateAdd = () => {
      addBtn.disabled = !picked.size;
      addBtn.textContent = picked.size ? fill(t('addWords'), { n: picked.size }) : t('tapUnknownWords');
    };
    updateAdd();
    const words = session.topic.text.split(/(\s+)/).map(tok => {
      if (!tok.trim()) return tok;
      const clean = tok.replace(/^[^\w']+|[^\w']+$/g, '');
      if (!clean) return tok;
      return h('button', { class: 'word', type: 'button', onclick: e => {
        const key = clean.toLowerCase();
        if (picked.has(key)) picked.delete(key); else if (picked.size < 15) picked.add(key);
        e.currentTarget.classList.toggle('on', picked.has(key));
        updateAdd();
      } }, tok);
    });
    addBtn.addEventListener('click', () => busy(addBtn, async () => {
      try {
        const res = await api('POST', `/sessions/${session.id}/words`, { words: [...picked] });
        addBtn.replaceWith(h('p', { class: 'notice ok small' }, fill(t('cardsAdded'), { n: res.cards_created })));
      } catch (err) {
        showError(msgBox, err);
      }
    }));
    const msgBox = h('div');
    const detailBtn = h('button', { class: 'btn block', type: 'button' }, t('summaryCorrections'));
    detailBtn.addEventListener('click', () => busy(detailBtn, async () => {
      try {
        const a = await api('POST', `/turns/${r.turn_id}/analysis`);
        detailBtn.replaceWith(h('div', {}, ...analysisParts(a)));
      } catch (err) {
        showError(msgBox, err);
      }
    }));
    show(
      h('h2', {}, t('retellResult')),
      h('div', { class: 'card' },
        h('ul', { class: 'points' }, r.key_points.map((p, i) => h('li', { class: r.covered.includes(i) ? 'yes' : 'no' },
          h('span', { 'aria-hidden': 'true' }, r.covered.includes(i) ? '✓ ' : '○ '), p,
          h('span', { class: 'sr-only' }, r.covered.includes(i) ? ` (${t('covered')})` : ` (${t('missed')})`)))),
        r.feedback ? h('p', { class: 'small' }, r.feedback) : null,
        h('p', { class: 'small muted' }, fill(t('listenScore'), { ok: score.ok, total: score.total })),
      ),
      h('h2', {}, t('theText')),
      h('div', { class: 'card' },
        h('div', { class: 'row', style: 'justify-content:space-between' }, h('strong', {}, session.topic.title), speakButtons(session.topic.text)),
        h('p', { class: 'transcript tappable-words' }, words),
        addBtn,
      ),
      msgBox,
      h('div', { class: 'stack' },
        detailBtn,
        h('button', { class: 'btn primary block', type: 'button', onclick: e => busy(e.currentTarget, finish) }, t('finish')),
      ),
    );
  }

  async function finish() {
    stopSpeaking();
    try { await api('POST', `/sessions/${session.id}/end`); } catch { /* bilan non indispensable */ }
    navigate('today');
  }

  load();
}
