import { registerHooks } from 'node:module';
import { test } from 'node:test';
import assert from 'node:assert/strict';

const modules = {
  '@capacitor/core': `export const Capacitor = { isNativePlatform: () => true };`,
  './api': `export const api = { updateSteps: (...args) => globalThis.pedometerMocks.api.updateSteps(...args) };`,
  './session': `export const getSession = () => globalThis.pedometerMocks.session;`,
  './StepCounter': `
    export const isAndroidStepCounterAvailable = () => true;
    export const stepCounter = new Proxy({}, {
      get: (_, method) => (...args) => globalThis.pedometerMocks.counter[method](...args)
    });
  `,
};
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (context.parentURL?.includes('/services/pedometer.ts') && modules[specifier]) {
      return { url: `data:text/javascript,${encodeURIComponent(modules[specifier])}`, shortCircuit: true };
    }
    return nextResolve(specifier, context);
  },
});

let run = 0;
async function setup() {
  const values = new Map();
  globalThis.localStorage = {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
  };
  globalThis.window = Object.assign(new EventTarget(), { setTimeout });
  const state = {
    session: { studentId: 1, token: 'first', expiresAt: Date.now() + 60000 },
    status: { available: true, running: false, sourceId: '', studentId: 0, error: '' },
    steps: new Map(),
    accepted: new Map(),
    requests: [],
    failAfterCommit: false,
  };
  state.counter = {
    async getStatus() { return { ...state.status }; },
    async getSource({ sourceId }) { return { steps: state.steps.get(sourceId) ?? 0 }; },
    async start({ sourceId, studentId }) {
      state.status = { ...state.status, running: true, sourceId, studentId };
    },
    async stop() { state.status.running = false; },
  };
  state.api = {
    async updateSteps(studentId, sourceId, total) {
      state.requests.push({ studentId, sourceId, total });
      state.accepted.set(sourceId, total);
      if (state.failAfterCommit) {
        state.failAfterCommit = false;
        throw new Error('Sin conexión');
      }
      return { pack_ready: true, pack_available_at: null };
    },
  };
  globalThis.pedometerMocks = state;
  const { pedometer } = await import(`../src/services/pedometer.ts?test=${run++}`);
  return { state, pedometer, values };
}

test('permission denial leaves no counted steps and can be retried', async () => {
  const { state, pedometer, values } = await setup();
  state.counter.start = async () => { throw new Error('Permiso denegado'); };
  await assert.rejects(pedometer.start(), /Permiso denegado/);
  await pedometer.sync();
  assert.deepEqual(JSON.parse(values.get('grumpi_native_step_sources_1')), []);
  assert.deepEqual([...state.accepted.values()], [0]);
});

test('an in-flight start cannot lose its source during synchronization', async () => {
  const { state, pedometer, values } = await setup();
  let release;
  let started;
  const waiting = new Promise(resolve => { started = resolve; });
  const originalStatus = state.counter.getStatus;
  let block = false;
  state.counter.start = async ({ sourceId, studentId }) => {
    state.status.sourceId = sourceId;
    state.status.studentId = studentId;
    block = true;
  };
  state.counter.getStatus = async () => {
    if (block) {
      block = false;
      started();
      await new Promise(resolve => { release = resolve; });
      state.status.running = true;
    }
    return originalStatus();
  };
  const start = pedometer.start();
  await waiting;
  await pedometer.sync();
  assert.equal(JSON.parse(values.get('grumpi_native_step_sources_1')).length, 1);
  release();
  await start;
  assert.equal(state.status.running, true);
});

test('a session change during permission prompts stops the old counter', async () => {
  const { state, pedometer } = await setup();
  let release;
  let requested;
  const waiting = new Promise(resolve => { requested = resolve; });
  state.counter.start = async ({ sourceId, studentId }) => {
    requested();
    await new Promise(resolve => { release = resolve; });
    state.status = { ...state.status, running: true, sourceId, studentId };
  };
  const start = pedometer.start();
  await waiting;
  state.session = { studentId: 2, token: 'second', expiresAt: Date.now() + 60000 };
  release();
  await assert.rejects(start, /sesión ha cambiado/);
  assert.equal(state.status.running, false);
  assert.equal(state.status.studentId, 1);
});

test('pending steps survive a lost response and another account until retried', async () => {
  const { state, pedometer, values } = await setup();
  await pedometer.start();
  const source = state.status.sourceId;
  state.steps.set(source, 120);
  await pedometer.stop();
  state.failAfterCommit = true;
  await assert.rejects(pedometer.sync(), /Sin conexión/);
  state.session = { studentId: 2, token: 'second', expiresAt: Date.now() + 60000 };
  await pedometer.reconcile();
  assert.deepEqual(JSON.parse(values.get('grumpi_native_step_sources_1')), [source]);
  assert.equal(state.requests.length, 2);
  state.session = { studentId: 1, token: 'first', expiresAt: Date.now() + 60000 };
  await pedometer.sync();
  assert.equal(state.accepted.get(source), 120);
  assert.deepEqual(state.requests.map(request => request.total), [0, 120, 120]);
  assert.deepEqual(JSON.parse(values.get('grumpi_native_step_sources_1')), []);
});
