import { beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';
import { clearSession, getSession, saveSession, SESSION_EVENT } from '../src/services/session.ts';

const values = new Map();
globalThis.localStorage = {
  getItem: (key) => values.get(key) ?? null,
  setItem: (key, value) => values.set(key, String(value)),
  removeItem: (key) => values.delete(key),
};
globalThis.window = new EventTarget();

beforeEach(() => values.clear());

test('only a valid unexpired token authenticates a session', () => {
  localStorage.setItem('grumpi_user', 'old-user');
  assert.equal(getSession(), null);
  localStorage.setItem('grumpi_session', JSON.stringify({
    studentId: 3, name: 'Ana', token: 'token', expiresAt: Date.now() - 1,
  }));
  assert.equal(getSession(), null);
  localStorage.setItem('grumpi_session', JSON.stringify({
    studentId: 3, name: 'Ana', token: '', expiresAt: Date.now() + 10000,
  }));
  assert.equal(getSession(), null);
});

test('logout removes the session without deleting unrelated settings', () => {
  const session = { studentId: 3, name: 'Ana', token: 'token', expiresAt: Date.now() + 10000 };
  let changes = 0;
  const onChange = () => { changes++; };
  window.addEventListener(SESSION_EVENT, onChange);
  localStorage.setItem('grumpi_music_vol', '20');
  saveSession(session);
  assert.deepEqual(getSession(), session);
  assert.equal(localStorage.getItem('grumpi_user'), '3');
  clearSession();
  assert.equal(getSession(), null);
  assert.equal(localStorage.getItem('grumpi_user'), null);
  assert.equal(localStorage.getItem('grumpi_music_vol'), '20');
  assert.equal(changes, 2);
  window.removeEventListener(SESSION_EVENT, onChange);
});
