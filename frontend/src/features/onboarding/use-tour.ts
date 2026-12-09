"use client";

import { useCallback, useEffect, useRef } from "react";

import { useGuideMutations, useGuides, type GuideKey } from "./use-onboarding";

export type TourStep = {
  /** The value of the `data-tour` attribute of the element to highlight. */
  target: string;
  title: string;
  text: string;
};

const DESKTOP = "(min-width: 768px)";

/**
 * A short guided tour (Driver.js). It starts by itself one time, on a desktop screen, when `ready`
 * is true. `start()` opens it again at any time (the "?" button). Closing it marks it as seen.
 * A step whose element is not on the screen is skipped. Pass a constant `steps` array.
 */
export function useTour(key: GuideKey, steps: TourStep[], ready = true) {
  const guides = useGuides();
  const { mutate: markSeen } = useGuideMutations().markSeen;
  const running = useRef(false);

  const start = useCallback(async () => {
    if (running.current) return;
    const present = steps.filter((s) => document.querySelector(`[data-tour="${s.target}"]`));
    if (present.length === 0) return;
    running.current = true;
    // Load Driver.js only when a tour runs, so other pages stay small.
    const { driver } = await import("driver.js");
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const tour = driver({
      showProgress: true,
      animate: !reduceMotion,
      smoothScroll: !reduceMotion,
      allowClose: true,
      overlayOpacity: 0.45,
      stagePadding: 6,
      stageRadius: 2,
      popoverClass: "neev-tour",
      nextBtnText: "Next",
      prevBtnText: "Back",
      doneBtnText: "Done",
      progressText: "{{current}} of {{total}}",
      steps: present.map((s) => ({
        element: `[data-tour="${s.target}"]`,
        popover: { title: s.title, description: s.text },
      })),
      onDestroyed: () => {
        running.current = false;
        markSeen(key);
      },
    });
    tour.drive();
  }, [key, markSeen, steps]);

  const seen = guides.data?.has(key);
  useEffect(() => {
    if (!ready || guides.isPending || guides.isError || seen) return;
    if (!window.matchMedia(DESKTOP).matches) return;
    // Wait one moment so that the screen is drawn before the first step.
    const timer = window.setTimeout(() => void start(), 600);
    return () => window.clearTimeout(timer);
  }, [ready, guides.isPending, guides.isError, seen, start]);

  return { start };
}
