import { formatDate } from './api';

const STATUSES = { pending: 'ожидает оплаты', paid: 'оплачен, готовим ключ', done: 'выполнен', canceled: 'отменён' };

export default function Payments({ data }) {
  if (!data.orders.length) return <div className="cab-card">Платежей пока нет.</div>;
  return (
    <div className="cab-card cab-scroll">
      <table>
        <thead>
          <tr><th>Дата</th><th>Тариф</th><th>Сумма</th><th>Статус</th></tr>
        </thead>
        <tbody>
          {data.orders.map((o) => (
            <tr key={o.id}>
              <td>{formatDate(o.date)}</td>
              <td>{o.tariff}</td>
              <td>{o.amount ? `${o.amount} ₽` : '—'}</td>
              <td>
                {STATUSES[o.status] || o.status}
                {o.payUrl && <> · <a href={o.payUrl}>оплатить</a></>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
