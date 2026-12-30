import { useState, useEffect, useRef } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import SnowCanvas from './SnowCanvas';
import './style.css';

export default function Login() {
  const [step, setStep] = useState(1); // 1 - почта, 2 - пароль, 3 - успех
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [params] = useSearchParams();
  // /login?mode=register открывает сразу регистрацию
  const [mode, setMode] = useState(params.get('mode') === 'register' ? 'register' : 'login');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const isRegister = mode === 'register';

  const switchMode = (next) => {
    setMode(next);
    setStep(1);
    setPassword('');
    setShow(false);
    setError('');
  };

  // Состояние реактивного взлета с галочкой при переходе на следующий шаг
  const [isLaunching, setIsLaunching] = useState(false);

  // Смещение взгляда за курсором мыши
  const [mouseOffset, setMouseOffset] = useState({ x: 0, y: 0 });
  const botRef = useRef(null);

  useEffect(() => {
    const handleMouseMove = (e) => {
      if (!botRef.current) return;
      const rect = botRef.current.getBoundingClientRect();
      const botCenterX = rect.left + rect.width / 2;
      const botCenterY = rect.top + rect.height * 0.4;

      const dx = e.clientX - botCenterX;
      const dy = e.clientY - botCenterY;
      const angle = Math.atan2(dy, dx);
      const distance = Math.min(Math.hypot(dx, dy) / 35, 7);

      setMouseOffset({
        x: Math.cos(angle) * distance,
        y: Math.sin(angle) * distance,
      });
    };

    window.addEventListener('mousemove', handleMouseMove);
    return () => window.removeEventListener('mousemove', handleMouseMove);
  }, []);

  const triggerStepTransition = (nextStep) => {
    setIsLaunching(true);
    setStep(nextStep);

    setTimeout(() => {
      setIsLaunching(false);
    }, 950);
  };

  // Определяем настроение и реплику робота
  const getCharacterState = () => {
    if (isLaunching) {
      return {
        mood: 'launch',
        text:
          step === 3
            ? (isRegister ? 'Поехали! Регистрация завершена!' : 'Поехали в кабинет!')
            : 'Принято! Летим на следующий этап!',
      };
    }

    // Этап 1: ввод почты — глаза открыты, робот следит за курсором
    if (step === 1) {
      if (email.includes('@') && email.includes('.')) {
        return {
          mood: 'happy',
          text: 'Отличная почта! Всё выглядит супер, жми «Далее».',
        };
      }
      if (email.length > 0) {
        return {
          mood: 'typing',
          text: 'Внимательно слежу... Не забудь символ @ и домен!',
        };
      }
      return {
        mood: 'idle',
        text:
          isRegister
            ? 'Привет, я Butovsky! Помогу тебе зарегистрироваться. Начнём?'
            : 'С возвращением! Введи почту от своего аккаунта.',
      };
    }

    // Этап 2: ввод пароля — робот закрывает глаза (веки)
    if (step === 2) {
      if (show) {
        return {
          mood: 'peek',
          text:
            'Ой! Пароль открыт. Я одним глазком — убедись, что вокруг никого!',
        };
      }
      if (password.length >= 8) {
        return {
          mood: 'eyes-closed',
          text:
            'Мощный пароль! Глаза закрыты, ничего не вижу — жми кнопку!',
        };
      }
      return {
        mood: 'eyes-closed',
        text: isRegister
          ? `Я закрыл глаза! Придумай пароль минимум из 8 символов (введено: ${password.length}).`
          : 'Я закрыл глаза! Вводи свой пароль.',
      };
    }

    return {
      mood: 'celebrate',
      text: isRegister ? 'Ура! Аккаунт создан.' : 'Ура! Вход выполнен.',
    };
  };

  const handleNext = async (e) => {
    e.preventDefault();
    setError('');
    if (step === 1 && email) {
      triggerStepTransition(2);
    } else if (step === 2 && password.length >= 8 && !busy) {
      setBusy(true);
      try {
        const res = await fetch('/api/auth', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mode, email, password }),
        });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          setError(data.error || 'Не получилось. Попробуйте позже.');
          return;
        }
        triggerStepTransition(3);
        setTimeout(() => window.location.assign('/cabinet'), 1500);
      } catch {
        setError('Нет связи с сервером. Попробуйте ещё раз.');
      } finally {
        setBusy(false);
      }
    }
  };

  const character = getCharacterState();

  const activeLook =
    isLaunching || character.mood === 'eyes-closed'
      ? { x: 0, y: 0 }
      : mouseOffset;

  return (
    <div
      className={`auth ${
        isLaunching || step === 3 ? 'auth-success-glow' : ''
      }`}
    >
      {/* Мягкое объёмное свечение на заднем фоне */}
      <div className="auth-glow glow-primary" aria-hidden="true" />
      <div className="auth-glow glow-accent" aria-hidden="true" />

      <h1 className='logo'>Butovsky Authentication</h1>

      <div className="auth-card">
        {/* Снежный слой поверх карточки */}
        <SnowCanvas />

        {/* Левая часть: поэтапная форма */}
        <form onSubmit={handleNext} className="auth-form">
          <div className="steps-indicator">
            <span className={step >= 1 ? 'active' : ''}>1</span>
            <div className={`line ${step >= 2 ? 'active' : ''}`} />
            <span className={step >= 2 ? 'active' : ''}>2</span>
            <div className={`line ${step >= 3 ? 'active' : ''}`} />
            <span className={step >= 3 ? 'active' : ''}>✓</span>
          </div>

          <h1>{isRegister ? 'Регистрация' : 'Вход'}</h1>

          {step < 3 && (
            <div className="mode-tabs" role="tablist">
              {[['login', 'Вход'], ['register', 'Регистрация']].map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={mode === id}
                  className={mode === id ? 'is-active' : ''}
                  onClick={() => switchMode(id)}
                >
                  {label}
                </button>
              ))}
            </div>
          )}

          {error && (
            <div className="auth-error" role="alert">
              {error}
              {error.includes('уже зарегистрирован') && (
                <button type="button" onClick={() => switchMode('login')}>Перейти ко входу</button>
              )}
              {error.includes('не найден') && (
                <button type="button" onClick={() => switchMode('register')}>Перейти к регистрации</button>
              )}
            </div>
          )}

          {step === 1 && (
            <div className="step-content">
              <label>
                Шаг 1. Почта
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  autoComplete="email"
                  required
                  autoFocus
                />
              </label>
              <button type="submit" className="btn-primary">
                Далее →
              </button>
            </div>
          )}

          {step === 2 && (
            <div className="step-content">
              <label>
                {isRegister ? 'Шаг 2. Придумайте пароль' : 'Шаг 2. Пароль'}
                <input
                  type={show ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Не меньше 8 символов"
                  autoComplete={isRegister ? 'new-password' : 'current-password'}
                  minLength={8}
                  required
                  autoFocus
                />
              </label>

              <div className="pass-meter">
                <div
                  className="pass-meter-fill"
                  style={{
                    width: `${Math.min((password.length / 8) * 100, 100)}%`,
                    background: password.length >= 8 ? '#4ade80' : '#ffb547',
                  }}
                />
              </div>

              <label className="check">
                <input
                  type="checkbox"
                  checked={show}
                  onChange={() => setShow(!show)}
                />
                Показать пароль
              </label>

              <div className="btn-group">
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => { setStep(1); setError(''); }}
                >
                  ← Назад
                </button>
                <button type="submit" className="btn-primary" disabled={busy}>
                  {isRegister ? 'Зарегистрироваться' : 'Войти'}
                </button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="step-content">
              <p className="success-text">
                <b>{email}</b>: открываем личный кабинет…
              </p>
            </div>
          )}

          <Link to="/">На главную</Link>
        </form>

        {/* Правая часть: детализированный персонаж */}
        <aside className="helper-side" aria-live="polite">
          <div key={character.text} className="speech-bubble">
            {character.text}
          </div>

          <div
            ref={botRef}
            className={`bot-wrapper mood-${character.mood} ${
              isLaunching ? 'is-launching' : ''
            }`}
          >
            <svg
              className="bot-svg"
              viewBox="0 0 220 245"
              width="190"
              height="215"
            >
              <defs>
                <linearGradient id="bodyGrad" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stopColor="#3c319c" />
                  <stop offset="100%" stopColor="#18134a" />
                </linearGradient>
                <linearGradient id="visorGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#090720" />
                  <stop offset="100%" stopColor="#161242" />
                </linearGradient>
                <linearGradient id="goldGrad" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stopColor="#ffd17c" />
                  <stop offset="100%" stopColor="#f59e0b" />
                </linearGradient>
                <radialGradient id="thrusterGlow" cx="50%" cy="15%" r="75%">
                  <stop
                    offset="0%"
                    stopColor={isLaunching ? '#4ade80' : '#ffb547'}
                    stopOpacity="0.95"
                  />
                  <stop offset="55%" stopColor="#7f6bff" stopOpacity="0.45" />
                  <stop offset="100%" stopColor="#7f6bff" stopOpacity="0" />
                </radialGradient>
              </defs>

              {/* Тень на полу */}
              <ellipse
                cx="110"
                cy="228"
                rx="46"
                ry="8"
                fill="#07051a"
                className="bot-shadow"
              />

              {/* Группа всего парящего/взлетающего тела */}
              <g className="bot-body-group">
                {/* Пламя реактивного двигателя снизу */}
                <ellipse
                  cx="110"
                  cy={isLaunching ? '206' : '195'}
                  rx={isLaunching ? '30' : '24'}
                  ry={isLaunching ? '38' : '22'}
                  fill="url(#thrusterGlow)"
                  className="thruster-flame"
                />

                {/* Туловище */}
                <path
                  d="M 75 142 L 145 142 L 136 185 Q 110 195 84 185 Z"
                  fill="url(#bodyGrad)"
                  stroke="#7f6bff"
                  strokeWidth="2.5"
                />
                {/* Нагрудный реактор */}
                <circle
                  cx="110"
                  cy="162"
                  r="11"
                  fill="#0d0b2e"
                  stroke="#7f6bff"
                  strokeWidth="2"
                />
                <circle
                  cx="110"
                  cy="162"
                  r="6"
                  fill={
                    isLaunching || character.mood === 'celebrate'
                      ? '#4ade80'
                      : '#ffb547'
                  }
                  className="core-pulse"
                />

                {/* Голова */}
                <g
                  className="bot-head"
                  style={{
                    transform: isLaunching
                      ? 'rotate(0deg)'
                      : `rotate(${activeLook.x * 0.9}deg)`,
                  }}
                >
                  {/* Антенна */}
                  <g className="bot-antenna">
                    <line
                      x1="110"
                      y1="32"
                      x2="110"
                      y2="55"
                      stroke="url(#goldGrad)"
                      strokeWidth="4"
                      strokeLinecap="round"
                    />
                    <circle
                      cx="110"
                      cy="28"
                      r="7"
                      fill={isLaunching ? '#4ade80' : 'url(#goldGrad)'}
                      className="antenna-beacon"
                    />
                  </g>

                  {/* Наушники */}
                  <rect
                    x="44"
                    y="78"
                    width="12"
                    height="36"
                    rx="6"
                    fill="url(#goldGrad)"
                  />
                  <rect
                    x="164"
                    y="78"
                    width="12"
                    height="36"
                    rx="6"
                    fill="url(#goldGrad)"
                  />

                  {/* Шлем */}
                  <rect
                    x="54"
                    y="54"
                    width="112"
                    height="84"
                    rx="28"
                    fill="url(#bodyGrad)"
                    stroke={isLaunching ? '#4ade80' : '#8b78ff'}
                    strokeWidth="3"
                  />

                  {/* Визор */}
                  <rect
                    x="66"
                    y="66"
                    width="88"
                    height="58"
                    rx="18"
                    fill="url(#visorGrad)"
                    stroke="#ffffff22"
                    strokeWidth="1.5"
                  />

                  {/* Блик на визоре */}
                  <path
                    d="M 76 72 Q 110 70 142 74"
                    stroke="#ffffff22"
                    strokeWidth="3"
                    fill="none"
                    strokeLinecap="round"
                  />

                  {/* СОДЕРЖИМОЕ ВИЗОРА */}
                  {isLaunching ? (
                    /* Эмоция ГАЛОЧКИ во время взлета при переходе на новый этап */
                    <g className="checkmark-emote">
                      <circle
                        cx="110"
                        cy="95"
                        r="22"
                        fill="#4ade8022"
                        stroke="#4ade8055"
                        strokeWidth="2"
                      />
                      <path
                        d="M 96 96 L 106 106 L 126 84"
                        stroke="#4ade80"
                        strokeWidth="6"
                        fill="none"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        className="checkmark-path"
                      />
                    </g>
                  ) : (
                    /* Лицо */
                    <g
                      style={{
                        transform: `translate(${activeLook.x}px, ${activeLook.y}px)`,
                        transition: 'transform 0.08s ease-out',
                      }}
                    >
                      {character.mood === 'eyes-closed' ? (
                        /* Закрытые глаза на этапе ввода пароля */
                        <g
                          stroke="#ffb547"
                          strokeWidth="4"
                          fill="none"
                          strokeLinecap="round"
                        >
                          <path d="M 79 90 Q 88 99 97 90" />
                          <path d="M 123 90 Q 132 99 141 90" />
                        </g>
                      ) : character.mood === 'peek' ? (
                        /* Подглядывание одним глазом при нажатии "Показать пароль" */
                        <g>
                          <circle cx="88" cy="92" r="9.5" fill="#ffb547" />
                          <circle
                            cx={88 + activeLook.x * 0.35}
                            cy={90 + activeLook.y * 0.35}
                            r="3.2"
                            fill="#ffffff"
                          />
                          <path
                            d="M 123 90 Q 132 99 141 90"
                            stroke="#ffb547"
                            strokeWidth="4"
                            fill="none"
                            strokeLinecap="round"
                          />
                        </g>
                      ) : character.mood === 'celebrate' ? (
                        <g
                          stroke="#4ade80"
                          strokeWidth="4"
                          fill="none"
                          strokeLinecap="round"
                        >
                          <path d="M 80 94 Q 88 82 96 94" />
                          <path d="M 124 94 Q 132 82 140 94" />
                        </g>
                      ) : (
                        <g className="bot-eyes">
                          {/* Левый глаз */}
                          <circle cx="88" cy="92" r="9.5" fill="#ffb547" />
                          <circle
                            cx={88 + activeLook.x * 0.35}
                            cy={90 + activeLook.y * 0.35}
                            r="3.2"
                            fill="#ffffff"
                          />

                          {/* Правый глаз */}
                          <circle cx="132" cy="92" r="9.5" fill="#ffb547" />
                          <circle
                            cx={132 + activeLook.x * 0.35}
                            cy={90 + activeLook.y * 0.35}
                            r="3.2"
                            fill="#ffffff"
                          />
                        </g>
                      )}

                      {/* Рот */}
                      {character.mood === 'celebrate' ? (
                        <path
                          d="M 96 106 Q 110 122 124 106 Z"
                          fill="#4ade80"
                        />
                      ) : character.mood === 'peek' ? (
                        <circle cx="110" cy="110" r="4.5" fill="#ffb547" />
                      ) : (
                        <path
                          d="M 98 108 Q 110 115 122 108"
                          stroke="#eeeaff"
                          strokeWidth="3"
                          fill="none"
                          strokeLinecap="round"
                        />
                      )}
                    </g>
                  )}
                </g>

                {/* ЛЕВАЯ РУКА */}
                <g className="arm-left">
                  <path
                    d="M 74 152 Q 42 145 28 122"
                    stroke="#7f6bff"
                    strokeWidth="9"
                    fill="none"
                    strokeLinecap="round"
                  />
                  <circle
                    cx="26"
                    cy="120"
                    r="9"
                    fill="url(#goldGrad)"
                    stroke="#0d0b2e"
                    strokeWidth="2"
                  />
                </g>

                {/* ПРАВАЯ РУКА */}
                <g className="arm-right">
                  <path
                    d="M 146 152 Q 178 145 192 122"
                    stroke="#7f6bff"
                    strokeWidth="9"
                    fill="none"
                    strokeLinecap="round"
                  />
                  <circle
                    cx="194"
                    cy="120"
                    r="9"
                    fill="url(#goldGrad)"
                    stroke="#0d0b2e"
                    strokeWidth="2"
                  />
                </g>
              </g>
            </svg>
          </div>
        </aside>
      </div>
    </div>
  );
}
