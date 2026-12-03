import jsQR from "jsqr";

import { QR_TOKEN_PREFIX } from "@/lib/constants";

const MAX_SCAN_DIMENSION = 960;
const SCAN_INTERVAL_MS = 120;

export function decodeQr(
  video: HTMLVideoElement,
  canvas: HTMLCanvasElement,
): string | null {
  if (!video.videoWidth || !video.videoHeight) return null;
  const scale = Math.min(
    1,
    MAX_SCAN_DIMENSION / Math.max(video.videoWidth, video.videoHeight),
  );
  const width = Math.round(video.videoWidth * scale);
  const height = Math.round(video.videoHeight * scale);
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) return null;
  context.drawImage(video, 0, 0, width, height);
  const image = context.getImageData(0, 0, width, height);
  const result = jsQR(image.data, image.width, image.height, {
    inversionAttempts: "attemptBoth",
  });
  return result?.data?.trim() ?? null;
}

export function startQrScanner(
  video: HTMLVideoElement,
  canvas: HTMLCanvasElement,
  onDetected: (payload: string) => void,
): () => void {
  let active = true;
  let frame = 0;
  let lastScanAt = 0;
  const tick = (timestamp: number) => {
    if (!active) return;
    if (timestamp - lastScanAt >= SCAN_INTERVAL_MS) {
      lastScanAt = timestamp;
      const payload = decodeQr(video, canvas);
      if (payload) {
        active = false;
        onDetected(payload);
        return;
      }
    }
    frame = window.requestAnimationFrame(tick);
  };
  frame = window.requestAnimationFrame(tick);
  return () => {
    active = false;
    window.cancelAnimationFrame(frame);
  };
}

export function cleanQrPayload(value: string): string {
  const cleaned = value.replace(/[\u200B-\u200D\uFEFF]/g, "").trim();
  if (!cleaned) return "";
  return cleaned.startsWith(QR_TOKEN_PREFIX) ? cleaned : `${QR_TOKEN_PREFIX}${cleaned}`;
}

export function displayToken(payload: string): string {
  return payload.startsWith(QR_TOKEN_PREFIX)
    ? payload.slice(QR_TOKEN_PREFIX.length)
    : payload;
}
