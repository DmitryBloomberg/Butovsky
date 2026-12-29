import { useState } from 'react';
import { api } from './api';

export default function Settings({ data }) {
  const [old, setOld] = useState('');
  const [next, setNext] = useState('');
  const [message, setMessage] = useState('');

  const save = async (e) => {
    e.preventDefault();
    try {
      setMessage((await api('/api/cabinet/password', { old, new: next })).ok);
      setOld('');
      setNext('');
    } catch (error) {
      setMessage(error.message);
    }
  };

  return (
    <>
      <div className="cab-card">
        <h2>Telegram</h2>
        <p>{data.telegram
          ? 'Telegram подключён.'
          : 'Откройте бота → «Профиль» → «Войти» и введите эту почту и пароль.'}</p>
      </div>
      <form className="cab-card" onSubmit={save}>
        <h2>Сменить пароль</h2>
        <div className="cab-row">
          <input type="password" value={old} onChange={(e) => setOld(e.target.value)}
                 placeholder="Текущий пароль" autoComplete="current-password" required />
          <input type="password" value={next} onChange={(e) => setNext(e.target.value)}
                 placeholder="Новый пароль (от 8)" autoComplete="new-password" minLength={8} required />
          <button className="cab-btn">Сохранить</button>
        </div>
        {message && <p role="status">{message}</p>}
      </form>
    </>
  );
}
