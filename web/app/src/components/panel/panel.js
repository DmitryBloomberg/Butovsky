import { useState, useRef } from 'react';
import './style.css';
import logo from './logo.png'

const CHECK = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
       strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
    <path d="M20 6 9 17l-5-5" />
  </svg>
);

const BASE_FEATS = [
  'Безлимитный трафик',
  'До 5 устройств',
  'Серверы в 40+ странах',
];

const PLAN_DETAILS = {
  '1 месяц':  { per: '100 ₽ за месяц', discount: null,  feats: BASE_FEATS },
  '3 месяца': { per: '≈ 97 ₽ за месяц', discount: 'Выгода 3%',
                feats: ['Всё из «1 месяца»', 'Приоритетные серверы', 'Поддержка 24/7'] },
  '6 месяцев':{ per: '≈ 92 ₽ за месяц', discount: 'Выгода 8%', popular: true,
                feats: ['Всё из «3 месяцев»', 'Выделенный IP в подарок', 'Защита от DDoS'] },
  '1 год':    { per: '≈ 82 ₽ за месяц', discount: 'Выгода 18%',
                feats: ['Всё из «6 месяцев»', 'Максимальная скорость', 'Личный менеджер'] },
};

const plans = [
  ['1 месяц', '100 ₽'],
  ['3 месяца', '290 ₽'],
  ['6 месяцев', '550 ₽'],
  ['1 год', '990 ₽'],
];

const PAYMENT_METHODS = [
  { id: 'sbp', title: 'СБП', desc: 'Комиссия 8%' },
  { id: 'card', title: 'Через поддержку', desc: 'Комиссия платежной системы 0%' },
  { id: 'crypto', title: 'Криптовалюта', desc: 'Комиссия 5%' },
];

function splitPrice(str) {
  const [amount, currency = '₽'] = str.split(' ');
  return { amount, currency };
}

