import { Capacitor, type PluginListenerHandle } from '@capacitor/core';
import { api } from './api';
import { getSession } from './session';
import { isAndroidStepCounterAvailable, stepCounter } from './StepCounter';

export const PEDOMETER_EVENT = 'grumpi-pedometer-change';

function sourcesKey(studentId: number) {
  return `grumpi_native_step_sources_${studentId}`;
}

function readSources(studentId: number): string[] {
  const raw = localStorage.getItem(sourcesKey(studentId));
  if (!raw) return [];
  const value: unknown = JSON.parse(raw);
  if (!Array.isArray(value) || !value.every(item => typeof item === 'string')) {
    throw new Error('No se pueden leer los pasos pendientes guardados en el dispositivo.');
  }
  return value;
}

function writeSources(studentId: number, sources: string[]) {
  localStorage.setItem(sourcesKey(studentId), JSON.stringify(sources));
}

class PedometerService {
  private syncPromise: Promise<void> | null = null;
  private starting = false;
  private startingSource: string | null = null;
  private lastError = '';
  private packReady: boolean | null = null;
  private packAvailableAt: string | null = null;
  private packStudent: number | null = null;

  getError() { return this.lastError; }
  getPackProgress() {
    return this.packStudent === getSession()?.studentId
      ? { ready: this.packReady, availableAt: this.packAvailableAt }
      : { ready: null, availableAt: null };
  }

  private notify(error = '') {
    this.lastError = error;
    window.dispatchEvent(new Event(PEDOMETER_EVENT));
  }

  async start() {
    if (!Capacitor.isNativePlatform() || !isAndroidStepCounterAvailable()) {
      throw new Error('El contador de pasos no está disponible en este dispositivo.');
    }
    if (this.starting) throw new Error('El contador ya se está activando.');
    const session = getSession();
    if (!session) throw new Error('Inicia sesión antes de activar los pasos.');
    this.starting = true;
    try {
      const status = await stepCounter.getStatus();
      if (status.running) throw new Error('El contador ya está activo.');
      const sourceId = crypto.randomUUID();
      this.startingSource = sourceId;
      await api.updateSteps(session.studentId, sourceId, 0);
      if (getSession()?.token !== session.token) throw new Error('La sesión ha cambiado; vuelve a activar el contador.');
      writeSources(session.studentId, [...readSources(session.studentId), sourceId]);
      await stepCounter.start({ sourceId, studentId: session.studentId, expiresAt: session.expiresAt });
      for (let attempt = 0; attempt < 20; attempt++) {
        if (getSession()?.token !== session.token) {
          await this.stop();
          throw new Error('La sesión ha cambiado; el contador se ha detenido.');
        }
        const current = await stepCounter.getStatus();
        if (current.error) throw new Error(current.error);
        if (current.running && current.sourceId === sourceId) {
          this.notify();
          return;
        }
        await new Promise(resolve => window.setTimeout(resolve, 100));
      }
      await this.stop();
      throw new Error('No se pudo confirmar que el contador se haya iniciado.');
    } finally {
      this.startingSource = null;
      this.starting = false;
    }
  }

  async stop() {
    if (!isAndroidStepCounterAvailable()) return;
    await stepCounter.stop();
    for (let attempt = 0; attempt < 20; attempt++) {
      const status = await stepCounter.getStatus();
      if (!status.running) {
        this.notify();
        return;
      }
      await new Promise(resolve => window.setTimeout(resolve, 100));
    }
    throw new Error('No se pudo confirmar que el contador se haya detenido.');
  }

  async reconcile() {
    if (!isAndroidStepCounterAvailable()) return;
    const status = await stepCounter.getStatus();
    const session = getSession();
    if (status.running && (!session || status.studentId !== session.studentId)) await this.stop();
    if (session) await this.sync();
  }

  sync(): Promise<void> {
    if (this.syncPromise) return this.syncPromise;
    this.syncPromise = this.syncPending().finally(() => { this.syncPromise = null; });
    return this.syncPromise;
  }

  private async syncPending() {
    if (!isAndroidStepCounterAvailable()) return;
    const session = getSession();
    if (!session) return;
    for (const sourceId of readSources(session.studentId)) {
      if (getSession()?.token !== session.token) return;
      const { steps } = await stepCounter.getSource({ sourceId });
      const progress = await api.updateSteps(session.studentId, sourceId, steps);
      this.packStudent = session.studentId;
      this.packReady = progress.pack_ready;
      this.packAvailableAt = progress.pack_available_at;
      const status = await stepCounter.getStatus();
      if ((!status.running || status.sourceId !== sourceId) && this.startingSource !== sourceId) {
        const final = await stepCounter.getSource({ sourceId });
        if (final.steps === steps) {
          writeSources(session.studentId, readSources(session.studentId).filter(id => id !== sourceId));
        }
      }
    }
    this.notify();
  }

  reportError(reason: unknown) {
    const message = reason instanceof Error ? reason.message : 'No se pudieron sincronizar los pasos.';
    console.error('Error del podómetro:', reason);
    this.notify(message);
  }

  async listen(): Promise<PluginListenerHandle> {
    return stepCounter.addListener('stepUpdate', () => window.dispatchEvent(new Event(PEDOMETER_EVENT)));
  }
}

export const pedometer = new PedometerService();
