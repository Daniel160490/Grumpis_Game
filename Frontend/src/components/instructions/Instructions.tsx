import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';

const Instructions: React.FC = () => {
    const navigate = useNavigate();
    const [activeTab, setActiveTab] = useState<'app' | 'game'>('app');
    const sections = {
        app: [
            { title: "👣 Movimiento Real", desc: "Activa el contador en la app Android para registrar tus pasos y ganar XP. La apertura de sobres no depende de los pasos." },
            { title: "📦 Apertura de Sobres", desc: "Los sobres tienen una espera de 24 horas. Su apertura está temporalmente deshabilitada en el juego." },
            { title: "⭐ Favoritos", desc: "Marca un Grumpi como favorito en la Biblioteca para que aparezca en tu perfil y sea tu compañero." },
            { title: "📈 Niveles", desc: "Cada 1000 XP subes de nivel. Los niveles altos desbloquearán cartas más raras en el futuro." }
        ],
        game: [
            { title: "⚔️ Sistema de Turnos", desc: "Elige tres Grumpis de tu colección. Atacas primero y después responde el rival. Puedes cambiar de Grumpi gastando tu turno; si es derrotado, el cambio es obligatorio y gratuito." },
            { title: "🔥 Ventajas de tipo", desc: "Fuego supera a Vida, Vida a Tierra, Tierra a Rayo, Rayo a Agua y Agua a Fuego. Luz y Oscuridad tienen ventaja mutua." },
            { title: "🏆 Recompensas", desc: "Al terminar, el servidor registra la experiencia y el resultado en tu perfil." }
        ]
    };

    return (
        <div className="min-h-screen bg-slate-950 p-4 sm:p-6 flex items-center justify-center font-sans text-white relative overflow-hidden">
            <div className="absolute inset-0 bg-[radial-gradient(circle_at_top,_#1e293b_0%,_#020617_70%)] opacity-40" />

            <div className="relative z-10 w-full max-w-2xl bg-slate-900/90 backdrop-blur-2xl border-2 border-slate-800 rounded-[2.5rem] shadow-2xl flex flex-col max-h-[90vh]">

                {/* CABECERA */}
                <div className="p-8 border-b border-slate-800 text-center">
                    <h1 className="text-3xl font-black italic uppercase text-orange-500 tracking-tighter">Manual de Campo</h1>
                    <p className="text-[10px] text-slate-500 font-black uppercase tracking-[0.3em] mt-1">Grumpi Network Protocol</p>
                </div>

                {/* SELECTOR DE TABS */}
                <div className="flex p-2 bg-slate-950 mx-4 sm:mx-8 mt-6 rounded-2xl border border-slate-800">
                    <button
                        onClick={() => setActiveTab('app')}
                        className={`flex-1 py-3 rounded-xl text-[10px] font-black uppercase transition-all ${activeTab === 'app' ? 'bg-orange-600 text-white shadow-lg shadow-orange-900/20' : 'text-slate-500 hover:text-slate-300'}`}
                    >
                        Sistema App
                    </button>
                    <button
                        onClick={() => setActiveTab('game')}
                        className={`flex-1 py-3 rounded-xl text-[10px] font-black uppercase transition-all ${activeTab === 'game' ? 'bg-orange-600 text-white shadow-lg shadow-orange-900/20' : 'text-slate-500 hover:text-slate-300'}`}
                    >
                        Reglas de Combate
                    </button>
                </div>

                {/* CONTENIDO SCROLLEABLE */}
                <div className="flex-1 overflow-y-auto p-6 sm:p-8 space-y-6 custom-scrollbar">

                    {/* Sección de Texto (App o Reglas Básicas) */}
                    <div className="space-y-6">
                        {sections[activeTab].map((item, index) => (
                            <div key={index} className="bg-slate-800/40 p-5 rounded-3xl border border-slate-700/50">
                                <h3 className="text-orange-500 font-black uppercase italic text-sm mb-2">{item.title}</h3>
                                <p className="text-slate-400 text-xs leading-relaxed font-medium">{item.desc}</p>
                            </div>
                        ))}
                    </div>

                </div>

                {/* BOTÓN VOLVER */}
                <div className="p-8 border-t border-slate-800">
                    <button
                        onClick={() => navigate(-1)}
                        className="w-full bg-slate-800 hover:bg-slate-700 py-4 rounded-2xl font-black text-[10px] uppercase tracking-[0.2em] transition-all active:scale-95 shadow-xl"
                    >
                        Entendido, volver
                    </button>
                </div>
            </div>

            <style>{`
                .custom-scrollbar::-webkit-scrollbar { width: 4px; }
                .custom-scrollbar::-webkit-scrollbar-track { background: transparent; }
                .custom-scrollbar::-webkit-scrollbar-thumb { background: #334155; border-radius: 10px; }
                .custom-scrollbar::-webkit-scrollbar-thumb:hover { background: #f97316; }
            `}</style>
        </div>
    );
};

export default Instructions;