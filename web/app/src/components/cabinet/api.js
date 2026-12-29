// GET без тела, POST с JSON. Без входа отправляет на /login.
export async function api(url, body) {
  const res = await fetch(url, body && {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (res.status === 401) {
    window.location.assign('/login');
    return new Promise(() => {});
  }
  const data = await res.json().catch(() => null);
  if (!res.ok || !data) throw new Error(data?.error || 'Сервер не отвечает. Попробуйте позже.');
  return data;
}

export const formatDate = (seconds) =>
  new Date(seconds * 1000).toLocaleDateString('ru-RU', { timeZone: 'UTC' });
