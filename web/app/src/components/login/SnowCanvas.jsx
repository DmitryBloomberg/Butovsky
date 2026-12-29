import { useEffect, useRef } from 'react';

export default function SnowCanvas() {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const parent = canvas.parentElement; // .auth-card
    const ctx = canvas.getContext('2d');
    const dpr = window.devicePixelRatio || 1;

    let width = 0, height = 0;
    let rafId;

    const resize = () => {
      const rect = parent.getBoundingClientRect();
      width = rect.width;
      height = rect.height;
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      canvas.style.width = width + 'px';
      canvas.style.height = height + 'px';
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(parent);

    // Состояние мыши + "снежный шар"
    const mouse = {
      x: -1000,
      y: -1000,
      active: false,
      ballSize: 0,        // размер шара в "единицах"
      lastMoveTime: 0,
    };

    class Flake {
      constructor(initial) {
        this.init(initial);
      }
      init(initial) {
        this.x = Math.random() * width;
        this.y = initial ? Math.random() * height : -5;
        this.r = 1 + Math.random() * 2.2;
        this.vx = (Math.random() - 0.5) * 0.6;
        this.vy = 0.4 + Math.random() * 1.1;
        this.opacity = 0.35 + Math.random() * 0.55;
        this.phase = Math.random() * Math.PI * 2;
        this.sway = 0.3 + Math.random() * 0.8;
        this.collected = false;
      }
      update() {
        // Плавное покачивание
        this.phase += 0.015;
        this.x += this.vx + Math.sin(this.phase) * this.sway;
        this.y += this.vy;

        // Притяжение к курсору
        if (mouse.active) {
          const dx = mouse.x - this.x;
          const dy = mouse.y - this.y;
          const dist = Math.hypot(dx, dy);
          const pullRadius = 170;

          if (dist < pullRadius && dist > 0.1) {
            const strength = 1 - dist / pullRadius;
            const force = strength * strength * 1.8;
            this.vx += (dx / dist) * force;
            this.vy += (dy / dist) * force;
          }

          // Поглощение снежинки шаром
          const ballR = Math.sqrt(mouse.ballSize) * 2.2 + 6;
          if (dist < ballR) {
            this.collected = true;
            mouse.ballSize = Math.min(mouse.ballSize + this.r * 0.5, 400);
          }
        }

        // Трение
        this.vx *= 0.94;
        if (this.vy < 0.3) this.vy = 0.3;

        // Возврат наверх при вылете за низ
        if (this.y > height + 10) this.init(false);
        if (this.x < -15) this.x = width + 15;
        if (this.x > width + 15) this.x = -15;
      }
      draw(ctx) {
        ctx.beginPath();
        ctx.arc(this.x, this.y, this.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(255,255,255,${this.opacity})`;
        ctx.fill();
      }
    }

    const flakes = [];
    const initialCount = Math.min(
      220,
      Math.max(80, Math.floor((width * height) / 4500))
    );
    for (let i = 0; i < initialCount; i++) flakes.push(new Flake(true));

    // Слушатели на родителе (canvas с pointer-events: none их пропускает)
    const onMove = (e) => {
      const rect = canvas.getBoundingClientRect();
      mouse.x = e.clientX - rect.left;
      mouse.y = e.clientY - rect.top;
      mouse.active = true;
      mouse.lastMoveTime = performance.now();
    };
    const onLeave = () => { mouse.active = false; };

    parent.addEventListener('mousemove', onMove);
    parent.addEventListener('mouseleave', onLeave);

    let lastTime = performance.now();
    const loop = (now) => {
      lastTime = now;

      ctx.clearRect(0, 0, width, height);

      // 1. "Сугроб" в верхней части контейнера (всегда виден)
      drawTopPile(ctx, width, now);

      // 2. Тайное таяние снежного шара
      if (mouse.active && now - mouse.lastMoveTime > 250) {
        mouse.ballSize *= 0.97;
      }
      if (!mouse.active) {
        mouse.ballSize *= 0.93;
      }
      if (mouse.ballSize < 0.1) mouse.ballSize = 0;

      // 3. Снежинки
      for (const f of flakes) {
        f.update();
        if (!f.collected) f.draw(ctx);
      }
      // Утилизируем "съеденные" снежинки
      for (let i = flakes.length - 1; i >= 0; i--) {
        if (flakes[i].collected) flakes[i].init(false);
      }

      // 4. Снежный шар под курсором
      if (mouse.active && mouse.ballSize > 1) {
        const r = Math.sqrt(mouse.ballSize) * 2.2 + 4;
        const g = ctx.createRadialGradient(
          mouse.x - r * 0.3, mouse.y - r * 0.3, 0,
          mouse.x, mouse.y, r
        );
        g.addColorStop(0, 'rgba(255,255,255,0.98)');
        g.addColorStop(0.6, 'rgba(240,246,255,0.9)');
        g.addColorStop(1, 'rgba(200,220,255,0.4)');

        ctx.beginPath();
        ctx.arc(mouse.x, mouse.y, r, 0, Math.PI * 2);
        ctx.fillStyle = g;
        ctx.fill();

        // Блик
        ctx.beginPath();
        ctx.arc(
          mouse.x - r * 0.35,
          mouse.y - r * 0.35,
          r * 0.22,
          0,
          Math.PI * 2
        );
        ctx.fillStyle = 'rgba(255,255,255,0.95)';
        ctx.fill();
      }

      rafId = requestAnimationFrame(loop);
    };
    rafId = requestAnimationFrame(loop);

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      parent.removeEventListener('mousemove', onMove);
      parent.removeEventListener('mouseleave', onLeave);
    };
  }, []);

  return <canvas ref={canvasRef} className="snow-canvas" aria-hidden="true" />;
}

/* Волнистый "сугроб" у верхнего края карточки */
function drawTopPile(ctx, width, now) {
  const pileHeight = 28;

  const grad = ctx.createLinearGradient(0, 0, 0, pileHeight);
  grad.addColorStop(0, 'rgba(255,255,255,0.9)');
  grad.addColorStop(0.5, 'rgba(255,255,255,0.35)');
  grad.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = grad;

  ctx.beginPath();
  ctx.moveTo(0, 0);
  for (let x = 0; x <= width; x += 12) {
    const y =
      pileHeight * 0.35 +
      Math.sin(x * 0.045 + now * 0.0015) * 5 +
      Math.sin(x * 0.12 + 1.3) * 3;
    ctx.lineTo(x, y);
  }
  ctx.lineTo(width, 0);
  ctx.closePath();
  ctx.fill();

  // Искры-блёстки
  for (let i = 0; i < 24; i++) {
    const sx = (i * 89.7) % width;
    const baseY = 3 + Math.sin(i * 2.1) * 4;
    const twinkle = 0.35 + 0.65 * Math.abs(Math.sin(now * 0.0025 + i * 1.7));
    ctx.fillStyle = `rgba(255,255,255,${twinkle})`;
    ctx.beginPath();
    ctx.arc(sx, Math.max(2, baseY + 6), 1.3, 0, Math.PI * 2);
    ctx.fill();
  }
}