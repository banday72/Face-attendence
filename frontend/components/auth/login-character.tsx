"use client";

import dynamic from "next/dynamic";
import { motion, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";

import {
  LOGIN_CHARACTER_FEEDBACK_EVENT,
  type CursorGaze,
  type LoginCharacterFeedback,
  type LoginCharacterMood,
} from "./login-character.types";

const LoginCharacterScene = dynamic(() => import("./login-character-scene"), {
  ssr: false,
});

const clamp = (value: number, min: number, max: number) =>
  Math.min(max, Math.max(min, value));

export function LoginCharacter() {
  const stageRef = useRef<HTMLDivElement>(null);
  const gaze = useRef<CursorGaze>({ x: 0, y: 0, active: false });
  const [mood, setMood] = useState<LoginCharacterMood>("idle");
  const [visible, setVisible] = useState(true);
  const reduceMotion = useReducedMotion();

  useEffect(() => {
    let hoveredMood: LoginCharacterMood | null = null;
    let feedbackMood: LoginCharacterMood | null = null;
    let focusFrame = 0;
    let nodTimer = 0;
    let feedbackTimer = 0;

    const activeMood = (): LoginCharacterMood | null => {
      const active = document.activeElement;
      if (active instanceof HTMLInputElement && active.id === "password") return "cover";
      if (active instanceof HTMLInputElement && active.id === "email") return "curious";
      if (active instanceof HTMLButtonElement && active.type === "submit") return "happy";
      return null;
    };

    const syncMood = () => {
      const nextMood = feedbackMood ?? activeMood() ?? hoveredMood ?? "idle";
      setMood((current) => (current === nextMood ? current : nextMood));
    };

    const pointerMove = (event: PointerEvent) => {
      const stage = stageRef.current;
      if (!stage) return;
      const bounds = stage.getBoundingClientRect();
      const centerX = bounds.left + bounds.width / 2;
      const centerY = bounds.top + bounds.height / 2;
      gaze.current.x = clamp((event.clientX - centerX) / (window.innerWidth / 2), -1.25, 1.25);
      gaze.current.y = clamp((centerY - event.clientY) / (window.innerHeight / 2), -1.15, 1.15);
      gaze.current.active = true;
    };

    const pointerLeaveViewport = (event: PointerEvent) => {
      if (event.pointerType === "touch") return;
      if (event.relatedTarget !== null) return;
      gaze.current.x = 0;
      gaze.current.y = 0;
      gaze.current.active = false;
    };

    const pointerOver = (event: PointerEvent) => {
      if (!(event.target instanceof Element)) return;
      const target = event.target;
      if (target.closest('button[type="submit"]')) hoveredMood = "happy";
      else if (target instanceof HTMLInputElement && ["email", "password"].includes(target.id)) {
        hoveredMood = "curious";
      }
      syncMood();
    };

    const pointerOut = (event: PointerEvent) => {
      if (!(event.target instanceof Element)) return;
      const target = event.target;
      if (
        target.closest('button[type="submit"]') ||
        (target instanceof HTMLInputElement && ["email", "password"].includes(target.id))
      ) {
        hoveredMood = null;
        syncMood();
      }
    };

    const focusOut = () => {
      window.cancelAnimationFrame(focusFrame);
      focusFrame = window.requestAnimationFrame(syncMood);
    };
    const submitAttempt = (event: Event) => {
      if (!(event.target instanceof HTMLFormElement) || !event.target.querySelector("#email")) {
        return;
      }

      window.clearTimeout(nodTimer);
      setMood("nod");
      nodTimer = window.setTimeout(syncMood, 520);
    };
    const formFeedback = (event: Event) => {
      const feedback = (event as CustomEvent<LoginCharacterFeedback>).detail;
      feedbackMood =
        feedback === "success"
          ? "celebrate"
          : feedback === "failure"
            ? "angry"
            : "concerned";
      window.clearTimeout(feedbackTimer);
      feedbackTimer = window.setTimeout(() => {
        feedbackMood = null;
        syncMood();
      }, feedback === "success" ? 850 : 1100);
      syncMood();
    };
    const fieldInput = (event: Event) => {
      if (
        event.target instanceof HTMLInputElement &&
        ["email", "password"].includes(event.target.id)
      ) {
        window.clearTimeout(feedbackTimer);
        feedbackMood = null;
        syncMood();
      }
    };
    const visibilityChange = () => setVisible(!document.hidden);
    const windowBlur = () => {
      gaze.current.x = 0;
      gaze.current.y = 0;
      gaze.current.active = false;
    };

    window.addEventListener("pointermove", pointerMove, { passive: true });
    window.addEventListener("pointerdown", pointerMove, { passive: true });
    window.addEventListener("pointerout", pointerLeaveViewport);
    window.addEventListener("blur", windowBlur);
    document.addEventListener("pointerover", pointerOver);
    document.addEventListener("pointerout", pointerOut);
    document.addEventListener("focusin", syncMood);
    document.addEventListener("focusout", focusOut);
    document.addEventListener("submit", submitAttempt);
    document.addEventListener(LOGIN_CHARACTER_FEEDBACK_EVENT, formFeedback);
    document.addEventListener("input", fieldInput);
    document.addEventListener("visibilitychange", visibilityChange);

    return () => {
      window.clearTimeout(nodTimer);
      window.clearTimeout(feedbackTimer);
      window.cancelAnimationFrame(focusFrame);
      window.removeEventListener("pointermove", pointerMove);
      window.removeEventListener("pointerdown", pointerMove);
      window.removeEventListener("pointerout", pointerLeaveViewport);
      window.removeEventListener("blur", windowBlur);
      document.removeEventListener("pointerover", pointerOver);
      document.removeEventListener("pointerout", pointerOut);
      document.removeEventListener("focusin", syncMood);
      document.removeEventListener("focusout", focusOut);
      document.removeEventListener("submit", submitAttempt);
      document.removeEventListener(LOGIN_CHARACTER_FEEDBACK_EVENT, formFeedback);
      document.removeEventListener("input", fieldInput);
      document.removeEventListener("visibilitychange", visibilityChange);
    };
  }, []);

  const initialAnimation = reduceMotion ? false : { opacity: 0, y: 14, scale: 0.96 };

  return (
    <motion.div
      ref={stageRef}
      className="login-character-stage"
      initial={initialAnimation}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: reduceMotion ? 0 : 0.7, ease: [0.22, 1, 0.36, 1] }}
      data-mood={mood}
      aria-hidden="true"
    >
      <LoginCharacterScene gaze={gaze} mood={mood} visible={visible} />
    </motion.div>
  );
}
