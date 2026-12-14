import { Capacitor, registerPlugin } from '@capacitor/core';

export interface StepCounterStatus {
  available: boolean;
  running: boolean;
  steps: number;
  error: string;
}

interface StepCounterPlugin {
  getStatus(): Promise<StepCounterStatus>;
  start(): Promise<void>;
  stop(): Promise<void>;
}

export const isAndroidStepCounterAvailable = () =>
  Capacitor.getPlatform() === 'android' && Capacitor.isPluginAvailable('StepCounter');

export const stepCounter = registerPlugin<StepCounterPlugin>('StepCounter');
