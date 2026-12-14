import { Capacitor } from '@capacitor/core';
import { useEffect, useState } from 'react';
import { isAndroidStepCounterAvailable, stepCounter, type StepCounterStatus } from '../../services/StepCounter';
import { getSession } from '../../services/session';
import { PEDOMETER_EVENT, pedometer } from '../../services/pedometer';

const StepCounterControl = () => {
  const [status, setStatus] = useState<StepCounterStatus | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [syncError, setSyncError] = useState(pedometer.getError());
  const [packProgress, setPackProgress] = useState(() => pedometer.getPackProgress());
  const isAndroid = Capacitor.getPlatform() === 'android';

  useEffect(() => {
    if (!isAndroid || !isAndroidStepCounterAvailable()) return;
    let active = true;
    const refresh = async () => {
      try {
        const next = await stepCounter.getStatus();
        if (active) setStatus(next);
      } catch (cause) {
        console.error('Error al consultar el contador de pasos:', cause);
        if (active) setError('No se pudo consultar el contador de pasos.');
      }
    };
    void refresh();
    const timer = window.setInterval(refresh, 2000);
    window.addEventListener('focus', refresh);
    const updated = () => { setSyncError(pedometer.getError()); setPackProgress(pedometer.getPackProgress()); void refresh(); };
    window.addEventListener(PEDOMETER_EVENT, updated);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener('focus', refresh);
      window.removeEventListener(PEDOMETER_EVENT, updated);
    };
  }, [isAndroid]);

  if (!isAndroid) return null;

  const toggle = async () => {
    if (!status || busy) return;
    setBusy(true);
    setError('');
    const expected = !status.running;
    try {
      if (expected) await pedometer.start();
      else { await pedometer.stop(); await pedometer.sync(); }
      for (let attempt = 0; attempt < 10; attempt++) {
        const next = await stepCounter.getStatus();
        setStatus(next);
        if (next.error && expected) throw new Error(next.error);
        if (next.running === expected) return;
        await new Promise((resolve) => window.setTimeout(resolve, 500));
      }
      throw new Error('No se pudo confirmar el estado del contador. Inténtalo de nuevo.');
    } catch (cause: unknown) {
      console.error('Error al cambiar el contador de pasos:', cause);
      setError(cause instanceof Error ? cause.message : 'No se pudo cambiar el contador de pasos.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-950/80 p-4">
      <h3 className="text-xs font-black uppercase text-emerald-500">Pasos del dispositivo</h3>
      <p className="mt-2 text-xs text-slate-300">
        Al activar el conteo, Android mostrará una notificación mientras funcione en segundo plano.
        Los pasos se vinculan a tu cuenta y se sincronizan al abrir la aplicación. La apertura de sobres depende de la espera de 24 horas.
      </p>
      {!isAndroidStepCounterAvailable() ? (
        <p role="alert" className="mt-3 text-xs text-red-400">La integración de pasos no está disponible en esta versión de la aplicación.</p>
      ) : !status ? (
        <p role="status" className="mt-3 text-xs text-slate-400">Consultando sensor...</p>
      ) : (
        <>
          <p className="mt-3 text-xs font-bold text-white" aria-live="polite">
            {status.studentId === getSession()?.studentId ? `${status.steps.toLocaleString()} pasos en esta sesión · ` : ''}{status.running ? 'Conteo activo' : 'Conteo detenido'}
          </p>
          {!status.available && <p className="mt-2 text-xs text-orange-400">Este dispositivo no tiene un detector de pasos compatible.</p>}
          <button type="button" disabled={busy || (!status.available && !status.running)} onClick={toggle} className="mt-3 rounded-xl bg-emerald-700 px-4 py-3 text-xs font-black uppercase text-white hover:bg-emerald-600 disabled:cursor-not-allowed disabled:opacity-50">
            {busy ? 'Procesando...' : status.running ? 'Detener conteo' : 'Activar conteo'}
          </button>
        </>
      )}
      {error && <p role="alert" className="mt-3 text-xs text-red-400">{error}</p>}
      {status?.error && !error && <p role="alert" className="mt-3 text-xs text-red-400">{status.error}</p>}
      {syncError && <p role="alert" className="mt-3 text-xs text-orange-300">Pasos pendientes de sincronización: {syncError}</p>}
      {packProgress.ready !== null && <p className="mt-3 text-xs text-slate-300">
        {packProgress.ready ? 'Espera del sobre completada.' : `Próximo sobre disponible: ${new Date(packProgress.availableAt || '').toLocaleString()}.`}
      </p>}
    </div>
  );
};

export default StepCounterControl;
