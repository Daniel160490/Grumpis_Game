import { useNavigate } from 'react-router-dom';
import { clearSession, getSession } from '../../services/session';

const Home = () => {
  const navigate = useNavigate();
  const session = getSession();
  const options = [
    { label: 'Jugar', path: '/preplay', icon: '⚔️' },
    { label: 'Biblioteca', path: '/library', icon: '📖' },
    { label: 'Mi perfil', path: '/profile', icon: '👤' },
    { label: 'Clasificación', path: '/leaderboard', icon: '🏆' },
    { label: 'Ajustes', path: '/settings', icon: '⚙️' },
  ];

  return (
    <main className="min-h-screen bg-slate-950 flex flex-col items-center justify-center p-6 text-white">
      <div className="text-center mb-12">
        <h1 className="text-5xl sm:text-7xl font-black text-orange-600 italic tracking-tighter">GRUMPIS THE GAME</h1>
        <p className="text-slate-400 font-mono tracking-widest text-xs mt-2">TRADING CARD GAME</p>
      </div>
      <div className="w-full max-w-sm flex flex-col gap-4">
        {options.map((option) => (
          <button key={option.path} onClick={() => navigate(option.path)}
            className="w-full py-5 px-8 rounded-2xl text-xl font-bold flex justify-between bg-slate-900 border-2 border-slate-800 hover:border-orange-500">
            <span>{option.label}</span><span>{option.icon}</span>
          </button>
        ))}
        <button onClick={() => { clearSession(); navigate('/login', { replace: true }); }}
          className="w-full py-5 px-8 rounded-2xl text-xl font-bold flex justify-between border-2 border-red-900/50 text-red-500 hover:border-red-500">
          <span>Cerrar sesión</span><span>🚪</span>
        </button>
      </div>
      <p className="mt-10 text-sm text-slate-400">Entrenador: {session?.name}</p>
    </main>
  );
};

export default Home;
