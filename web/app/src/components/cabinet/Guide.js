const STEPS = [
  'Установите Happ или INCY из App Store или Google Play.',
  'Скопируйте ключ в разделе «Мой ключ».',
  'В приложении нажмите ➕ и выберите «Вставить из буфера обмена».',
  'Выберите сервер и нажмите кнопку включения.',
];

export default function Guide() {
  return (
    <div className="cab-card">
      <ol>{STEPS.map((step) => <li key={step}>{step}</li>)}</ol>
    </div>
  );
}
