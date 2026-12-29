import { Link } from 'react-router-dom';
import { formatDate } from './api';

export default function Overview({ data, openTab }) {
  const { active, down, until, orders } = data;
  const tiles = [
    ['Подписка', down ? 'Неизвестно' : active ? 'Активна' : 'Не активна'],
    ['Осталось', active ? `${Math.floor((until - Date.now() / 1000) / 86400)} дн.` : '—'],
    ['Действует до', active ? formatDate(until) : '—'],
    ['Оплаченных заказов', orders.filter((o) => o.status === 'done').length],
  ];
  return (
    <>
      <div className="cab-tiles">
        {tiles.map(([label, value]) => (
          <div key={label} className="cab-tile">
            <b>{value}</b>
            <span>{label}</span>
          </div>
        ))}
      </div>
      <div className="cab-card">
        <h2>Быстрые действия</h2>
        <div className="cab-row">
          <Link className="cab-btn" to="/panel">Купить или продлить</Link>
          <button className="cab-btn ghost" onClick={() => openTab('key')}>Мой ключ</button>
          <button className="cab-btn ghost" onClick={() => openTab('guide')}>Инструкция</button>
        </div>
      </div>
    </>
  );
}
