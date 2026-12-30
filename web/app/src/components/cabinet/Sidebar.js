export const TABS = [
  { id: 'overview', icon: <i className="bx bx-home-alt"></i>, label: 'Обзор' },
  { id: 'key', icon: <i className="bx bxs-key"></i>, label: 'Мой ключ' },
  { id: 'payments', icon: <i className="bx bx-check-circle"></i>, label: 'Платежи' },
  { id: 'guide', icon: <i className="bx bx-info-circle"></i>, label: 'Как подключить' },
  { id: 'settings', icon: <i className="bx bx-cog"></i>, label: 'Настройки' },
];


export default function Sidebar({ email, active, onSelect, onLogout }) {
  return (
    <aside className="cab-side">
      <div className="cab-brand">Butovsky</div>
      <div className="cab-who">{email}</div>
      <nav className="cab-nav" aria-label="Меню кабинета">
        {TABS.map(({ id, icon, label }) => (
          <button
            key={id}
            type="button"
            className={active === id ? 'is-active' : ''}
            aria-current={active === id ? 'page' : undefined}
            onClick={() => onSelect(id)}
          >
            <span aria-hidden="true">{icon}</span> {label}
          </button>
        ))}
        <button type="button" onClick={onLogout}>
          <span aria-hidden="true"><i class='bx bx-log-out-circle'></i></span> Выйти
        </button>
      </nav>
    </aside>
  );
}
