// Onglet Cours : cours sur mesure tirés des erreurs réellement faites.
// La liste est proposée à la demande (« Générer mes cours ») ; chaque cours est rédigé quand on l'ouvre.

import { api } from '../api.js';
import { navigate, state } from '../app.js';
import { fill } from '../feedback.js';
import { t } from '../i18n.js';
import { busy, h, icon, showError } from '../ui.js';
import { speakButtons, stopSpeaking } from '../voice.js';

function spinner(label, help = '') {
  return h('div', { class: 'card center', role: 'status' }, h('div', { class: 'spinner' }), h('p', { class: 'muted' }, label),
    help ? h('p', { class: 'small muted' }, help) : null);
}

function header(title, back = null) {
  return h('div', {},
    h('div', { class: 'header' },
      back ? h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('backToLessons'), onclick: back }, icon('back')) : null,
      h('h1', { style: back ? 'flex:1;font-size:1.3rem' : 'flex:1' }, title),
    ),
    back ? null : h('div', { class: 'edge', 'aria-hidden': 'true' }),
  );
}

function statusPill(l) {
  const tone = { proposed: 'line', ready: 'warn', done: 'ok' }[l.status] || '';
  return h('span', { class: `pill ${tone}` }, t('lessonStatus')[l.status] || l.status);
}

// ------------------------------------------------------------ Liste
export function renderLessons(root) {
  const body = h('div');
  root.append(header(t('lessonsTitle')), body);

  function show(...nodes) { body.replaceChildren(...nodes.filter(Boolean)); }

  function lessonCard(l) {
    const ex = l.examples?.[0];
    return h('button', { class: 'card line-card tappable lesson-card', 'data-line': 'lesson', type: 'button', onclick: () => navigate(`lesson/${l.id}`) },
      h('div', { class: 'row', style: 'justify-content:space-between' },
        h('span', { class: 'label', style: 'margin:0' }, fill(t('priorityN'), { n: l.rank })), statusPill(l)),
      h('h3', { style: 'margin:.3rem 0' }, l.title),
      h('p', { class: 'small', style: 'margin:0' }, l.pattern),
      ex ? h('p', { class: 'small', style: 'margin:.4rem 0 0' }, h('span', { class: 'wrong-inline' }, ex.original), ' → ', h('strong', {}, ex.corrected)) : null,
      l.status === 'done' && l.score != null ? h('p', { class: 'small muted', style: 'margin:.4rem 0 0' },
        fill(t('lessonScore'), { pct: Math.round(l.score * 100) }),
        l.errors_since != null ? ` · ${fill(t('errorsSince'), { n: l.errors_since })}` : '') : null,
    );
  }

  async function propose(button) {
    show(spinner(t('lessonsWaiting'), t('lessonsWaitingHelp')));
    try {
      draw(await api('POST', '/lessons/propose'));
    } catch (err) {
      const m = h('div');
      showError(m, err);
      show(m, h('button', { class: 'btn block', type: 'button', onclick: load }, t('retry')));
    }
  }

  function draw(o) {
    const intro = h('p', { class: 'muted' }, t('lessonsIntro'));
    const tracked = h('p', { class: 'small muted' }, fill(t('errorsTracked'), { n: o.errors }));
    if (!o.can_propose) {
      return show(intro, h('div', { class: 'notice' }, fill(t('notEnoughErrors'), { min: o.min_errors, n: o.errors })),
        h('button', { class: 'btn primary block', type: 'button', onclick: () => navigate('chat') }, icon('talk'), t('sessionTypes').chat[0]));
    }
    const action = h('button', { class: `btn ${o.lessons.length ? '' : 'primary'} block`, type: 'button', onclick: e => propose(e.currentTarget) },
      icon('school'), o.lessons.length ? t('refreshLessons') : t('generateLessons'));
    show(intro, tracked, ...o.lessons.map(lessonCard), action);
  }

  async function load() {
    show(spinner(t('loading')));
    try {
      draw(await api('GET', '/lessons'));
    } catch (err) {
      const m = h('div');
      showError(m, err);
      show(m, h('button', { class: 'btn block', type: 'button', onclick: load }, t('retry')));
    }
  }
  load();
}

