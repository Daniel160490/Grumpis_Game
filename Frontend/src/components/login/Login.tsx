import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import Footer from '../footer/Footer';
import MessageModal from '../modal/MessageModal';
import { api, ApiError, type AuthResponse } from '../../services/api';
import { saveSession } from '../../services/session';
import imagenLogin from '../../assets/logos/Grumpi_TheGameLOGO_BLACK.png';

type Stage = 'code' | 'setup' | 'confirm' | 'login';

const Login = () => {
  const navigate = useNavigate();
  const [stage, setStage] = useState<Stage>('code');
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [pin, setPin] = useState('');
  const [firstPin, setFirstPin] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const requestPending = useRef(false);
  const active = useRef(false);

  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);

  const changeCode = () => {
    setStage('code');
    setName('');
    setPin('');
    setFirstPin('');
    setError('');
  };

  const completeLogin = (data: AuthResponse) => {
    if (!Number.isSafeInteger(data.student_id) || data.student_id <= 0 ||
        typeof data.name !== 'string' || typeof data.access_token !== 'string' ||
        !data.access_token || typeof data.token_type !== 'string' || data.token_type.toLowerCase() !== 'bearer' ||
        !Number.isFinite(data.expires_in) || data.expires_in <= 0) {
      throw new Error('El servidor devolvió una sesión no válida.');
    }
    saveSession({
      studentId: data.student_id,
      name: data.name,
      token: data.access_token,
      expiresAt: Date.now() + data.expires_in * 1000,
    });
    setPin('');
    setFirstPin('');
    setCode('');
    navigate('/', { replace: true });
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (requestPending.current) return;
    if (stage === 'code' && !code.trim()) {
      setError('Escribe tu código de GrumpiApp.');
      return;
    }
    if (stage === 'code' && code.trim().length > 12) {
      setError('El código no puede tener más de 12 caracteres.');
      return;
    }
    if (stage !== 'code' && !/^[0-9]{4}$/.test(pin)) return;
    if (stage === 'setup') {
      setFirstPin(pin);
      setPin('');
      setStage('confirm');
      return;
    }
    if (stage === 'confirm' && pin !== firstPin) {
      setPin('');
      setFirstPin('');
      setStage('setup');
      setError('Los PIN no coinciden. Elige uno y vuelve a intentarlo.');
      return;
    }

    requestPending.current = true;
    setLoading(true);
    try {
      if (stage === 'code') {
        const trimmedCode = code.trim();
        const result = await api.checkCode(trimmedCode);
        if (!active.current) return;
        if (typeof result.name !== 'string' || !['setup_pin', 'require_pin'].includes(result.status)) {
          throw new Error('El servidor devolvió una respuesta no válida.');
        }
        setCode(trimmedCode);
        setName(result.name);
        setStage(result.status === 'setup_pin' ? 'setup' : 'login');
      } else {
        const result = stage === 'confirm'
          ? await api.setupPin(code, pin)
          : await api.loginPin(code, pin);
        if (!active.current) return;
        completeLogin(result);
      }
    } catch (err: unknown) {
      if (!active.current) return;
      setPin('');
      if (stage === 'confirm') {
        setFirstPin('');
        setStage(err instanceof ApiError && err.status === 409 ? 'login' : 'setup');
      }
      setError(err instanceof Error ? err.message : 'No se pudo iniciar sesión.');
      if (navigator.vibrate) navigator.vibrate([50, 50]);
    } finally {
      requestPending.current = false;
      if (active.current) setLoading(false);
    }
  };

  const pinTitle = stage === 'setup' ? 'Crea tu PIN secreto' : stage === 'confirm' ? 'Repite tu PIN' : 'Escribe tu PIN';

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center p-6 relative overflow-hidden font-sans">
      {error && <MessageModal title="No se pudo continuar" message={error} onClose={() => setError('')} />}
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,_#1e293b_0%,_#020617_70%)] opacity-40" />
      <main className="relative z-10 w-full max-w-md bg-slate-900/90 border-2 border-slate-800 rounded-[2.5rem] shadow-2xl overflow-hidden">
        <header className="p-8 bg-gradient-to-b from-slate-800/50 to-transparent border-b border-slate-700 text-center">
          <div className="w-24 h-24 bg-slate-950 rounded-2xl border-2 border-orange-500 mx-auto flex items-center justify-center p-2">
            <img src={imagenLogin} alt="Grumpi" className="w-full h-full object-contain" />
          </div>
          <h1 className="mt-4 text-3xl font-black italic uppercase text-white tracking-tighter">¡Bienvenido!</h1>
          <p className="text-xs text-orange-500 font-bold mt-2">Entra con tu código de GrumpiApp</p>
        </header>
        <form onSubmit={submit} className="p-6 sm:p-8 space-y-6">
          {stage === 'code' ? (
            <div className="space-y-2">
              <label htmlFor="student-code" className="text-sm font-bold text-slate-300">Tu código de alumno</label>
              <input id="student-code" type="text" value={code} onChange={(event) => setCode(event.target.value)}
                onBlur={(event) => setCode(event.target.value.trim())} aria-describedby="student-code-help"
                autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={64} disabled={loading}
                placeholder="Código de acceso de GrumpiApp" className="w-full bg-slate-950 border-2 border-slate-700 rounded-2xl py-4 px-5 text-xl text-white placeholder:text-slate-600 focus:border-orange-500 focus:outline-none" />
              <p id="student-code-help" className="text-xs text-slate-400">Introduce tu código de acceso de GrumpiApp tal como aparece, respetando mayúsculas y minúsculas.</p>
            </div>
          ) : (
            <>
              <div className="text-center text-white">
                <p className="text-xl font-black">¡Hola, {name}!</p>
                <h2 className="mt-2 text-sm font-bold text-slate-300">{pinTitle}</h2>
                {stage === 'setup' && <p className="mt-1 text-xs text-slate-400">Elige 4 números que puedas recordar.</p>}
              </div>
              <div className="flex justify-center gap-4" role="status" aria-label={`${pin.length} de 4 dígitos introducidos`}>
                {[0, 1, 2, 3].map((index) => <span key={index} aria-hidden="true" className={`w-5 h-5 rounded-full border-2 border-orange-500 ${index < pin.length ? 'bg-orange-500' : 'bg-slate-950'}`} />)}
              </div>
              <div className="grid grid-cols-3 gap-3" aria-label="Teclado numérico">
                {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((digit) => (
                  <button key={digit} type="button" disabled={loading || pin.length === 4} onClick={() => setPin((current) => current.length < 4 ? current + digit : current)}
                    className="min-h-14 rounded-2xl bg-slate-800 text-2xl font-black text-white hover:bg-slate-700 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-orange-400">{digit}</button>
                ))}
                <span />
                <button type="button" disabled={loading || pin.length === 4} onClick={() => setPin((current) => current.length < 4 ? current + '0' : current)}
                  className="min-h-14 rounded-2xl bg-slate-800 text-2xl font-black text-white hover:bg-slate-700 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-orange-400">0</button>
                <button type="button" disabled={loading || !pin} onClick={() => setPin((current) => current.slice(0, -1))} aria-label="Borrar último dígito"
                  className="min-h-14 rounded-2xl bg-slate-800 text-xl font-black text-white hover:bg-slate-700 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-orange-400">⌫</button>
              </div>
            </>
          )}
          <button type="submit" disabled={loading || (stage !== 'code' && pin.length !== 4)}
            className="w-full py-4 rounded-2xl font-black text-lg bg-orange-600 hover:bg-orange-500 text-white disabled:bg-slate-800 disabled:text-slate-500 focus-visible:outline-2 focus-visible:outline-orange-400">
            {loading ? 'Un momento...' : stage === 'code' ? 'Continuar' : stage === 'setup' ? 'Siguiente' : 'Entrar'}
          </button>
          {stage !== 'code' && <button type="button" onClick={changeCode} disabled={loading}
            className="w-full text-sm font-bold text-orange-400 hover:text-orange-300 disabled:opacity-50">Cambiar de código</button>}
        </form>
      </main>
      <Footer />
    </div>
  );
};

export default Login;
