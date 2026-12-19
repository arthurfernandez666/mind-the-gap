// Écran de connexion : passkey, e-mail + mot de passe, mot de passe oublié, adresse du serveur.

import { publicApi, saveSession, serverUrl, setServerUrl } from '../api.js';
import { loadMe, render } from '../app.js';
import { t } from '../i18n.js';
import { getPasskey, passkeysSupported } from '../passkey.js';
import { busy, h, showError } from '../ui.js';

export function renderLogin(root) {
  const errors = h('div');

  // Serveur injoignable : montrer l'adresse utilisée et proposer de la corriger.
  function showError2(container, err) {
    showError(container, err);
    if (err?.code === 'server_unreachable') {
      container.append(h('p', { class: 'small muted' }, `${t('serverTried')} ${serverUrl()}`));
      serverForm.classList.remove('hidden');
      server.focus();
    }
  }

  async function afterLogin(data) {
    saveSession(data);
    await loadMe();
    location.hash = '#/today';
    render();
  }

  const passkeyBtn = passkeysSupported()
    ? h('button', {
        class: 'btn primary block',
        type: 'button',
        onclick: e =>
          busy(e.currentTarget, async () => {
            errors.replaceChildren();
            try {
              const { challenge_id, options } = await publicApi('POST', '/auth/passkey/login/options');
              const credential = await getPasskey(options);
              await afterLogin(await publicApi('POST', '/auth/passkey/login/verify', { challenge_id, credential }));
            } catch (err) {
              if (err?.name === 'NotAllowedError' || err?.name === 'AbortError') return; // annulé par l'utilisateur
              showError2(errors, err);
            }
          }),
      }, t('signInPasskey'))
    : null;

  const email = h('input', { type: 'email', id: 'email', name: 'username', autocomplete: 'username webauthn', required: true });
  const password = h('input', { type: 'password', id: 'password', name: 'password', autocomplete: 'current-password', required: true });
  const submit = h('button', { class: 'btn block', type: 'submit' }, t('signIn'));
  const form = h('form', {
    onsubmit: e => {
      e.preventDefault();
      busy(submit, async () => {
        errors.replaceChildren();
        try {
          await afterLogin(await publicApi('POST', '/auth/login', { email: email.value, password: password.value }));
        } catch (err) {
          showError2(errors, err);
        }
      });
    },
  },
    h('label', { for: 'email' }, t('email')), email,
    h('label', { for: 'password' }, t('password')), password,
    h('div', { style: 'margin-top:16px' }, submit),
  );

  // Mot de passe oublié
  const forgotEmail = h('input', { type: 'email', id: 'forgot-email', autocomplete: 'username', required: true });
  const forgotMsg = h('div');
  const forgotBtn = h('button', { class: 'btn block', type: 'submit' }, t('sendLink'));
  const forgot = h('form', {
    class: 'card hidden',
    onsubmit: e => {
      e.preventDefault();
      busy(forgotBtn, async () => {
        try {
          await publicApi('POST', '/auth/reset/request', { email: forgotEmail.value });
          forgotMsg.replaceChildren(h('p', { class: 'notice ok' }, t('resetSent')));
        } catch (err) {
          showError2(forgotMsg, err);
        }
      });
    },
  }, h('label', { for: 'forgot-email' }, t('email')), forgotEmail, h('div', { style: 'margin-top:12px' }, forgotBtn), forgotMsg);

  // Adresse du serveur (utile au premier lancement ou si elle change)
  const server = h('input', { type: 'url', id: 'server', value: serverUrl(), inputmode: 'url', autocomplete: 'off' });
  // Adresse par défaut (localhost) alors que l'appli est ouverte ailleurs : elle n'a jamais été donnée sur cet appareil.
  const unset = /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(serverUrl()) && !['localhost', '127.0.0.1'].includes(location.hostname);
  const serverForm = h('form', {
    class: unset ? 'card' : 'card hidden',
    onsubmit: e => {
      e.preventDefault();
      setServerUrl(server.value);
      location.reload();
    },
  },
    h('label', { for: 'server' }, t('serverAddress')), server,
    unset ? h('p', { class: 'notice warn' }, t('serverUnset')) : null,
    h('p', { class: 'small muted' }, t('serverHelp')),
    h('button', { class: 'btn small', type: 'submit' }, t('save')),
  );

  root.append(
    h('div', { class: 'hero-brand' },
      h('img', { src: 'icons/icon.svg', width: 84, height: 84, alt: '' }),
      h('h1', {}, t('appName')),
      h('p', { class: 'muted' }, t('tagline')),
    ),
    h('div', { class: 'edge', 'aria-hidden': 'true' }),
    errors,
    passkeyBtn,
    passkeyBtn ? h('p', { class: 'center muted small' }, t('or')) : null,
    form,
    h('p', { class: 'center' },
      h('a', { href: '#', onclick: e => { e.preventDefault(); forgot.classList.toggle('hidden'); forgotEmail.value ||= email.value; } }, t('forgot')),
    ),
    forgot,
    h('p', { class: 'center small' },
      h('a', { href: '#', class: 'muted', onclick: e => { e.preventDefault(); serverForm.classList.toggle('hidden'); } }, t('serverAddress')),
    ),
    serverForm,
  );
}
