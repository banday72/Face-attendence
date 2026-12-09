"use client";

import { useEffect, useRef, useState } from "react";

interface ScrollMarker {
  id: string;
  label: string;
  progress: number;
}

const clamp = (value: number, min: number, max: number) =>
  Math.min(max, Math.max(min, value));

export function ScrollGlass() {
  const waterRef = useRef<HTMLDivElement>(null);
  const [progress, setProgress] = useState(0);
  const [markers, setMarkers] = useState<ScrollMarker[]>([]);

  useEffect(() => {
    let frame = 0;
    let reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let lastScrollY = window.scrollY;
    let lastTime = performance.now();
    let waterProgress = 0;
    let slosh = 0;

    const scrollMetrics = () => {
      const maxScroll = Math.max(
        0,
        document.documentElement.scrollHeight - window.innerHeight,
      );
      return {
        maxScroll,
        progress: maxScroll ? clamp(window.scrollY / maxScroll, 0, 1) : 0,
      };
    };

    const refreshMarkers = () => {
      const { maxScroll } = scrollMetrics();
      const headings = Array.from(
        document.querySelectorAll<HTMLElement>("main h1, main h2, main h3"),
      ).filter((heading) => heading.textContent?.trim() && heading.getClientRects().length);
      const markerCount = Math.min(5, headings.length);
      const nextMarkers: ScrollMarker[] = [];

      for (let index = 0; index < markerCount; index += 1) {
        const headingIndex =
          markerCount === 1
            ? 0
            : Math.round((index * (headings.length - 1)) / (markerCount - 1));
        const heading = headings[headingIndex];
        const id = String(headingIndex);
        const position = heading.getBoundingClientRect().top + window.scrollY;
        heading.dataset.liquidSection = id;
        nextMarkers.push({
          id,
          label: heading.textContent?.trim().replace(/\s+/g, " ") || "Section",
          progress: maxScroll ? clamp(position / maxScroll, 0, 1) : 0,
        });
      }

      setMarkers(nextMarkers);
    };

    const update = (timestamp: number) => {
      frame = 0;
      const { progress: targetProgress } = scrollMetrics();
      const scrollY = window.scrollY;
      const deltaTime = clamp((timestamp - lastTime) / 1000, 0.016, 0.1);
      const scrollDelta = scrollY - lastScrollY;

      if (reducedMotion) {
        waterProgress = targetProgress;
        slosh = 0;
      } else {
        if (scrollDelta) {
          const velocity =
            scrollDelta / (deltaTime * Math.max(window.innerHeight, 600));
          slosh = clamp(slosh * 0.55 + velocity * 0.28, -1, 1);
        } else {
          slosh *= Math.exp(-deltaTime * 5);
        }
        waterProgress +=
          (targetProgress - waterProgress) * (1 - Math.exp(-deltaTime * 9));
      }

      const water = waterRef.current;
      if (water) {
        water.style.setProperty("--water-depth", `${waterProgress * 100}%`);
        water.style.setProperty("--water-slosh", `${slosh}`);
        water.style.setProperty("--water-shift", `${slosh * 14}px`);
        water.style.setProperty("--water-tilt", `${slosh * 1.6}deg`);
        water.style.setProperty(
          "--water-amplitude",
          `${1 + targetProgress * 0.18 + Math.abs(slosh) * 0.65}`,
        );
      }

      setProgress((current) => {
        const next = Math.round(targetProgress * 100);
        return current === next ? current : next;
      });

      lastScrollY = scrollY;
      lastTime = timestamp;

      if (
        !reducedMotion &&
        (Math.abs(targetProgress - waterProgress) > 0.001 || Math.abs(slosh) > 0.005)
      ) {
        frame = window.requestAnimationFrame(update);
      }
    };

    const scheduleUpdate = () => {
      if (!frame) frame = window.requestAnimationFrame(update);
    };
    const handleMotionChange = (event: MediaQueryListEvent) => {
      reducedMotion = event.matches;
      scheduleUpdate();
    };

    refreshMarkers();
    scheduleUpdate();

    const main = document.querySelector("main");
    const contentObserver = new MutationObserver(() => {
      refreshMarkers();
      scheduleUpdate();
    });
    if (main) {
      contentObserver.observe(main, {
        childList: true,
        characterData: true,
        subtree: true,
      });
    }

    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    const handleResize = () => {
      refreshMarkers();
      scheduleUpdate();
    };
    motionQuery.addEventListener("change", handleMotionChange);
    window.addEventListener("scroll", scheduleUpdate, { passive: true });
    window.addEventListener("wheel", scheduleUpdate, { passive: true });
    window.addEventListener("resize", handleResize);

    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      contentObserver?.disconnect();
      motionQuery.removeEventListener("change", handleMotionChange);
      window.removeEventListener("scroll", scheduleUpdate);
      window.removeEventListener("wheel", scheduleUpdate);
      window.removeEventListener("resize", handleResize);
    };
  }, []);

  let activeMarker: ScrollMarker | undefined;
  for (const marker of markers) {
    if (marker.progress * 100 <= progress) activeMarker = marker;
  }

  const jumpToMarker = (id: string) => {
    const heading = document.querySelector<HTMLElement>(
      `[data-liquid-section="${id}"]`,
    );
    heading?.scrollIntoView({
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "auto"
        : "smooth",
      block: "start",
    });
  };

  return (
    <>
      <div ref={waterRef} className="scroll-water" aria-hidden="true">
        <div className="scroll-water__fill">
          <div className="scroll-water__surface">
            <svg
              className="scroll-water__wave scroll-water__wave--back"
              viewBox="0 0 1440 120"
              preserveAspectRatio="none"
            >
              <path d="M0 64 C180 8 360 112 540 64 S900 112 1080 64 S1260 8 1440 64 V120 H0Z" />
            </svg>
            <svg
              className="scroll-water__wave scroll-water__wave--front"
              viewBox="0 0 1440 120"
              preserveAspectRatio="none"
            >
              <path d="M0 54 C180 108 360 2 540 54 S900 2 1080 54 S1260 108 1440 54 V120 H0Z" />
            </svg>
            <span className="scroll-water__specular" />
          </div>
          <div className="scroll-water__caustics" />
        </div>
      </div>

      <aside className="scroll-glass__hud" aria-label="Scroll progress and sections">
        <div className="scroll-glass__heading">
          <span>LIQUID LEVEL</span>
          <strong>{progress}%</strong>
        </div>
        <div
          className="scroll-glass__track"
          role="progressbar"
          aria-label="Page scroll progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress}
        >
          <span className="scroll-glass__track-fill" style={{ width: `${progress}%` }} />
          {markers.map((marker) => (
            <button
              key={marker.id}
              type="button"
              className="scroll-glass__marker"
              style={{ left: `${marker.progress * 100}%` }}
              aria-label={`Jump to ${marker.label}`}
              title={marker.label}
              onClick={() => jumpToMarker(marker.id)}
            />
          ))}
        </div>
        <div className="scroll-glass__section">
          <span>SECTION</span>
          <span title={activeMarker?.label || "Page start"}>
            {activeMarker?.label || "Page start"}
          </span>
        </div>
      </aside>
    </>
  );
}
