import { useEffect, useMemo, useState } from 'react';
import './style.css';
import { useLocation, useNavigate } from 'react-router-dom';
import { checkSession } from '../auth/session';
import kyltLogo from './kylt.png';

const CHANNEL_URL = 'https://t.me/ButovskyLive';
const NOTICE_TEXT = 'Основной функционал представлен в нашем боте';

const plans = [
  ['1 месяц', '100 ₽'],
  ['3 месяца', '290 ₽'],
  ['6 месяцев', '550 ₽'],
  ['1 год', '990 ₽'],
];

const features = [
  ['Шифрование', 'Трафик между вашим устройством и VPN-сервером зашифрован. Даже в открытом Wi-Fi кафе или аэропорта посторонним сложнее увидеть, что вы делаете.'],
  ['Один клик', 'Не нужно разбираться в настройках. Добавьте ключ в приложение, нажмите кнопку, и соединение установлено.'],
  ['Все устройства', 'Пользуйтесь на телефоне, ноутбуке и планшете: дома, в дороге, на учёбе и в поездках.'],
  ['Скрытый IP', 'Сайты видят адрес VPN-сервера вместо вашего, поэтому определить ваше местоположение по IP становится труднее.'],
];

const faq = [
  ['Поможет ли VPN обойти блокировки?', 'Для этого сервис и создан. Но способы блокировки меняются, поэтому доступ ко всем сайтам в любой сети гарантировать нельзя.'],
  ['Что такое VPN?', 'Это защищённый туннель между вашим устройством и сервером. Ваши запросы идут в интернет через него.'],
  ['Замедлится ли интернет?', 'Небольшая потеря скорости возможна: она зависит от расстояния до сервера и качества вашей сети.'],
  ['Делает ли VPN меня полностью анонимным?', 'Нет. VPN скрывает IP и шифрует трафик до сервера, но сайты могут узнавать вас по аккаунтам и cookie.'],
];

const steps = ['Выберите тариф', 'Установите приложение', 'Нажмите «Подключить»'];

