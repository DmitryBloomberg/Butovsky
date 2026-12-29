import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from './api';

export default function KeyCard({ data }) {
  const [copied, setCopied] = useState(false);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  if (data.down) return <div className="cab-card">Панель не отвечает. Обновите страницу позже.</div>;
  if (!data.active) {
    return (
      <div className="cab-card">
        <p>Активной подписки нет. После оплаты ключ появится здесь.</p>
        <Link className="cab-btn" to="/panel">Купить подписку</Link>
      </div>
    );
  }

  const copy = () =>
    navigator.clipboard.writeText(data.key)
      .then(() => setCopied(true))
      .catch(() => setMessage('Не получилось скопировать. Выделите ключ вручную.'));

  const send = async () => {
    setBusy(true);
    try {
      setMessage((await api('/api/cabinet/mail', {})).ok);
    } catch (e) {
      setMessage(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="cab-card">
      <h2>Ваш ключ</h2>
      <code className="cab-key">{data.key}</code>
      <div className="cab-row">
        <button className="cab-btn" onClick={copy}>{copied ? 'Скопировано ✓' : 'Скопировать'}</button>
        <button className="cab-btn ghost" onClick={send} disabled={busy}>
          {busy ? 'Отправляем…' : 'Отправить на почту'}
        </button>
      </div>
      {message && <p role="status">{message}</p>}
    </div>
  );
}
