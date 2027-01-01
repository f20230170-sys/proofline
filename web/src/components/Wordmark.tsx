import { useEffect, useRef } from "react";

// Sample the actual lettering once. Animate only while the pointer is nearby.
export function Brand() {
  const surface = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = surface.current!,
      ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    let raf = 0,
      alive = true,
      x = -100,
      y = 0,
      strength = 0,
      target = 0;
    let phase = 0;
    const points: number[][] = [];
    function paint() {
      if (!alive || !ctx) return;
      raf = 0;
      strength += (target - strength) * 0.22;
      phase = Math.min(1, phase + 0.027);
      ctx.clearRect(0, 0, 360, 96);
      for (const [a, b] of points) {
        const dx = a - x,
          dy = b - y,
          dist = Math.hypot(dx, dy),
          wave = Math.exp(-(((a - (phase * 520 - 80)) / 60) ** 2)),
          weight = strength * Math.max(0, 1 - dist / 92) ** 2;
        ctx.beginPath();
        ctx.fillStyle =
          wave * strength > 0.3
            ? "#ffffff"
            : strength > 0.1
              ? a < 180
                ? "#7ddaff"
                : "#bda8ff"
              : "#eff5ff";
        ctx.arc(
          a + dx * weight * 0.88,
          b + dy * weight * 0.88 - wave * 7 * strength,
          2.06 + weight * 0.55,
          0,
          Math.PI * 2,
        );
        ctx.fill();
      }
      if ((target && phase < 1) || Math.abs(strength - target) > 0.005)
        raf = requestAnimationFrame(paint);
    }
    function schedule() {
      if (!raf) raf = requestAnimationFrame(paint);
    }
    function move(e: PointerEvent) {
      if (reduced.matches || e.pointerType === "touch") return;
      const rect = canvas.getBoundingClientRect();
      x = ((e.clientX - rect.left) * 360) / rect.width;
      y = ((e.clientY - rect.top) * 96) / rect.height;
      if (!target) phase = 0;
      target = 1;
      schedule();
    }
    function reset() {
      target = 0;
      schedule();
    }
    document.fonts.load("850 80px Inter").then(() => {
      if (!alive) return;
      ctx.font = "850 80px Inter";
      ctx.letterSpacing = "-3px";
      ctx.fillText("Proofline", 6, 77, 348);
      const pixels = ctx.getImageData(0, 0, 360, 96).data;
      for (let b = 2; b < 96; b += 5)
        for (let a = 2; a < 360; a += 5)
          if (pixels[(b * 360 + a) * 4 + 3] > 100) points.push([a, b]);
      if (!points.length || reduced.matches) return;
      paint();
      canvas.classList.add("drawn");
      canvas.addEventListener("pointerenter", move);
      canvas.addEventListener("pointermove", move);
      canvas.addEventListener("pointerleave", reset);
    });
    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      canvas.removeEventListener("pointerenter", move);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerleave", reset);
    };
  }, []);
  return (
    <div className="logo">
      <canvas width={360} height={96} ref={surface} aria-hidden="true" />
      <span>Proofline</span>
    </div>
  );
}
