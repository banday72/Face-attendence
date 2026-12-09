"use client";

import { useEffect, useState } from "react";

export function ScrollGlass() {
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
      className="scroll-glass fixed bottom-5 right-4 z-30 flex flex-col items-center gap-1.5 sm:bottom-7 sm:right-6"
    >
      <div className="scroll-glass__vessel" aria-hidden="true">
        <div className="scroll-glass__water" style={{ height: `${progress}%` }}>
          <span className="scroll-glass__wave scroll-glass__wave--front" />
          <span className="scroll-glass__wave scroll-glass__wave--back" />
        </div>
        <span className="scroll-glass__shine" />
      </div>
      <span className="text-[10px] font-semibold tabular-nums text-muted-foreground">
        {progress}%
      </span>
    </div>
  );
}
