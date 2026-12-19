// Séances d'exercices : Vocabulaire, Grammaire ciblée, Prononciation.
// Le serveur prépare les exercices (selon tes points faibles) et vérifie chaque réponse.

import { api } from '../api.js';
import { navigate, state } from '../app.js';
import { answerBox } from '../answer.js';
import { t } from '../i18n.js';
import { busy, h, icon, showError, stations } from '../ui.js';
import { speak, speakButtons, stopSpeaking } from '../voice.js';

const SENTENCE_ITEMS = 2;

function spinner(label) {
  return h('div', { class: 'card center', role: 'status' }, h('div', { class: 'spinner' }), h('p', { class: 'muted' }, label));
}

function verdict(result) {
  const key = { correct: 'resultCorrect', partial: 'resultPartial', wrong: 'resultWrong' }[result] || 'resultWrong';
  const tone = { correct: 'ok', partial: 'warn', wrong: 'bad' }[result] || 'bad';
  return h('p', { class: `notice ${tone}`, role: 'status' }, t(key));
}

// Mot avec la syllabe accentuée en gras majuscules : of-FICE
function stressed(word) {
  if (!word.syllables || word.syllables.length < 2) return null;
  return h('span', { class: 'stress' }, word.syllables.flatMap((s, i) => [
    i ? h('span', { class: 'muted' }, '·') : null,
    i === word.stressed ? h('strong', {}, s.toUpperCase()) : s,
  ]));
}

function coloredWords(words) {
  return h('p', { class: 'transcript' }, words.flatMap(w => [h('span', { class: `w-${w.status}` }, w.w), ' ']));
}

export function renderExercise(kind) {
  return root => run(root, kind);
}

