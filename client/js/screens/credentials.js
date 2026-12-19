// Lien d'invitation ou de réinitialisation : affiche le mot de passe généré (une seule fois),
// le fait enregistrer par le navigateur, puis propose Face ID / Touch ID.

import { api, publicApi, saveSession } from '../api.js';
import { loadMe, render } from '../app.js';
import { t } from '../i18n.js';
import { createPasskey, deviceName, passkeysSupported } from '../passkey.js';
import { busy, copyText, errorText, h } from '../ui.js';

export function renderCredentials(root, kind, token) {
  const path = kind === 'invite' ? '/auth/invite/accept' : '/auth/reset/confirm';
  root.append(h('p', { class: 'muted center', style: 'margin-top:40px' }, '…'));
  publicApi('POST', path, { token })
    .then(async data => {
      saveSession(data);
      await loadMe();
      showPassword(root, kind, data);
    })
    .catch(err => {
      root.replaceChildren(
        h('h1', {}, t('appName')),
        h('p', { class: 'notice bad', role: 'alert' }, errorText(err) || t('invalidLink')),
        h('a', { class: 'btn', href: '#/today', onclick: () => setTimeout(render) }, t('signIn')),
      );
    });
}

function showPassword(root, kind, data) {
  const pwdText = h('div', { class: 'secret', 'aria-label': t('password') }, data.password);
  const copyBtn = h('button', { class: 'btn small', type: 'button', onclick: e => copyText(data.password, e.currentTarget) }, t('copy'));
  // Formulaire réel : c'est sa soumission qui déclenche la proposition d'enregistrement du navigateur
  const form = h('form', {
    method: 'post',
    action: '#',
    onsubmit: async e => {
      e.preventDefault();
      if (window.PasswordCredential) {
        try {
          await navigator.credentials.store(new window.PasswordCredential({ id: data.user.email, password: data.password, name: data.user.first_name || data.user.email }));
        } catch { /* refusé ou indisponible */ }
      }
      offerPasskey(root);
    },
  },
    h('input', { type: 'email', name: 'username', autocomplete: 'username', value: data.user.email, readonly: true, class: 'visually-hidden', tabindex: '-1' }),
    h('input', { type: 'password', name: 'password', autocomplete: 'new-password', value: data.password, readonly: true, class: 'visually-hidden', tabindex: '-1' }),
    h('button', { class: 'btn primary block', type: 'submit' }, t('continue')),
  );
  root.replaceChildren(
    h('h1', {}, kind === 'invite' ? t('welcomeTitle') : t('resetTitle')),
    h('p', {}, t('passwordIntro')),
    h('p', { class: 'muted small' }, data.user.email),
    pwdText,
    h('div', { class: 'row', style: 'justify-content:center;margin:10px 0' }, copyBtn),
    h('p', { class: 'muted small' }, t('passwordNote')),
    form,
  );
}

function offerPasskey(root) {
  if (!passkeysSupported()) {
    finish();
    return;
  }
  const msg = h('div');
  const enable = h('button', {
    class: 'btn primary block',
    type: 'button',
    onclick: e =>
      busy(e.currentTarget, async () => {
        try {
          const { challenge_id, options } = await api('POST', '/auth/passkey/register/options');
          const credential = await createPasskey(options);
          await api('POST', '/auth/passkey/register/verify', { challenge_id, credential, name: deviceName() });
          msg.replaceChildren(h('p', { class: 'notice ok' }, t('passkeyDone')));
          setTimeout(finish, 1200);
        } catch (err) {
          const cancelled = err?.name === 'NotAllowedError' || err?.name === 'AbortError';
          msg.replaceChildren(h('p', { class: `notice ${cancelled ? 'warn' : 'bad'}` }, cancelled ? t('passkeyCancelled') : errorText(err)));
        }
      }),
  }, t('passkeyEnable'));
  root.replaceChildren(
    h('h1', {}, t('passkeyTitle')),
    h('p', {}, t('passkeyIntro')),
    msg,
    h('div', { class: 'stack', style: 'margin-top:20px' }, enable, h('button', { class: 'btn block', type: 'button', onclick: finish }, t('later'))),
  );
}

function finish() {
  location.hash = '#/today';
  render();
}
