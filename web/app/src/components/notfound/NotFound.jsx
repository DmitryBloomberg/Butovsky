import { Link, useLocation } from 'react-router-dom';
import './style.css';

export default function NotFound() {
  const { pathname } = useLocation();

  return (
    <main className="nf">
      <p className="nf-code">404</p>
      <h1>Страница не найдена</h1>
      <p>
        Адреса <code>{pathname}</code> на сайте нет. Проверьте ссылку или вернитесь на главную.
      </p>
      <Link className="nf-btn" to="/">На главную</Link>
    </main>
  );
}