function run(root, kind) {
  // Séance déjà préparée ailleurs (exercices d'un cours sur mesure)
  let pending = kind === 'grammar' && state.pendingSession?.kind === 'grammar' ? state.pendingSession : null;
  const returnTo = pending ? state.returnTo : null;
  state.pendingSession = null;
  state.returnTo = null;
  let session = null;
  let box = null;
  let stats = { correct: 0, total: 0 };
  const explLang = () => state.settings?.explanation_lang || 'en';
  const readExpl = text => { if (state.settings?.read_explanations && text) speak(text, { lang: explLang() }); };

  const progress = h('span', { class: 'pill line', hidden: true });
  const head = h('div', { class: 'header' },
    h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('quit'), onclick: quit }, icon('close')),
    h('h1', { style: 'flex:1;font-size:1.2rem' }, pending ? pending.topic.title : t('sessionTypes')[kind][0]),
    progress,
  );
  const body = h('div');
  const line = h('div');
  root.append(head, line, body);

  function quit() {
    stopSpeaking();
    box?.cancel();
    navigate(returnTo || 'sessions');
  }

  function show(...nodes) {
    box?.cancel();
    body.replaceChildren(...nodes.filter(Boolean));
    window.scrollTo(0, 0);
  }

  // Progression : petit compteur dans l'en-tête et ligne de stations sous l'en-tête (line, plus haut)
  function step(n, total) {
    progress.textContent = total ? `${n}/${total}` : '';
    progress.hidden = !total;
    line.replaceChildren(total ? stations(n, total, `${n}/${total}`) : '');
  }

  // Envoie une réponse (voix ou texte) ; affiche l'attente et les erreurs.
  async function send(stepName, index, answer, durationMs, extra = {}) {
    show(spinner(t('checking')));
    if (answer.audio) {
      const form = new FormData();
      form.append('step', stepName);
      form.append('index', String(index));
      form.append('duration_ms', String(durationMs));
      form.append('audio', answer.audio, `answer${answer.ext}`);
      return api('POST', `/sessions/${session.id}/answers/audio`, form);
    }
    return api('POST', `/sessions/${session.id}/answers`, { step: stepName, index, text: answer.text, duration_ms: durationMs, ...extra });
  }

  // Affiche une erreur avec « Réessayer » qui rejoue l'écran de l'exercice.
  function failed(err, again) {
    const msg = h('div');
    showError(msg, err);
    show(msg, h('button', { class: 'btn block', type: 'button', onclick: again }, t('retry')));
  }

  function nextButton(onclick, label = t('next')) {
    const b = h('button', { class: 'btn primary block', type: 'button', onclick }, label);
    setTimeout(() => b.focus(), 50);
    return b;
  }

  function count(result) {
    stats.total += 1;
    if (result === 'correct') stats.correct += 1;
  }

  // ------------------------------------------------------------ Démarrage
  async function load() {
    show(spinner(t('preparing')));
    try {
      session = pending || await api('POST', '/sessions', { kind });
      pending = null;
    } catch (err) {
      failed(err, load);
      return;
    }
    if (kind === 'vocabulary') vocab(0);
    else if (kind === 'grammar') grammarIntro();
    else pair(0);
  }

  // ------------------------------------------------------------ Vocabulaire
  function vocab(i) {
    const items = session.topic.items;
    if (i >= items.length) return vocabSentence(0);
    step(i + 1, items.length + SENTENCE_ITEMS);
    const item = items[i];
    box = answerBox({ onSubmit: (a, ms) => vocabAnswer(i, a, ms) });
    show(
      h('div', { class: 'card' },
        h('p', { class: 'small muted' }, t('vocabPrompt')),
        h('h2', { style: 'margin:.4rem 0' }, item.cue),
      ),
      box.el,
      h('p', { class: 'center' }, h('button', { class: 'linkish small', type: 'button', onclick: () => vocabAnswer(i, { text: '?' }, null) }, t('dontKnow'))),
    );
  }

  async function vocabAnswer(i, answer, ms) {
    let r;
    try {
      r = await send('recall', i, answer, ms);
    } catch (err) {
      failed(err, () => vocab(i));
      return;
    }
    count(r.result);
    show(
      verdict(r.result),
      answer.audio && r.heard ? h('p', { class: 'small muted' }, `${t('heard')} « ${r.heard} »`) : null,
      h('div', { class: 'card' },
        h('div', { class: 'row', style: 'justify-content:space-between' }, h('h2', { style: 'margin:0' }, r.expected), speakButtons(r.expected)),
        r.example ? h('div', { class: 'row', style: 'justify-content:space-between;margin-top:.5rem' }, h('p', { style: 'margin:0' }, r.example), speakButtons(r.example)) : null,
      ),
      r.result !== 'correct' ? h('p', { class: 'small muted' }, t('addedToCards')) : null,
      nextButton(() => vocab(i + 1)),
    );
    if (state.settings?.auto_read) speak(r.expected);
  }

  function vocabSentence(n) {
    const items = session.topic.items;
    if (n >= Math.min(SENTENCE_ITEMS, items.length)) return finish();
    step(items.length + n + 1, items.length + SENTENCE_ITEMS);
    const index = n;
    const item = items[index];
    box = answerBox({ onSubmit: (a, ms) => sentenceAnswer(n, index, a, ms) });
    show(
      h('div', { class: 'card' },
        h('p', { class: 'small muted' }, t('useInSentence')),
        h('div', { class: 'row', style: 'justify-content:space-between' }, h('h2', { style: 'margin:.4rem 0' }, item.answer), speakButtons(item.answer)),
      ),
      box.el,
    );
  }

  async function sentenceAnswer(n, index, answer, ms) {
    let r;
    try {
      r = await send('sentence', index, answer, ms);
    } catch (err) {
      failed(err, () => vocabSentence(n));
      return;
    }
    count(r.result);
    show(
      verdict(r.result),
      h('div', { class: 'card' },
        h('p', { class: 'small muted' }, t('youSaid')), h('p', {}, r.heard),
        r.result !== 'correct' ? [h('p', { class: 'small muted' }, t('better')),
          h('div', { class: 'row', style: 'justify-content:space-between' }, h('p', { style: 'margin:0' }, h('strong', {}, r.corrected)), speakButtons(r.corrected))] : null,
        r.feedback ? h('p', { class: 'small', style: 'margin-top:.5rem' }, r.feedback) : null,
      ),
      nextButton(() => vocabSentence(n + 1)),
    );
    readExpl(r.feedback);
  }

  // ------------------------------------------------------------ Grammaire
  function grammarIntro() {
    const g = session.topic;
    step(0, 0);
    show(
      h('div', { class: 'card' },
        h('h2', { style: 'margin:0 0 .4rem' }, g.title),
        h('p', { style: 'white-space:pre-line' }, g.rule),
        h('div', { class: 'row', style: 'justify-content:space-between' }, h('p', { style: 'margin:0' }, h('em', {}, g.example)), speakButtons(g.example)),
      ),
      nextButton(() => grammar(0), t('startDrill')),
    );
    readExpl(g.rule);
  }

  function grammar(i) {
    const items = session.topic.items;
    if (i >= items.length) return finish();
    step(i + 1, items.length);
    const item = items[i];
    box = answerBox({ onSubmit: (a, ms) => grammarAnswer(i, a, ms) });
    show(
      h('div', { class: 'card' },
        h('p', { class: 'small muted' }, t(`gram_${item.type}`)),
        h('h2', { style: 'margin:.4rem 0;font-size:1.15rem' }, item.prompt),
      ),
      box.el,
    );
  }

  async function grammarAnswer(i, answer, ms) {
    let r;
    try {
      r = await send('item', i, answer, ms);
    } catch (err) {
      failed(err, () => grammar(i));
      return;
    }
    count(r.result);
    const model = r.result === 'correct' ? r.heard : (r.corrected || r.expected?.[0] || '');
    show(
      verdict(r.result),
      h('div', { class: 'card' },
        answer.audio ? [h('p', { class: 'small muted' }, t('youSaid')), h('p', {}, r.heard)] : null,
        model && r.result !== 'correct' ? [h('p', { class: 'small muted' }, t('better')),
          h('div', { class: 'row', style: 'justify-content:space-between' }, h('p', { style: 'margin:0' }, h('strong', {}, model)), speakButtons(model))] : null,
        r.feedback ? h('p', { class: 'small', style: 'margin-top:.5rem' }, r.feedback) : null,
      ),
      nextButton(() => grammar(i + 1)),
    );
    readExpl(r.feedback);
  }

  // ------------------------------------------------------------ Prononciation
  const pronTotal = () => session.topic.pairs.length + session.topic.words.length + session.topic.sentences.length;
  const pronRate = () => state.settings?.pronunciation_rate ?? 1;

  function pair(i) {
    const pairs = session.topic.pairs;
    if (i >= pairs.length) return word(0);
    step(i + 1, pronTotal());
    const p = pairs[i];
    const played = Math.random() < 0.5 ? p.a : p.b;
    const listen = () => speak(played, { rate: pronRate() });
    const choose = async (choice, btn) => {
      let r;
      try {
        r = await busy(btn, () => api('POST', `/sessions/${session.id}/answers`, { step: 'pair', index: i, text: choice, played }));
      } catch (err) {
        failed(err, () => pair(i));
        return;
      }
      count(r.result);
      show(
        verdict(r.result),
        h('div', { class: 'card' },
          h('p', { class: 'small muted' }, `${t('itWas')} « ${r.expected} » · ${p.focus}`),
          h('div', { class: 'row', style: 'justify-content:space-around' },
            h('div', { class: 'center' }, h('h2', {}, p.a), speakButtons(p.a, { pronunciation: true })),
            h('div', { class: 'center' }, h('h2', {}, p.b), speakButtons(p.b, { pronunciation: true })),
          ),
        ),
        nextButton(() => pair(i + 1)),
      );
    };
    show(
      h('div', { class: 'card center' },
        h('p', { class: 'small muted' }, `${t('pairPrompt')} · ${p.focus}`),
        h('button', { class: 'mic', type: 'button', 'aria-label': t('listen'), onclick: listen }, icon('play')),
        h('p', { class: 'small muted' }, t('pairReplay')),
      ),
      h('div', { class: 'row', style: 'gap:12px' },
        [p.a, p.b].map(w => h('button', { class: 'btn block', style: 'flex:1;font-size:1.3rem', type: 'button', onclick: e => choose(w, e.currentTarget) }, w)),
      ),
    );
    setTimeout(listen, 300);
  }

  function word(i) {
    const words = session.topic.words;
    if (i >= words.length) return sentence(0);
    step(session.topic.pairs.length + i + 1, pronTotal());
    const w = words[i];
    box = answerBox({ voiceOnly: true, onSubmit: (a, ms) => spoken('word', i, a, ms, () => word(i), () => word(i + 1), w.word) });
    show(
      h('div', { class: 'card center' },
        h('p', { class: 'small muted' }, t('sayWord')),
        h('h2', { style: 'margin:.3rem 0' }, w.word),
        stressed(w) ? h('p', { style: 'font-size:1.2rem;margin:.2rem 0' }, stressed(w)) : null,
        speakButtons(w.word, { pronunciation: true }),
        h('p', { class: 'small', style: 'margin-top:.5rem' }, w.tip),
      ),
      box.el,
      skipButton(() => word(i + 1)),
    );
  }

  function sentence(i) {
    const sentences = session.topic.sentences;
    if (i >= sentences.length) return finish();
    step(session.topic.pairs.length + session.topic.words.length + i + 1, pronTotal());
    const text = sentences[i];
    box = answerBox({ voiceOnly: true, onSubmit: (a, ms) => spoken('sentence', i, a, ms, () => sentence(i), () => sentence(i + 1), text) });
    show(
      h('div', { class: 'card' },
        h('p', { class: 'small muted' }, t('shadowPrompt')),
        h('div', { class: 'row', style: 'justify-content:space-between' }, h('h2', { style: 'margin:.3rem 0;font-size:1.15rem' }, text), speakButtons(text, { pronunciation: true })),
      ),
      box.el,
      skipButton(() => sentence(i + 1)),
    );
    setTimeout(() => speak(text, { rate: pronRate() }), 300);
  }

  function skipButton(onclick) {
    return h('p', { class: 'center' }, h('button', { class: 'linkish small', type: 'button', onclick }, t('skip')));
  }

  async function spoken(stepName, i, answer, ms, again, next, model) {
    let r;
    try {
      r = await send(stepName, i, answer, ms);
    } catch (err) {
      failed(err, again);
      return;
    }
    count(r.result);
    show(
      verdict(r.result),
      h('div', { class: 'card' },
        h('p', { class: 'small muted' }, `${t('recognized')} ${Math.round((r.score || 0) * 100)} %`),
        coloredWords(r.words || []),
        h('p', { class: 'small muted' }, t('pronLegend')),
        h('div', { class: 'row', style: 'justify-content:space-between' }, h('span', { class: 'small muted' }, t('model')), speakButtons(model, { pronunciation: true })),
      ),
      h('button', { class: 'btn block', type: 'button', onclick: again }, icon('redo'), t('tryAgain')),
      nextButton(next),
    );
  }

  // ------------------------------------------------------------ Fin
  async function finish() {
    step(0, 0);
    show(spinner(t('finishing')));
    let s = null;
    try {
      s = await api('POST', `/sessions/${session.id}/end`);
    } catch { /* le bilan local suffit */ }
    show(
      h('div', { class: 'card center' },
        h('h2', {}, t('sessionDone')),
        h('div', { class: 'stats' },
          h('div', {}, h('strong', {}, `${stats.correct}/${stats.total}`), h('span', { class: 'small muted' }, t('rightAnswers'))),
          s ? h('div', {}, h('strong', {}, String(s.cards_created)), h('span', { class: 'small muted' }, t('cardsCreated'))) : null,
        ),
      ),
      returnTo
        ? h('button', { class: 'btn primary block', type: 'button', onclick: () => navigate(returnTo) }, t('backToLessons'))
        : h('button', { class: 'btn primary block', type: 'button', onclick: () => { stats = { correct: 0, total: 0 }; load(); } }, t('anotherSet')),
      h('button', { class: 'btn block', type: 'button', onclick: () => navigate('review') }, t('reviewCards')),
      h('button', { class: 'btn block', type: 'button', onclick: () => navigate('today') }, t('backHome')),
    );
  }

  load();
}