export default function Home() {
  const navigate = useNavigate();
  const { key: entry } = useLocation();
  const [on, setOn] = useState(false);
  const [notice, setNotice] = useState(true);

  // Вошедшего клиента при заходе на сайт сразу отправляем в кабинет.
  // Переходы внутри сайта (например, «На главную») не перенаправляются.
  useEffect(() => {
    if (entry !== 'default') return;
    let alive = true;
    checkSession()
      .then((auth) => alive && auth && navigate('/cabinet', { replace: true }))
      .catch(() => {}); // сервер не ответил: остаёмся на главной
    return () => { alive = false; };
  }, [entry, navigate]);

  // Снежинки: генерируются один раз
  const snow = useMemo(
    () =>
      Array.from({ length: 70 }, (_, i) => ({
        id: i,
        style: {
          left: `${Math.random() * 100}%`,
          width: `${3 + Math.random() * 7}px`,
          height: `${3 + Math.random() * 7}px`,
          animationDuration: `${6 + Math.random() * 12}s`,
          animationDelay: `-${Math.random() * 10}s`,
          '--drift': `${(Math.random() - 0.5) * 200}px`,
          opacity: 0.4 + Math.random() * 0.6,
        },
      })),
    []
  );

  // Блоки плавно появляются при прокрутке
  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && e.target.classList.add('visible')),
      { threshold: 0.2 }
    );
    document.querySelectorAll('.reveal').forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  return (
    <div className={on ? 'vpn on' : 'vpn'}>
      <div className="snow" aria-hidden="true">
        {snow.map(({ id, style }) => (
          <span key={id} style={style} />
        ))}
      </div>

      {notice && (
        <div className="toast" role="status">
          <p><i className='bx bx-error'></i> {NOTICE_TEXT}</p>
          <button onClick={() => setNotice(false)} aria-label="Закрыть">×</button>
        </div>
      )}

      <header>
        <b>Butovsky</b>
        <nav>
          <a href="#features">Возможности</a>
          <a href="#start">Как начать</a>
          <button className="bth_login" onClick={() => navigate('/cabinet')}>Подключиться</button>
        </nav>
      </header>

      <section className="hero">
        <div>
          <h1>Интернет без блокировок</h1>
          <p>Butovsky VPN помогает открывать заблокированные сайты и сервисы и шифрует соединение.</p>
          <p>Работайте, учитесь и общайтесь спокойно, где бы вы ни были. Подключение занимает пару минут, а дальше всё делается одной кнопкой.</p>
          <a className="btn" href="#start">Начать</a>
        </div>

        <div className="portal">
          <i /><i /><i />
          <div className="planet" role="img" aria-label="Планета Земля" />
          <div className="orbit"><span /></div>
          <button onClick={() => setOn(!on)} aria-pressed={on}>
            {on ? 'Защищено' : 'Подключить'}
          </button>
          <small>Демонстрация кнопки</small>
        </div>
      </section>

      <section id="about" className="reveal">
        <h2>Зачем нужен Butovsky</h2>
        <p>Нужные сайты, видео и сервисы могут быть недоступны из-за блокировок. Butovsky направляет соединение через сервер за пределами ограничений, чтобы вернуть к ним доступ.</p>
        <p>Каждый день мы пользуемся чужими сетями: в кафе, гостинице, торговом центре или метро. Мы не знаем, кто настроил такую сеть и кто к ней подключён. Butovsky VPN добавляет слой защиты между вами и этой сетью.</p>
        <p>Мы хотим, чтобы защита была простой: без сложных терминов и долгих инструкций. Выберите срок, подключитесь и занимайтесь своими делами.</p>
      </section>

      <section id="features" className="grid">
        {features.map(([title, text], i) => (
          <article key={title} className="reveal" style={{ transitionDelay: `${i * 150}ms` }}>
            <h3>{title}</h3>
            <p>{text}</p>
          </article>
        ))}
      </section>

      <section id="start">
        <h2 className="reveal">Три шага до подключения</h2>
        <ol>
          {steps.map((s, i) => (
            <li key={s} className="reveal" style={{ transitionDelay: `${i * 200}ms` }}>{s}</li>
          ))}
        </ol>
      </section>

      <section id="plans">
        <h2 className="reveal">Тарифы</h2>
        <div className="grid">
          {plans.map(([period, price]) => (
            <article key={period} className="reveal">
              <h3>{period}</h3>
              <p className="price">{price}</p>
              <a className="btn" onClick={() => navigate('/panel')}>Выбрать</a>
            </article>
          ))}
        </div>
      </section>

      <section id="faq" className="reveal">
        <h2>Частые вопросы</h2>
        {faq.map(([q, a]) => (
          <details key={q}>
            <summary>{q}</summary>
            <p>{a}</p>
          </details>
        ))}
      </section>

      <section id="channel" className="reveal">
        <h2>У нас есть свой канал</h2>
        <p>Новости сервиса, обновления и акции Butovsky VPN.</p>
        <a className="btn" href={CHANNEL_URL} target="_blank" rel="noreferrer">Перейти в канал</a>
      </section>

      <section id="partner" className="reveal">
        <h2>Сотрудничество</h2>
        <article className="partner-card">
          <img className="partner-logo" src={kyltLogo} alt="Логотип КУЛЬТ" />
          <div>
            <h3>КУЛЬТ, мастерская красоты</h3>
            <p>Наш партнёр: перманентный макияж, контурная пластика и косметология.</p>
            <a className="btn" href="https://kylt.butovsky.xyz" target="_blank" rel="noreferrer">Услуги салона</a>
          </div>
        </article>
      </section>

      <footer>© {new Date().getFullYear()} Butovsky VPN</footer>
    </div>
  );
}