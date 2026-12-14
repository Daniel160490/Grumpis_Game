import { Capacitor, registerPlugin, type PluginListenerHandle } from '@capacitor/core';

export interface StepCounterStatus {
  available: boolean;
  running: boolean;
  steps: number;
  sourceId: string;
  studentId: number;
  error: string;
}

interface StepCounterPlugin {
  getStatus(): Promise<StepCounterStatus>;
  getSource(options: { sourceId: string }): Promise<{ steps: number }>;
  start(options: { sourceId: string; studentId: number; expiresAt: number }): Promise<void>;
  stop(): Promise<void>;
  addListener(event: 'stepUpdate', listener: (event: { sourceId: string; steps: number }) => void): Promise<PluginListenerHandle>;
}

export const isAndroidStepCounterAvailable = () =>
  Capacitor.getPlatform() === 'android' && Capacitor.isPluginAvailable('StepCounter');

export const stepCounter = registerPlugin<StepCounterPlugin>('StepCounter');
