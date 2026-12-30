// Спрашиваем сервер, действует ли cookie входа.
export async function checkSession() {
  const res = await fetch('/api/session');
  if (!res.ok) throw new Error('session');
  return (await res.json()).auth === true;
}