// ------------------------------------------------------------ Un cours
export function renderLesson(root) {
  const id = (location.hash.match(/^#\/lesson\/([\w-]+)/) || [])[1];
  const body = h('div');
  const back = () => { stopSpeaking(); navigate('lessons'); };
  root.append(header(t('tabLessons'), back), body);

  function show(...nodes) { body.replaceChildren(...nodes.filter(Boolean)); window.scrollTo(0, 0); }

  function failed(err, again) {
    const m = h('div');
    showError(m, err);
    show(m, h('button', { class: 'btn block', type: 'button', onclick: again }, t('retry')),
      h('button', { class: 'btn block', type: 'button', onclick: back }, t('backToLessons')));
  }

  async function load() {
    if (!id) return back();
    show(spinner(t('loading')));
    let l;
    try {
      l = await api('GET', `/lessons/${id}`);
    } catch (err) {
      return failed(err, load);
    }
    if (l.content && Object.keys(l.content).length) return draw(l);
    show(h('h2', {}, l.title), h('p', { class: 'muted' }, l.pattern), spinner(t('lessonWriting'), t('lessonsWaitingHelp')));
    try {
      draw(await api('POST', `/lessons/${id}/generate`));
    } catch (err) {
      failed(err, load);
    }
  }

  function draw(l) {
    const c = l.content;
    const parts = [
      h('div', { class: 'lesson-hero', 'data-line': 'lesson' },
        h('div', { class: 'row', style: 'justify-content:space-between' }, h('span', { class: 'label', style: 'margin:0' }, l.skills.map(s => s.label).join(' · ')), statusPill(l)),
        h('h2', { style: 'margin:.3rem 0' }, l.title),
        h('p', { style: 'margin:0' }, c.summary),
      ),
      h('p', { class: 'label' }, t('whyItHappens')),
      h('div', { class: 'card' }, h('p', { style: 'margin:0' }, c.why_it_happens)),
      ...c.sections.flatMap((s, i) => [
        h('p', { class: 'label' }, `${i + 1}. ${s.heading.replace(/^\s*\d+\s*[.)]\s*/, '')}`),
        h('div', { class: 'card' },
          h('p', { style: 'margin-top:0;white-space:pre-line' }, s.text),
          h('ul', { class: 'lesson-examples' }, s.examples.map(e => h('li', {},
            h('div', { class: 'row', style: 'justify-content:space-between;flex-wrap:nowrap' }, h('strong', {}, e.en), speakButtons(e.en)),
            e.note ? h('span', { class: 'small muted' }, e.note) : null))),
        ),
      ]),
    ];
    if (c.your_mistakes?.length) {
      parts.push(h('p', { class: 'label' }, t('yourMistakes')),
        ...c.your_mistakes.map(m => h('div', { class: 'card correction' },
          h('p', { class: 'wrong' }, m.original),
          h('p', { class: 'right' }, m.corrected, speakButtons(m.corrected)),
          h('p', { class: 'small', style: 'margin-bottom:0' }, m.why))));
    }
    if (c.tips?.length) {
      parts.push(h('p', { class: 'label' }, t('tipsTitle')),
        h('div', { class: 'card' }, h('ul', { class: 'points' }, c.tips.map(tip => h('li', { class: 'yes' }, h('span', { 'aria-hidden': 'true' }, '★ '), tip)))));
    }
    if (l.status === 'done' && l.score != null) {
      parts.push(h('p', { class: 'notice ok' }, fill(t('lessonScore'), { pct: Math.round(l.score * 100) }),
        l.errors_since != null ? ` · ${fill(t('errorsSince'), { n: l.errors_since })}` : ''));
    }
    parts.push(h('button', {
      class: 'btn primary block', type: 'button', style: 'margin-top:12px',
      onclick: e => busy(e.currentTarget, async () => {
        try {
          state.pendingSession = await api('POST', `/lessons/${l.id}/practice`);
          state.returnTo = `lesson/${l.id}`;
          navigate('grammar');
        } catch (err) { failed(err, () => draw(l)); }
      }),
    }, icon('school'), l.status === 'done' ? t('practiceAgain') : fill(t('practiceN'), { n: l.exercises })));
    show(...parts);
  }

  load();
}
