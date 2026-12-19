// Réglages : langue, voix et vitesse, accent, thèmes, statistiques, passkeys, serveur, données.

import { api, logout, serverUrl, setServerUrl } from '../api.js';
import { applySettings, navigate, render, state } from '../app.js';
import { setLang, t } from '../i18n.js';
import { createPasskey, deviceName, passkeysSupported } from '../passkey.js';
import { busy, errorText, h, icon, showError, toast } from '../ui.js';
import { THEMES, choice } from './welcome.js';
import { speak as say } from '../voice.js';

const SAMPLE = 'Mind the gap between the train and the platform.';

async function patch(changes, errors) {
  try {
    applySettings(await api('PATCH', '/me/settings', changes));
    toast(t('saved'));
  } catch (err) {
    showError(errors, err);
  }
}

function speak(rate) {
  say(SAMPLE, { rate });
}

function rateSlider(id, label, value, onchange) {
  const out = h('output', { for: id }, `${value.toFixed(1)}×`);
  let timer;
  const input = h('input', {
    type: 'range', id, min: '0.5', max: '2', step: '0.1', value: String(value),
    oninput: () => { out.textContent = `${Number(input.value).toFixed(1)}×`; },
    onchange: () => { clearTimeout(timer); timer = setTimeout(() => onchange(Number(input.value)), 150); },
  });
  return h('div', {},
    h('label', { for: id }, label),
    h('div', { class: 'slider-row' },
      input, out,
      h('button', { class: 'icon-btn', type: 'button', 'aria-label': `${label}: test`, onclick: () => speak(Number(input.value)) }, icon('play')),
    ),
  );
}

function toggle(id, label, checked, onchange) {
  return h('div', { class: 'switch-row' },
    h('label', { for: id, style: 'margin:0;font-weight:400' }, label),
    h('input', { type: 'checkbox', id, checked, onchange: e => onchange(e.currentTarget.checked) }),
  );
}

// Durée du blanc qui envoie la réponse en mode mains libres (1 à 4 s)
function silenceSlider(value, onchange) {
  const out = h('output', { for: 'silence' }, `${value.toFixed(1)} s`);
  let timer;
  const input = h('input', {
    type: 'range', id: 'silence', min: '1', max: '4', step: '0.5', value: String(value),
    oninput: () => { out.textContent = `${Number(input.value).toFixed(1)} s`; },
    onchange: () => { clearTimeout(timer); timer = setTimeout(() => onchange(Number(input.value)), 150); },
  });
  return h('div', {}, h('label', { for: 'silence' }, t('silenceSeconds')), h('div', { class: 'slider-row' }, input, out));
}

