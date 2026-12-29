import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import Sidebar, { TABS } from './Sidebar';
import Overview from './Overview';
import KeyCard from './KeyCard';
import Payments from './Payments';
import Guide from './Guide';
import Settings from './Settings';
import { api } from './api';
import './style.css';

const SECTIONS = { overview: Overview, key: KeyCard, payments: Payments, guide: Guide, settings: Settings };

export default function Cabinet() {
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  const tab = SECTIONS[params.get('tab')] ? params.get('tab') : 'overview';
  const Section = SECTIONS[tab];
  const openTab = (id) => setParams({ tab: id });

  const load = useCallback(() => {
    setError('');
    api('/api/cabinet').then(setData).catch((e) => setError(e.message));
  }, []);

  // данные обновляются при каждом переходе по меню
  useEffect(load, [load, tab]);

  const logout = async () => {
    try {
      await api('/api/cabinet/logout', {});
      window.location.assign('/login');
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <div className="cab">
      <div className="cab-shell">
        <Sidebar email={data?.email} active={tab} onSelect={openTab} onLogout={logout} />
        <main className="cab-main">
          <h1>{TABS.find((t) => t.id === tab).label}</h1>
          {error && (
            <div className="cab-card cab-note" role="alert">
              {error} <button className="cab-btn ghost" onClick={load}>Повторить</button>
            </div>
          )}
          {data ? <Section data={data} openTab={openTab} /> : !error && <p>Загрузка…</p>}
        </main>
      </div>
    </div>
  );
}
