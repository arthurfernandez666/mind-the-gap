// Appels au serveur : adresse configurable, jetons d'accès et renouvellement automatique.

const KEY_SERVER = 'mtg.server';
const KEY_REFRESH = 'mtg.refresh';

let accessToken = null;
let refreshing = null;

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function serverUrl() {
  return (localStorage.getItem(KEY_SERVER) || window.APP_CONFIG?.serverUrl || '').replace(/\/+$/, '');
}

export function setServerUrl(url) {
  localStorage.setItem(KEY_SERVER, url.trim().replace(/\/+$/, ''));
}

export function hasSession() {
  return Boolean(localStorage.getItem(KEY_REFRESH));
}

export function saveSession(data) {
  accessToken = data.access_token;
  localStorage.setItem(KEY_REFRESH, data.refresh_token);
}

export function clearSession() {
  accessToken = null;
  localStorage.removeItem(KEY_REFRESH);
}

async function rawRequest(method, path, body, token) {
  const headers = { 'X-Api-Version': '1' };
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;
  let res;
  try {
    res = await fetch(`${serverUrl()}/api/v1${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'server_unreachable', 'Server unreachable');
  }
  if (res.status === 204) return null;
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const code = data?.code || (res.status === 422 ? 'invalid_input' : 'error');
    throw new ApiError(res.status, code, data?.message || res.statusText);
  }
  return data;
}

async function refreshAccess() {
  const refresh = localStorage.getItem(KEY_REFRESH);
  if (!refresh) throw new ApiError(401, 'not_authenticated', 'Not signed in');
  // Une seule demande de renouvellement à la fois, partagée par les appels en attente
  refreshing ??= rawRequest('POST', '/auth/refresh', { refresh_token: refresh })
    .then(saveSession)
    .catch(err => {
      if (err.status !== 0) clearSession();
      throw err;
    })
    .finally(() => { refreshing = null; });
  return refreshing;
}

// Appel authentifié : renouvelle la session si le jeton d'accès manque ou a expiré
export async function api(method, path, body) {
  if (!accessToken) await refreshAccess();
  try {
    return await rawRequest(method, path, body, accessToken);
  } catch (err) {
    if (err.status === 401) {
      await refreshAccess();
      return rawRequest(method, path, body, accessToken);
    }
    throw err;
  }
}

// Appel sans session (connexion, invitation, réinitialisation)
export function publicApi(method, path, body) {
  return rawRequest(method, path, body);
}

export async function logout() {
  const refresh = localStorage.getItem(KEY_REFRESH);
  clearSession();
  if (refresh) {
    try { await rawRequest('POST', '/auth/logout', { refresh_token: refresh }); } catch { /* hors ligne : tant pis */ }
  }
}