export default function PricingPanel({ onSelect, onPurchase }) {
  // По умолчанию выбираем популярный тариф «6 месяцев»
  const [selected, setSelected] = useState('6 месяцев');
  const [contact, setContact] = useState('');
  const [paymentMethod, setPaymentMethod] = useState('sbp');
  const [promo, setPromo] = useState('');
  const [agreed, setAgreed] = useState(true);
  const [status, setStatus] = useState('idle'); // 'idle' | 'loading' | 'success'
  const [error, setError] = useState('');

  const checkoutRef = useRef(null);

  const activePlan = plans.find(([term]) => term === selected) || plans[2];
  const [activeTerm, activePrice] = activePlan;
  const activeDetails = PLAN_DETAILS[activeTerm] ?? {};

  const handleChoose = (term, price, shouldScroll = false) => {
    setSelected(term);
    setStatus('idle');
    setError('');
    onSelect?.({ term, price });

    if (shouldScroll && checkoutRef.current) {
      checkoutRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!agreed) {
      setError('Необходимо принять условия оферты');
      return;
    }
    setError('');
    setStatus('loading');
    const res = await fetch('/api/buy', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ term: activeTerm }),
    });
    if (res.status === 401) return window.location.assign('/login');
    const data = await res.json().catch(() => ({}));
    if (res.ok) return window.location.assign(data.url);
    setStatus('idle');
    setError(data.error || 'Не удалось создать платёж');
  };

  return (
    <section className="pricing">
      <div className="glow glow-primary" />
      <div className="glow glow-accent" />
      <div className='logo'>
        <h1><img src={logo} alt="Butovsky logo" className="logo-img" /> Butovsky</h1>
      </div>
      <header className="pricing-head">
        <span className="pricing-eyebrow">Быстро · Приватно · Без логов</span>
        <h1>Выберите свой <em>тариф VPN</em></h1>
        <p className="pricing-sub">
          Чем дольше период — тем выгоднее. Один аккаунт на все устройства,
          безлимитный трафик и серверы в 40+ странах.
        </p>
      </header>

      <div className="plans">
        {plans.map(([term, price]) => {
          const details = PLAN_DETAILS[term] ?? {};
          const { amount, currency } = splitPrice(price);
          const isPopular = Boolean(details.popular);
          const isSelected = selected === term;

          return (
            <article
              key={term}
              tabIndex={0}
              className={[
                'plan',
                isPopular && 'is-popular',
                isSelected && 'is-selected',
              ].filter(Boolean).join(' ')}
              onClick={() => handleChoose(term, price, false)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  handleChoose(term, price, true);
                }
              }}
            >
              {isPopular && <span className="badge">Хит</span>}

              <div className="plan-term">
                <span className="dot" />
                {term}
              </div>

              <div className="plan-price">
                {amount}<span className="cur">{currency}</span>
              </div>

              <div className="plan-per">{details.per}</div>

              {details.discount && (
                <div className="plan-discount">{details.discount}</div>
              )}

              <div className="plan-divider" />

              <ul className="plan-feats">
                {details.feats.map((f) => (
                  <li key={f}>{CHECK}{f}</li>
                ))}
              </ul>

              <button
                type="button"
                className="plan-btn"
                onClick={(e) => {
                  e.stopPropagation();
                  handleChoose(term, price, true);
                }}
              >
                {isSelected ? 'Выбрано ✓' : 'Подключить'}
              </button>
            </article>
          );
        })}
      </div>

      {/* ==========================================
          ФОРМА ОФОРМЛЕНИЯ ПОКУПКИ
         ========================================== */}
      <div className="checkout" ref={checkoutRef}>
        <div className="checkout-head">
          <h2>Оформление подписки</h2>
          <p>Ключ доступа и инструкция придут мгновенно после оплаты</p>
        </div>

        {status === 'success' ? (
          <div className="checkout-success">
            <div className="success-icon">{CHECK}</div>
            <h3>Заказ сформирован!</h3>
            <p>
              Тариф <b>«{activeTerm}»</b> ({activePrice}). Мы подготовили ссылку на оплату
              и отправили копию на <b>{contact}</b>.
            </p>
            <button
              type="button"
              className="plan-btn checkout-reset"
              onClick={() => setStatus('idle')}
            >
              Оформить ещё один ключ
            </button>
          </div>
        ) : (
          <form className="checkout-grid" onSubmit={handleSubmit} noValidate>
            <div className="checkout-fields">
              {/* 1. Быстрый переключатель тарифа */}
              <div className="field-group">
                <label className="field-label">1. Период подписки</label>
                <div className="term-pills" role="radiogroup" aria-label="Выбор тарифа">
                  {plans.map(([term, price]) => {
                    const active = selected === term;
                    return (
                      <button
                        key={term}
                        type="button"
                        role="radio"
                        aria-checked={active}
                        className={`term-pill ${active ? 'is-active' : ''}`}
                        onClick={() => handleChoose(term, price, false)}
                      >
                        <span className="pill-name">{term}</span>
                        <span className="pill-price">{price}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* 2. Контакт для получения ключа */}
              <div className="field-group">
                <label className="field-label" htmlFor="vpn-contact">
                  2. Куда отправить ключ доступа
                </label>
                <input
                  id="vpn-contact"
                  type="text"
                  className="field-input"
                  placeholder="name@example.com или @username в Telegram"
                  value={contact}
                  onChange={(e) => {
                    setContact(e.target.value);
                    if (error) setError('');
                  }}
                />
              </div>

              {/* 3. Способ оплаты */}
              <div className="field-group">
                <label className="field-label">3. Способ оплаты</label>
                <div className="pay-methods">
                  {PAYMENT_METHODS.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      className={`pay-card ${paymentMethod === m.id ? 'is-active' : ''}`}
                      onClick={() => setPaymentMethod(m.id)}
                    >
                      <span className="pay-title">{m.title}</span>
                      <span className="pay-desc">{m.desc}</span>
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Правая колонка: итоговый чек */}
            <aside className="checkout-summary">
              <div className="summary-row">
                <span>Выбранный тариф</span>
                <b>{activeTerm}</b>
              </div>
              <div className="summary-row">
                <span>Устройств</span>
                <span>До 5 одновременно</span>
              </div>
              {activeDetails.discount && (
                <div className="summary-row is-discount">
                  <span>Скидка за период</span>
                  <span>{activeDetails.discount}</span>
                </div>
              )}

              <div className="promo-box">
                <input
                  type="text"
                  className="field-input promo-input"
                  placeholder="Промокод (если есть)"
                  value={promo}
                  onChange={(e) => setPromo(e.target.value)}
                />
              </div>

              <div className="plan-divider" />

              <div className="summary-total">
                <span>К оплате</span>
                <span className="total-amount">{activePrice}</span>
              </div>

              <label className="agree-label">
                <input
                  type="checkbox"
                  checked={agreed}
                  onChange={(e) => {
                    setAgreed(e.target.checked);
                    if (error) setError('');
                  }}
                />
                <span>Согласен с условиями оферты и политикой конфиденциальности</span>
              </label>

              {error && <div className="checkout-error">{error}</div>}

              <button
                type="submit"
                className="plan-btn checkout-submit"
                disabled={status === 'loading'}
              >
                {status === 'loading' ? 'Создаём платёж...' : `Оплатить ${activePrice}`}
              </button>
            </aside>
          </form>
        )}
      </div>

      <div className="pricing-foot">
        {[
          'Оплата картой и СБП',
          'Возврат 7 дней',
          'Без логов и слежки',
          'Работает на всех устройствах',
        ].map((t) => (
          <span key={t} className="foot-chip">{t}</span>
        ))}
      </div>
    </section>
  );
}
