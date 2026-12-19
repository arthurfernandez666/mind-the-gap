// Conversation libre : un vrai échange à l'oral (ou à l'écrit). Après chaque message : score, erreurs et
// version corrigée ; « Refaire » permet de redire le dernier message. À la fin, débrief détaillé et
// types d'erreurs qui reviennent, avec un lien vers les cours sur mesure.

import { api } from '../api.js';
import { navigate, state } from '../app.js';
import { answerBox } from '../answer.js';
import { correctionCard, fill } from '../feedback.js';
import { t } from '../i18n.js';
import { unlockAudio } from '../recorder.js';
import { busy, h, icon, showError } from '../ui.js';
import { speak, speakButtons, stopSpeaking } from '../voice.js';

function spinner(label, help = '') {
  return h('div', { class: 'card center', role: 'status' }, h('div', { class: 'spinner' }), h('p', { class: 'muted' }, label),
    help ? h('p', { class: 'small muted' }, help) : null);
}

function tone(score) {
  return score >= 90 ? 'ok' : score >= 70 ? 'warn' : 'bad';
}

function scorePill(score) {
  return h('span', { class: `pill score ${tone(score)}`, title: t('score') }, `${score}/100`);
}

export function renderChat(root) {
  let session = null;
  let box = null;
  let started = false;
  const avg = h('span', { class: 'pill line', hidden: true });

  const head = h('div', { class: 'header' },
    h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('quit'), onclick: quit }, icon('close')),
    h('h1', { style: 'flex:1;font-size:1.2rem' }, t('sessionTypes').chat[0]),
    avg,
  );
  const body = h('div');
  root.append(head, body);

  function quit() {
    stopSpeaking();
    box?.cancel();
    navigate('sessions');
  }

  function show(...nodes) {
    box?.cancel();
    body.replaceChildren(...nodes.filter(Boolean));
    window.scrollTo(0, 0);
  }

  function setAverage(value) {
    avg.hidden = value == null;
    if (value != null) avg.textContent = `${t('average')} ${value}`;
  }

  async function load() {
    show(spinner(t('preparing')));
    try {
      session = await api('POST', '/sessions', { kind: 'chat' });
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(msg, h('button', { class: 'btn block', type: 'button', onclick: load }, t('retry')));
      return;
    }
    show(
      h('div', { class: 'card' },
        h('h2', { style: 'margin:0 0 .4rem' }, session.topic.title),
        h('p', {}, t('chatIntro')),
        state.settings?.hands_free ? h('p', { class: 'small muted' }, t('handsFreeHelp')) : null,
      ),
      h('button', { class: 'btn primary block', type: 'button', onclick: () => { unlockAudio(); started = true; conversation(); } }, t('startConversation')),
    );
  }

  // ------------------------------------------------------------ Fil de la conversation
  const thread = h('div', { class: 'thread', 'aria-live': 'polite' });
  const footer = h('div');
  const msg = h('div');

  function aiBubble(text) {
    return h('div', { class: 'bubble ai' }, h('p', {}, text), speakButtons(text));
  }

  // Mon message et, dessous, son évaluation
  function learnerBlock(m) {
    const group = h('div', { class: 'exchange' }, h('div', { class: 'bubble me' }, h('p', {}, m.text)));
    if (m.score != null) group.append(assessment(m));
    return group;
  }

  function assessment(m) {
    const errs = m.errors || [];
    return h('div', { class: 'assess' },
      h('div', { class: 'row' }, scorePill(m.score), errs.length ? null : h('span', { class: 'small ok-text' }, t('perfect'))),
      m.corrected ? h('p', { class: 'small', style: 'margin:.3rem 0' }, h('span', { class: 'muted' }, `${t('correctedVersion')} : `),
        h('strong', {}, m.corrected), speakButtons(m.corrected)) : null,
      errs.length ? h('ul', { class: 'assess-errors' }, errs.map(e => h('li', {},
        h('span', { class: 'wrong-inline' }, e.original), ' → ', h('strong', {}, e.corrected),
        h('span', { class: 'small muted' }, ` · ${e.explanation}`)))) : null,
    );
  }

  function conversation() {
    thread.replaceChildren(...session.topic.dialog.map(m => (m.role === 'ai' ? aiBubble(m.text) : learnerBlock(m))));
    show(thread, msg, footer);
    setAverage(averageOf(session.topic.dialog));
    if (session.topic.ended) return ended();
    const last = session.topic.dialog.at(-1);
    if (last?.role === 'ai' && started) speak(last.text).then(() => inputBar(true));
    else inputBar(false);
    if (session.topic.dialog.length >= 3) redoButton();
  }

  function averageOf(dialog) {
    const s = dialog.filter(m => m.role === 'learner' && m.score != null).map(m => m.score);
    return s.length ? Math.round(s.reduce((a, b) => a + b, 0) / s.length) : null;
  }

  // Bouton « Refaire » sous le dernier échange
  let redoEl = null;
  function redoButton() {
    redoEl?.remove();
    redoEl = h('div', { class: 'row', style: 'justify-content:flex-end;margin:-4px 0 4px' },
      h('button', { class: 'btn small', type: 'button', onclick: e => busy(e.currentTarget, redo) }, icon('redo'), t('redo')));
    const lastAi = thread.lastElementChild;
    lastAi?.before(redoEl);
  }

  async function redo() {
    stopSpeaking();
    box?.cancel();
    let r;
    try {
      r = await api('POST', `/sessions/${session.id}/retry`);
    } catch (err) {
      showError(msg, err);
      return;
    }
    session.topic.dialog = r.dialog;
    // L'IA ne répond plus ; ma tentative reste visible, estompée, comme repère.
    const lastAi = thread.lastElementChild;
    lastAi?.remove();
    redoEl?.remove();
    redoEl = null;
    const attempt = thread.lastElementChild;
    attempt?.classList.add('old');
    setAverage(r.average);
    msg.replaceChildren(h('p', { class: 'small muted' }, t('redoHint')));
    inputBar(true);
  }

  function inputBar(autoStart) {
    box = answerBox({ onSubmit: a => say(a), autoStart });
    footer.replaceChildren(
      box.el,
      h('div', { class: 'row', style: 'justify-content:flex-end;margin-top:8px' },
        h('button', { class: 'linkish small', type: 'button', onclick: debrief }, t('endAndReview')),
      ),
    );
    footer.scrollIntoView({ block: 'end', behavior: 'smooth' });
  }

  async function say(a) {
    footer.replaceChildren(h('p', { class: 'center muted small' }, h('span', { class: 'spinner small' }), ' ', a.audio ? t('transcribing') : t('sending')));
    let turn;
    try {
      if (a.audio) {
        const form = new FormData();
        form.append('audio', a.audio, `turn${a.ext}`);
        turn = await api('POST', `/sessions/${session.id}/turns/audio`, form);
      } else {
        turn = await api('POST', `/sessions/${session.id}/turns/text`, { text: a.text });
      }
    } catch (err) {
      showError(msg, err);
      inputBar(false);
      return;
    }
    msg.replaceChildren();
    thread.querySelectorAll('.exchange.old').forEach(el => el.remove());
    const mine = learnerBlock({ text: turn.text });
    redoEl?.remove();
    thread.append(mine);
    footer.replaceChildren(h('p', { class: 'center muted small' }, h('span', { class: 'spinner small' }), ' ', t('aiTyping')));
    await reply(turn, mine);
  }

  async function reply(turn, mine) {
    let r;
    try {
      r = await api('POST', `/sessions/${session.id}/reply`, { turn_id: turn.id });
    } catch (err) {
      showError(msg, err);
      footer.replaceChildren(h('button', { class: 'btn block', type: 'button', onclick: () => { msg.replaceChildren(); reply(turn, mine); } }, t('retry')));
      return;
    }
    const entry = { role: 'learner', text: turn.text, turn_id: turn.id, score: r.score, corrected: r.corrected, errors: r.errors };
    session.topic.dialog.push(entry, { role: 'ai', text: r.reply });
    mine.append(assessment(entry));
    thread.append(aiBubble(r.reply));
    redoButton();
    setAverage(r.average);
    if (r.ended) {
      speak(r.reply);
      return ended();
    }
    footer.replaceChildren(h('div', { class: 'row', style: 'justify-content:flex-end' },
      h('button', { class: 'linkish small', type: 'button', onclick: debrief }, t('endAndReview'))));
    footer.scrollIntoView({ block: 'end', behavior: 'smooth' });
    await speak(r.reply);
    if (!body.contains(footer) || session.topic.dialog.at(-1)?.text !== r.reply) return;
    inputBar(true);
  }

  function ended() {
    footer.replaceChildren(
      h('p', { class: 'notice ok' }, t('conversationOver')),
      h('button', { class: 'btn primary block', type: 'button', onclick: debrief }, t('endAndReview')),
    );
  }

  // ------------------------------------------------------------ Débrief
  async function debrief() {
    stopSpeaking();
    if (!session.topic.dialog.some(m => m.role === 'learner')) return quit();
    show(spinner(t('debriefWaiting'), t('lessonsWaitingHelp')));
    let d;
    try {
      d = await api('POST', `/sessions/${session.id}/debrief`);
    } catch (err) {
      const m = h('div');
      showError(m, err);
      show(m, h('button', { class: 'btn block', type: 'button', onclick: debrief }, t('retry')),
        h('button', { class: 'btn block', type: 'button', onclick: conversation }, t('backToConversation')));
      return;
    }
    setAverage(d.average);
    const parts = [h('h2', { style: 'margin-top:0' }, t('debriefTitle'))];
    if (d.economy) parts.push(h('p', { class: 'notice warn small' }, t('economyNotice')));
    if (d.patterns.length) {
      parts.push(h('p', { class: 'label' }, t('patternsTitle')),
        ...d.patterns.map(p => h('div', { class: 'card pattern' },
          h('div', { class: 'row', style: 'justify-content:space-between' }, h('strong', {}, p.skill), h('span', { class: 'pill' }, `×${p.count}`)),
          h('p', { style: 'margin:.3rem 0 0' }, p.summary))),
        h('button', { class: 'btn block', type: 'button', onclick: () => navigate('lessons') }, icon('school'), t('seeLessons')));
    }
    parts.push(...d.messages.map(m => h('div', { class: 'card' },
      h('div', { class: 'row', style: 'justify-content:space-between' },
        h('span', { class: 'label', style: 'margin:0' }, fill(t('messageN'), { n: m.index })), m.score != null ? scorePill(m.score) : null),
      h('p', { class: 'transcript' }, m.text),
      ...(m.corrections.length ? m.corrections.map(correctionCard) : [h('p', { class: 'small ok-text' }, t('noMistake'))]),
      m.better ? h('div', { class: 'notice small' }, h('strong', {}, `${t('moreNatural')} : `), m.better, speakButtons(m.better)) : null,
    )));
    if (d.positives.length) {
      parts.push(h('p', { class: 'label' }, t('didWell')),
        h('div', { class: 'card' }, h('ul', { class: 'points' }, d.positives.map(p => h('li', { class: 'yes' }, h('span', { 'aria-hidden': 'true' }, '✓ '), p)))));
    }
    if (d.cards_created) parts.push(h('p', { class: 'small muted center' }, fill(t('cardsMade'), { n: d.cards_created })));
    parts.push(h('button', { class: 'btn primary block', type: 'button', style: 'margin-top:12px', onclick: e => busy(e.currentTarget, finish) }, t('finish')));
    show(...parts);
  }

  async function finish() {
    try { await api('POST', `/sessions/${session.id}/end`); } catch { /* bilan non indispensable */ }
    navigate('today');
  }

  load();
}