export function renderSettings(root) {
  const s = state.settings;
  const errors = h('div');
  const redraw = () => { root.replaceChildren(); renderSettings(root); };

  const langChoices = h('div', { class: 'choices' },
    choice(t('langEn'), t('langEnHelp'), s.explanation_lang === 'en', async () => { setLang('en'); await patch({ explanation_lang: 'en' }, errors); redraw(); }),
    choice(t('langFr'), t('langFrHelp'), s.explanation_lang === 'fr', async () => { setLang('fr'); await patch({ explanation_lang: 'fr' }, errors); redraw(); }),
  );

  const list = t('themesList');
  const themeChoices = h('div', { class: 'choices' },
    THEMES.map(key => choice(list[key][0], null, s.themes.includes(key), async () => {
      let themes = s.themes.includes(key) ? s.themes.filter(k => k !== key) : [...s.themes, key];
      if (!themes.length || themes.length > 3) return;
      await patch({ themes }, errors);
      redraw();
    })),
  );

  const silenceRow = silenceSlider(s.silence_seconds ?? 2, v => patch({ silence_seconds: v }, errors));
  silenceRow.hidden = !s.hands_free;

  // Passkeys
  const pkList = h('ul', { class: 'list' });
  const pkMsg = h('div');
  async function loadPasskeys() {
    try {
      const items = await api('GET', '/me/passkeys');
      pkList.replaceChildren(
        ...(items.length ? items.map(p => h('li', {},
          h('span', {}, p.name, h('br'), h('span', { class: 'muted small' }, new Date(p.created_at).toLocaleDateString())),
          h('button', { class: 'btn small danger', type: 'button', onclick: async () => { await api('DELETE', `/me/passkeys/${p.id}`); loadPasskeys(); } }, t('remove')),
        )) : [h('li', { class: 'muted' }, t('noPasskey'))]),
      );
    } catch (err) {
      showError(pkMsg, err);
    }
  }
  loadPasskeys();
  const addPk = passkeysSupported()
    ? h('button', {
        class: 'btn small', type: 'button',
        onclick: e => busy(e.currentTarget, async () => {
          try {
            const { challenge_id, options } = await api('POST', '/auth/passkey/register/options');
            const credential = await createPasskey(options);
            await api('POST', '/auth/passkey/register/verify', { challenge_id, credential, name: deviceName() });
            pkMsg.replaceChildren();
            loadPasskeys();
          } catch (err) {
            if (err?.name === 'NotAllowedError' || err?.name === 'AbortError') return;
            pkMsg.replaceChildren(h('p', { class: 'notice bad' }, errorText(err)));
          }
        }),
      }, t('addPasskey'))
    : h('p', { class: 'muted small' }, t('passkeyUnsupported'));

  const server = h('input', { type: 'url', id: 'server', value: serverUrl(), autocomplete: 'off' });

  root.append(
    h('div', { class: 'header' },
      h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('back'), onclick: () => navigate('today') }, icon('back')),
      h('h1', { style: 'flex:1' }, t('settings')),
    ),
    errors,

    h('h2', {}, t('settingsLang')), langChoices,

    h('h2', {}, t('settingsVoice')),
    h('div', { class: 'card' },
      toggle('auto-read', t('autoRead'), s.auto_read, v => patch({ auto_read: v }, errors)),
      toggle('read-expl', t('readExplanations'), s.read_explanations, v => patch({ read_explanations: v }, errors)),
      rateSlider('voice-rate', t('voiceRate'), s.voice_rate, v => patch({ voice_rate: v }, errors)),
      rateSlider('pron-rate', t('pronRate'), s.pronunciation_rate, v => patch({ pronunciation_rate: v }, errors)),
      h('label', { for: 'accent' }, t('accent')),
      h('select', { id: 'accent', onchange: e => patch({ accent: e.currentTarget.value }, errors) },
        h('option', { value: 'us', selected: s.accent === 'us' }, t('accentUs')),
        h('option', { value: 'uk', selected: s.accent === 'uk' }, t('accentUk')),
      ),
    ),

    h('h2', {}, t('settingsHandsFree')),
    h('div', { class: 'card' },
      toggle('hands-free', t('handsFree'), s.hands_free, v => {
        silenceRow.hidden = !v;
        patch({ hands_free: v }, errors);
      }),
      h('p', { class: 'small muted', style: 'margin:0' }, t('handsFreeHelp')),
      silenceRow,
    ),

    h('h2', {}, t('themes')), themeChoices,
    h('div', { class: 'card' },
      h('label', { for: 'formality', style: 'margin-top:0' }, t('formality')),
      h('select', { id: 'formality', onchange: e => patch({ formality: e.currentTarget.value }, errors) },
        h('option', { value: 'neutral', selected: s.formality === 'neutral' }, t('neutral')),
        h('option', { value: 'formal', selected: s.formality === 'formal' }, t('formal')),
      ),
      h('label', { for: 'length' }, t('sessionLength')),
      h('select', { id: 'length', onchange: e => patch({ session_minutes: Number(e.currentTarget.value) }, errors) },
        [5, 10, 15, 20, 30].map(m => h('option', { value: m, selected: s.session_minutes === m }, `${m} ${t('minutes')}`)),
      ),
      toggle('stats', t('stats'), s.stats_consent === true, v => patch({ stats_consent: v }, errors)),
      h('p', { class: 'muted small' }, t('q4Help')),
    ),

    h('h2', {}, t('passkeys')),
    h('div', { class: 'card' }, pkList, pkMsg, addPk),

    h('h2', {}, t('serverAddress')),
    h('form', { class: 'card', onsubmit: e => { e.preventDefault(); setServerUrl(server.value); toast(t('saved')); } },
      server, h('p', { class: 'muted small' }, t('serverHelp')), h('button', { class: 'btn small', type: 'submit' }, t('save')),
    ),

    h('h2', {}, t('myData')),
    h('div', { class: 'card stack' },
      h('button', {
        class: 'btn block', type: 'button',
        onclick: async () => {
          const data = await api('GET', '/me/export');
          const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
          h('a', { href: url, download: 'mind-the-gap-data.json' }).click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        },
      }, t('exportData')),
      state.user.role !== 'admin'
        ? h('button', {
            class: 'btn block danger', type: 'button',
            onclick: async () => {
              if (!confirm(t('deleteConfirm'))) return;
              await api('DELETE', '/me');
              await logout();
              state.user = null;
              render();
            },
          }, t('deleteAccount'))
        : null,
      h('button', { class: 'btn block', type: 'button', onclick: async () => { await logout(); state.user = null; render(); } }, t('signOut')),
    ),
  );
}
