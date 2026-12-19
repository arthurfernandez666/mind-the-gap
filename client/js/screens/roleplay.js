// Conversation / jeu de rôle : scénario avec un objectif, échange façon messagerie (voix ou texte),
// erreurs signalées discrètement sur mes bulles, bilan détaillé à la fin.

import { api } from '../api.js';
import { navigate, state } from '../app.js';
import { answerBox } from '../answer.js';
import { analysisParts } from '../feedback.js';
import { t } from '../i18n.js';
import { busy, h, icon, showError } from '../ui.js';
import { speak, speakButtons, stopSpeaking } from '../voice.js';

function spinner(label) {
  return h('div', { class: 'card center', role: 'status' }, h('div', { class: 'spinner' }), h('p', { class: 'muted' }, label));
}

export function renderRoleplay(root) {
  let session = null;
  let box = null;

  const head = h('div', { class: 'header' },
    h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('quit'), onclick: quit }, icon('close')),
    h('h1', { style: 'flex:1;font-size:1.2rem' }, t('sessionTypes').roleplay[0]),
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

  async function load() {
    show(spinner(t('preparing')));
    try {
      session = await api('POST', '/sessions', { kind: 'roleplay' });
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(msg, h('button', { class: 'btn block', type: 'button', onclick: load }, t('retry')));
      return;
    }
    scenario();
  }

  function scenarioCard(compact = false) {
    const sc = session.topic;
    const goal = h('p', { class: 'notice ok small', style: 'margin:.4rem 0 0' }, `${t('goal')} : ${sc.goal}`);
    if (compact) return h('details', { class: 'card' }, h('summary', {}, sc.title), h('p', { class: 'small' }, sc.situation), goal);
    return h('div', { class: 'card' },
      h('h2', { style: 'margin:0 0 .4rem' }, sc.title),
      h('p', {}, sc.situation),
      h('p', { class: 'small' }, h('strong', {}, `${t('yourRole')} : `), sc.learner_role),
      h('p', { class: 'small' }, h('strong', {}, `${t('aiRole')} : `), sc.ai_role),
      goal,
    );
  }

  function scenario() {
    show(
      scenarioCard(),
      h('p', { class: 'muted small' }, t('roleplayIntro')),
      h('button', { class: 'btn primary block', type: 'button', onclick: chat }, t('startConversation')),
    );
  }

  // ------------------------------------------------------------ Messagerie
  const thread = h('div', { class: 'thread', 'aria-live': 'polite' });
  const footer = h('div');
  const msg = h('div');

  function aiBubble(text) {
    return h('div', { class: 'bubble ai' }, h('p', {}, text), speakButtons(text));
  }

  function learnerBubble(text, note) {
    const b = h('div', { class: 'bubble me' }, h('p', {}, text));
    if (note) addNote(b, note);
    return b;
  }

  function addNote(bubble, note) {
    const tip = h('p', { class: 'small note-text', hidden: true }, `${note.original} → `, h('strong', {}, note.corrected));
    const dot = h('button', { class: 'note-dot', type: 'button', 'aria-label': t('seeNote'), title: t('seeNote'), onclick: () => { tip.hidden = !tip.hidden; } });
    bubble.append(dot, tip);
  }

  function chat() {
    thread.replaceChildren(...session.topic.dialog.map(m => (m.role === 'ai' ? aiBubble(m.text) : learnerBubble(m.text, m.note))));
    show(scenarioCard(true), thread, msg, footer);
    const first = session.topic.dialog.at(-1);
    if (first?.role === 'ai') speak(first.text);
    if (session.topic.ended) return ended();
    inputBar();
  }

  function inputBar() {
    box = answerBox({ onSubmit: (a, ms) => say(a) });
    const help = h('div');
    const helpBtn = h('button', { class: 'btn small', type: 'button', onclick: e => busy(e.currentTarget, async () => {
      try {
        const r = await api('POST', `/sessions/${session.id}/help`);
        help.replaceChildren(h('div', { class: 'card small' },
          h('div', { class: 'row', style: 'justify-content:space-between' }, h('strong', {}, r.suggestion), speakButtons(r.suggestion)),
          h('p', { class: 'muted', style: 'margin:.2rem 0 0' }, r.gloss)));
      } catch (err) { showError(help, err); }
    }) }, t('helpMe'));
    footer.replaceChildren(
      box.el,
      h('div', { class: 'row', style: 'justify-content:space-between;margin-top:8px' },
        helpBtn,
        h('button', { class: 'linkish small', type: 'button', onclick: feedback }, t('endConversation')),
      ),
      help,
    );
    footer.scrollIntoView({ block: 'end', behavior: 'smooth' });
  }

  async function say(a) {
    footer.replaceChildren(h('p', { class: 'center muted small' }, h('span', { class: 'spinner small' }), ' ', a.audio ? t('transcribing') : t('sending')));
    msg.replaceChildren();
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
      inputBar();
      return;
    }
    const mine = learnerBubble(turn.text);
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
    if (r.note) addNote(mine, r.note);
    thread.append(aiBubble(r.reply));
    session.topic.goal_reached = r.goal_reached;
    speak(r.reply);
    if (r.ended) ended();
    else inputBar();
  }

  function ended() {
    footer.replaceChildren(
      h('p', { class: 'notice ok' }, t('conversationOver')),
      h('button', { class: 'btn primary block', type: 'button', onclick: feedback }, t('seeFeedback')),
    );
  }

  // ------------------------------------------------------------ Bilan
  async function feedback() {
    stopSpeaking();
    show(spinner(t('analysing')));
    let a;
    try {
      a = await api('POST', `/sessions/${session.id}/feedback`);
    } catch (err) {
      const m = h('div');
      showError(m, err);
      show(m, h('button', { class: 'btn block', type: 'button', onclick: feedback }, t('retry')),
        h('button', { class: 'btn block', type: 'button', onclick: chat }, t('backToConversation')));
      return;
    }
    show(
      h('p', { class: `notice ${a.goal_reached ? 'ok' : 'warn'}` }, `${a.goal_reached ? t('goalReached') : t('goalNotReached')} ${a.goal}`),
      ...analysisParts(a),
      h('div', { class: 'stack', style: 'margin-top:12px' },
        h('button', { class: 'btn primary block', type: 'button', onclick: e => busy(e.currentTarget, finish) }, t('finish')),
      ),
    );
  }

  async function finish() {
    try { await api('POST', `/sessions/${session.id}/end`); } catch { /* bilan non indispensable */ }
    navigate('today');
  }

  load();
}
