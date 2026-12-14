import { useEffect, useId, useRef } from 'react';

interface MessageModalProps {
  title: string;
  message: string;
  onClose: () => void;
}

const MessageModal = ({ title, message, onClose }: MessageModalProps) => {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const messageId = useId();

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      aria-describedby={messageId}
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      className="m-auto w-[calc(100%-2rem)] max-w-sm rounded-3xl border-2 border-orange-500/50 bg-slate-900 p-6 text-white shadow-2xl backdrop:bg-black/80"
    >
      <h2 id={titleId} className="text-xl font-black uppercase italic text-orange-500">{title}</h2>
      <p id={messageId} className="mt-4 whitespace-pre-wrap text-sm text-slate-200">{message}</p>
      <button
        type="button"
        onClick={onClose}
        className="mt-6 w-full rounded-2xl bg-orange-600 px-6 py-3 font-black uppercase text-white hover:bg-orange-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-400"
      >
        Aceptar
      </button>
    </dialog>
  );
};

export default MessageModal;
