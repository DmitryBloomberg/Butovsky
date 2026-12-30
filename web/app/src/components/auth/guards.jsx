import { useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { checkSession } from './session';

// null: ещё проверяем, true/false: ответ сервера, 'error': нет связи
function useSession() {
  const [auth, setAuth] = useState(null);
  useEffect(() => {
    let alive = true;
    checkSession()
      .then((value) => alive && setAuth(value))
      .catch(() => alive && setAuth('error'));
    return () => { alive = false; };
  }, []);
  return auth;
}

// Страницы только для зарегистрированных. Остальных отправляем на регистрацию.
export function RequireAuth({ children }) {
  const auth = useSession();
  if (auth === null) return null;
  if (auth === 'error') {
    return (
      <p role="alert">
        Сервер не отвечает. <button onClick={() => window.location.reload()}>Повторить</button>
      </p>
    );
  }
  return auth ? children : <Navigate to="/login?mode=register" replace />;
}

// Форма входа: вошедшему она не нужна.
export function GuestOnly({ children }) {
  const auth = useSession();
  if (auth === null) return null;
  return auth === true ? <Navigate to="/cabinet" replace /> : children;
}
