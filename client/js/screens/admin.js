// Écran admin : créer des comptes, renvoyer une invitation, réinitialiser, désactiver, supprimer.

import { api } from '../api.js';
import { navigate, state } from '../app.js';
import { t } from '../i18n.js';
import { busy, copyText, h, icon, showError } from '../ui.js';

const STATUS = { invited: ['statusInvited', 'warn'], active: ['statusActive', 'ok'], disabled: ['statusDisabled', 'bad'] };

function linkBox(title, link) {
  return h('div', { class: 'notice ok' },
    h('strong', {}, title), h('p', { class: 'small' }, t('inviteLinkHelp')),
    h('div', { class: 'secret', style: 'font-size:.8rem;text-align:left' }, link),
    h('button', { class: 'btn small', type: 'button', style: 'margin-top:8px', onclick: e => copyText(link, e.currentTarget) }, t('copy')),
  );
}

export function renderAdmin(root) {
  const msg = h('div');
  const list = h('ul', { class: 'list' });

  async function load() {
    try {
      const users = await api('GET', '/admin/users');
      list.replaceChildren(...users.map(userRow));
    } catch (err) {
      showError(msg, err);
    }
  }

  async function act(button, fn) {
    await busy(button, async () => {
      try {
        await fn();
        await load();
      } catch (err) {
        showError(msg, err);
      }
    });
  }

  function userRow(u) {
    const [label, tone] = STATUS[u.status];
    const self = u.id === state.user.id;
    const actions = h('div', { class: 'row' });
    if (u.status === 'invited') {
      actions.append(h('button', { class: 'btn small', type: 'button', onclick: e => act(e.currentTarget, async () => {
        const r = await api('POST', `/admin/users/${u.id}/invite`);
        msg.replaceChildren(linkBox(`${t('inviteLink')} · ${u.email}`, r.invite_link));
      }) }, t('reinvite')));
    }
    if (u.status === 'active') {
      actions.append(h('button', { class: 'btn small', type: 'button', onclick: e => act(e.currentTarget, async () => {
        const r = await api('POST', `/admin/users/${u.id}/reset`);
        msg.replaceChildren(linkBox(`${t('resetLink')} · ${u.email}`, r.reset_link));
      }) }, t('reset')));
    }
    if (!self) {
      actions.append(
        u.status === 'disabled'
          ? h('button', { class: 'btn small', type: 'button', onclick: e => act(e.currentTarget, () => api('POST', `/admin/users/${u.id}/enable`)) }, t('enable'))
          : h('button', { class: 'btn small', type: 'button', onclick: e => act(e.currentTarget, () => api('POST', `/admin/users/${u.id}/disable`)) }, t('disable')),
        h('button', { class: 'btn small danger', type: 'button', onclick: e => {
          if (confirm(`${t('deleteUserConfirm')}\n${u.email}`)) act(e.currentTarget, () => api('DELETE', `/admin/users/${u.id}`));
        } }, t('remove')),
      );
    }
    return h('li', { style: 'flex-direction:column;align-items:stretch' },
      h('div', { class: 'row', style: 'justify-content:space-between' },
        h('span', {}, h('strong', {}, u.first_name || u.email), u.first_name ? h('span', { class: 'muted small' }, ` · ${u.email}`) : null, u.role === 'admin' ? h('span', { class: 'pill', style: 'margin-left:6px' }, 'admin') : null),
        h('span', { class: `pill ${tone}` }, t(label)),
      ),
      u.month_cost_usd
        ? h('p', { class: 'small muted', style: 'margin:4px 0' }, `${t('monthCost')} : $${u.month_cost_usd.spent.toFixed(2)} / $${u.month_cost_usd.budget.toFixed(2)}`)
        : null,
      actions,
    );
  }

  const email = h('input', { type: 'email', id: 'new-email', required: true, autocomplete: 'off' });
  const first = h('input', { type: 'text', id: 'new-first', autocomplete: 'off' });
  const native = h('select', { id: 'new-native' },
    [['fr', 'Français'], ['en', 'English'], ['es', 'Español'], ['de', 'Deutsch'], ['it', 'Italiano'], ['pt', 'Português'], ['other', '…']].map(([v, l]) => h('option', { value: v }, l)),
  );
  const createBtn = h('button', { class: 'btn primary block', type: 'submit' }, t('create'));
  const form = h('form', {
    class: 'card',
    onsubmit: e => {
      e.preventDefault();
      act(createBtn, async () => {
        const r = await api('POST', '/admin/users', { email: email.value, first_name: first.value, native_language: native.value });
        msg.replaceChildren(linkBox(`${t('inviteLink')} · ${r.user.email}`, r.invite_link));
        form.reset();
      });
    },
  },
    h('h3', {}, t('createUser')),
    h('label', { for: 'new-email' }, t('email')), email,
    h('label', { for: 'new-first' }, t('firstName')), first,
    h('label', { for: 'new-native' }, t('nativeLanguage')), native,
    h('div', { style: 'margin-top:16px' }, createBtn),
  );

  root.append(
    h('div', { class: 'header' },
      h('button', { class: 'icon-btn', type: 'button', 'aria-label': t('back'), onclick: () => navigate('today') }, icon('back')),
      h('h1', { style: 'flex:1' }, t('admin')),
    ),
    msg,
    form,
    h('h2', {}, t('adminUsers')),
    h('div', { class: 'card' }, list),
  );
  load();
}
