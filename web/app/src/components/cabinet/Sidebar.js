export const TABS = [
  { id: 'overview', icon: '🏠', label: 'Обзор' },
  { id: 'key', icon: '🔑', label: 'Мой ключ' },
  { id: 'payments', icon: '🧾', label: 'Платежи' },
  { id: 'guide', icon: '📲', label: 'Как подключить' },
  { id: 'settings', icon: '⚙️', label: 'Настройки' },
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
          <span aria-hidden="true">🚪</span> Выйти
        </button>
      </nav>
    </aside>
  );
}
