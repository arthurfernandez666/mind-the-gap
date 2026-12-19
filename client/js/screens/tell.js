// Séance « Raconter » : sujet, prise de parole (ou écrit), « À toi de corriger », corrections, fin.

import { api } from '../api.js';
import { navigate, state } from '../app.js';
import { t } from '../i18n.js';
import { recordingSupported, startRecording } from '../recorder.js';
import { busy, errorText, h, icon, showError } from '../ui.js';
import { speak, speakButtons, stopSpeaking } from '../voice.js';

const MAX_SECONDS = 240;

function fmt(seconds) {
  const s = Math.floor(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function fill(text, values) {
  return text.replace(/\{(\w+)\}/g, (_, k) => values[k] ?? '');
}

function spinner(label) {
  return h('div', { class: 'card center', role: 'status' }, h('div', { class: 'spinner' }), h('p', { class: 'muted' }, label));
}

// Texte avec des passages soulignés (positions [début, fin] dans le texte)
function marked(text, spans, onpick) {
  const sorted = [...spans].filter(x => x.span).sort((a, b) => a.span[0] - b.span[0]);
  const out = [];
  let at = 0;
  for (const item of sorted) {
    const [start, end] = item.span;
    if (start < at) continue;
    out.push(text.slice(at, start));
    out.push(h('button', { class: 'mark', type: 'button', onclick: e => onpick?.(item, e.currentTarget) }, text.slice(start, end)));
    at = end;
  }
  out.push(text.slice(at));
  return h('p', { class: 'transcript' }, out);
}

export function renderTell(root) {
  let session = null;
  let attempt = 0;
  const explLang = () => state.settings?.explanation_lang || 'en';
  const readExpl = (text) => { if (state.settings?.read_explanations) speak(text, { lang: explLang() }); };

  const head = h('div', { class: 'header' },
    h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('quit'), onclick: quit }, icon('close')),
    h('h1', { style: 'flex:1;font-size:1.2rem' }, t('sessionTypes').tell[0]),
  );
  const body = h('div');
  root.append(head, body);

  function quit() {
    stopSpeaking();
    recording?.cancel();
    navigate('sessions');
  }

  function show(...nodes) {
    body.replaceChildren(...nodes.filter(Boolean));
    window.scrollTo(0, 0);
  }

  // ------------------------------------------------------------ Sujet
  async function load() {
    show(spinner(t('tellLoading')));
    try {
      session = await api('POST', '/sessions', { kind: 'tell' });
      topicScreen();
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(msg, h('button', { class: 'btn block', type: 'button', onclick: load }, t('retry')));
    }
  }

  function topicCard() {
    const tp = session.topic;
    const theme = t('themesList')[session.theme]?.[0] || session.theme;
    const hints = h('ul', { class: 'hints', hidden: true }, tp.expressions.map(x => h('li', {}, x, speakButtons(x))));
    const helpBtn = h('button', { class: 'btn small', type: 'button', onclick: () => { hints.hidden = false; helpBtn.remove(); } }, t('help'));
    const reading = `${tp.title}. ${tp.questions.join(' ')}`;
    return h('div', { class: 'card' },
      h('div', { class: 'row', style: 'justify-content:space-between' },
        h('span', { class: 'pill' }, theme),
        speakButtons(reading),
      ),
      h('h2', { style: 'margin:.4rem 0' }, tp.title),
      h('ul', { class: 'questions' }, tp.questions.map(q => h('li', {}, q))),
      h('p', { class: 'small muted', style: 'margin:.6rem 0 .3rem' }, t('usefulExpressions')),
      helpBtn, hints,
    );
  }

  function topicScreen() {
    attempt += 1;
    if (attempt === 1 && state.settings?.auto_read) {
      speak(`${session.topic.title}. ${session.topic.questions.join(' ')}`);
    }
    const intro = attempt > 1
      ? h('p', { class: 'notice ok' }, t('sayItBetterHelp'))
      : h('p', { class: 'muted small' }, t('tellIntro'));
    show(topicCard(), intro, recordPanel());
  }

  // ------------------------------------------------------------ Prise de parole
  let recording = null;

  function recordPanel() {
    const panel = h('div', { class: 'card center' });
    const msg = h('div');
    if (!recordingSupported()) {
      panel.append(h('p', { class: 'notice warn' }, t('micUnsupported')));
      panel.append(h('button', { class: 'btn block', type: 'button', onclick: writeScreen }, t('writeInstead')));
      return panel;
    }
    const timer = h('div', { class: 'timer' }, '0:00');
    const level = h('div', { class: 'level' }, h('span'));
    const mic = h('button', { class: 'mic', type: 'button', 'aria-label': t('tapToStart') }, icon('mic'));
    const label = h('p', { class: 'muted small' }, t('tapToStart'));
    const restart = h('button', { class: 'btn small', type: 'button', hidden: true }, icon('redo'), t('restart'));
    const write = h('button', { class: 'linkish', type: 'button', onclick: writeScreen }, t('writeInstead'));
    let started = 0, tick = null;

    function reset() {
      clearInterval(tick);
      recording = null;
      mic.classList.remove('on');
      mic.replaceChildren(icon('mic'));
      mic.setAttribute('aria-label', t('tapToStart'));
      label.textContent = t('tapToStart');
      timer.textContent = '0:00';
      level.firstChild.style.width = '0';
      restart.hidden = true;
      write.hidden = false;
    }

    async function begin() {
      stopSpeaking();
      msg.replaceChildren();
      try {
        recording = await startRecording({ onLevel: v => { level.firstChild.style.width = `${Math.round(v * 100)}%`; } });
      } catch (err) {
        msg.replaceChildren(h('p', { class: 'notice bad' }, err?.name === 'NotAllowedError' ? t('micDenied') : t('micUnsupported')));
        return;
      }
      started = Date.now();
      mic.classList.add('on');
      mic.replaceChildren(icon('stop'));
      mic.setAttribute('aria-label', t('tapToStop'));
      label.textContent = t('tapToStop');
      restart.hidden = false;
      write.hidden = true;
      tick = setInterval(() => {
        const s = (Date.now() - started) / 1000;
        timer.textContent = fmt(s);
        if (s >= MAX_SECONDS) finish();
      }, 250);
    }

    async function finish() {
      clearInterval(tick);
      const rec = recording;
      recording = null;
      const blob = await rec.stop();
      submitAudio(blob, rec.ext);
    }

    mic.addEventListener('click', () => (recording ? finish() : begin()));
    restart.addEventListener('click', () => { recording?.cancel(); reset(); });
    panel.append(timer, mic, label, level, restart, msg, write);
    return panel;
  }

  function writeScreen() {
    const area = h('textarea', { rows: 8, placeholder: t('writePlaceholder'), 'aria-label': t('writePlaceholder') });
    const msg = h('div');
    const send = h('button', { class: 'btn primary block', type: 'submit' }, t('send'));
    show(
      topicCard(),
      h('form', {
        class: 'card',
        onsubmit: e => {
          e.preventDefault();
          if (!area.value.trim()) return;
          busy(send, async () => {
            try {
              const turn = await api('POST', `/sessions/${session.id}/turns/text`, { text: area.value });
              feedback(turn);
            } catch (err) {
              showError(msg, err);
            }
          });
        },
      }, area, msg, send),
      h('button', { class: 'linkish', type: 'button', onclick: () => show(topicCard(), recordPanel()) }, t('speakInstead')),
    );
    area.focus();
  }

  async function submitAudio(blob, ext) {
    show(spinner(t('transcribing')));
    const form = new FormData();
    form.append('audio', blob, `recording${ext}`);
    try {
      const turn = await api('POST', `/sessions/${session.id}/turns/audio`, form);
      feedback(turn);
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      show(topicCard(), msg, recordPanel());
    }
  }

  // ------------------------------------------------------------ Retour
  function feedback(turn) {
    // Repérage rapide et analyse complète lancés ensemble
    const spotsP = api('POST', `/turns/${turn.id}/spots`).catch(() => null);
    let analysisP = api('POST', `/turns/${turn.id}/analysis`);
    analysisP.catch(() => {}); // erreur gérée à l'affichage

    const hint = h('p', { class: 'notice', hidden: true });
    const transcriptBox = h('div', {}, h('p', { class: 'transcript' }, turn.text));
    const status = h('p', { class: 'muted small' }, t('lookingForSpots'));
    const showBtn = h('button', { class: 'btn primary block', type: 'button' }, t('showCorrections'));
    const m = turn.metrics || {};
    const facts = turn.mode === 'voice'
      ? h('p', { class: 'small muted' }, [fmt(m.duration_s || 0), m.wpm ? `${m.wpm} ${t('wpm')}` : null, `${m.words || 0} ${t('wordsLabel')}`].filter(Boolean).join(' · '))
      : null;

    show(
      h('h2', {}, t('yourTurn')),
      h('div', { class: 'card' },
        h('p', { class: 'small muted', style: 'margin-top:0' }, turn.mode === 'voice' ? t('whatYouSaid') : t('whatYouWrote')),
        transcriptBox, facts, status, hint,
      ),
      showBtn,
    );

    spotsP.then(res => {
      if (!res) { status.hidden = true; return; } // repérage indisponible : on attend l'analyse complète
      const spots = res.spots || [];
      if (!spots.length) {
        status.textContent = t('noSpots');
        return;
      }
      status.textContent = t('yourTurnHelp');
      transcriptBox.replaceChildren(marked(turn.text, spots, (item, el) => {
        hint.hidden = false;
        hint.textContent = `“${item.quote}” : ${item.hint}`;
        transcriptBox.querySelectorAll('.mark').forEach(x => x.classList.toggle('active', x === el));
      }));
    });

    showBtn.addEventListener('click', async () => {
      showBtn.disabled = true;
      showBtn.replaceChildren(h('span', { class: 'spinner small' }), t('analysing'));
      try {
        analysisP ??= api('POST', `/turns/${turn.id}/analysis`);
        corrections(turn, await analysisP);
      } catch (err) {
        analysisP = null; // « Réessayer » relance une nouvelle demande
        showBtn.disabled = false;
        showBtn.replaceChildren(t('retry'));
        hint.hidden = false;
        hint.className = 'notice bad';
        hint.textContent = errorText(err);
      }
    });
  }

  function correctionCard(c) {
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

  function corrections(turn, a) {
    stopSpeaking();
    const parts = [h('h2', {}, t('corrections'))];
    if (a.economy) parts.push(h('p', { class: 'notice warn small' }, t('economyNotice')));
    else if (a.budget_warning) parts.push(h('p', { class: 'notice warn small' }, t('budgetWarning')));
    if (a.corrections.length) parts.push(...a.corrections.map(correctionCard));
    else parts.push(h('div', { class: 'card' }, h('p', {}, t('noCorrections'))));

    parts.push(
      h('h2', {}, t('naturalVersion')),
      h('div', { class: 'card' }, h('p', { class: 'transcript' }, a.natural_version), speakButtons(a.natural_version)),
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
    parts.push(
      h('div', { class: 'stack', style: 'margin-top:12px' },
        h('button', { class: 'btn primary block', type: 'button', onclick: () => topicScreen() }, icon('redo'), t('sayItBetter')),
        h('button', { class: 'btn block', type: 'button', onclick: e => busy(e.currentTarget, end) }, t('finish')),
      ),
    );
    show(...parts);
    if (state.settings?.auto_read) speak(a.natural_version);
    if (a.corrections[0]) readExpl(a.corrections[0].explanation);
  }

  // ------------------------------------------------------------ Fin
  async function end() {
    stopSpeaking();
    let sum;
    try {
      sum = await api('POST', `/sessions/${session.id}/end`);
    } catch (err) {
      const msg = h('div');
      showError(msg, err);
      body.prepend(msg);
      return;
    }
    const stat = (value, label) => h('div', { class: 'stat' }, h('strong', {}, value ?? '–'), h('span', { class: 'small muted' }, label));
    const attempts = sum.attempts.length > 1
      ? h('div', { class: 'card' },
          h('h3', { style: 'margin-top:0' }, t('attempts')),
          h('ul', {}, sum.attempts.map(x => h('li', {}, fill(t('attemptLine'), { n: x.rank, errors: x.priority_errors, wpm: x.wpm ?? '–' })))))
      : null;
    show(
      h('h2', {}, t('summaryTitle')),
      h('div', { class: 'card stats' },
        stat(sum.minutes, t('minutes')),
        stat(sum.words, t('wordsLabel')),
        stat(sum.wpm, t('wpm')),
        stat(sum.cards_created, t('cardsCreated')),
      ),
      attempts,
      h('div', { class: 'stack' },
        h('button', { class: 'btn primary block', type: 'button', onclick: () => navigate('review') }, t('reviewCards')),
        h('button', { class: 'btn block', type: 'button', onclick: () => navigate('today') }, t('backHome')),
      ),
    );
  }

  load();
}
