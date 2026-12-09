"use client";

import { useEffect, useState } from "react";

export function ScrollWater() {
  const [progress, setProgress] = useState(0);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    let frame = 0;

    const updateProgress = () => {
      frame = 0;
      const maxScroll =
        document.documentElement.scrollHeight - window.innerHeight;
      setVisible(maxScroll > 24);
      setProgress(maxScroll > 0 ? Math.round((window.scrollY / maxScroll) * 100) : 0);
    };

    const scheduleUpdate = () => {
      if (!frame) frame = window.requestAnimationFrame(updateProgress);
    };

    updateProgress();
    window.addEventListener("scroll", scheduleUpdate, { passive: true });
    window.addEventListener("resize", scheduleUpdate);

    return () => {
      window.removeEventListener("scroll", scheduleUpdate);
      window.removeEventListener("resize", scheduleUpdate);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, []);

  if (!visible) return null;

  return (
    <div
      role="progressbar"
      aria-label="Page scroll progress"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={progress}
      className="scroll-water"
    >
      <div className="scroll-water__fill" style={{ height: `${progress}%` }} aria-hidden="true">
        <svg
          className="scroll-water__waves scroll-water__waves--back"
          viewBox="0 0 1440 120"
          preserveAspectRatio="none"
        >
          <path d="M0 62 C180 10 360 112 540 62 S900 112 1080 62 S1260 10 1440 62 V120 H0Z" />
        </svg>
        <svg
          className="scroll-water__waves scroll-water__waves--front"
          viewBox="0 0 1440 120"
          preserveAspectRatio="none"
        >
          <path d="M0 54 C180 108 360 4 540 54 S900 4 1080 54 S1260 108 1440 54 V120 H0Z" />
        </svg>
      </div>
    </div>
  );
}
