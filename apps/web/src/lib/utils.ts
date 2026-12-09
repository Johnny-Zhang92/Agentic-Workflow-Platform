import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatTime(value?: string) {
  if (!value) return "-";
  return value.slice(11, 19);
}

export function shortId(value?: string, n = 8) {
  if (!value) return "-";
  return value.length > n ? `${value.slice(0, n)}…` : value;
}
