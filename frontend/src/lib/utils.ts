import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatEur(amount: string | number | null | undefined): string {
  if (amount === null || amount === undefined || amount === "") {
    return "0.00 €";
  }
  const num = typeof amount === "number" ? amount : Number.parseFloat(amount);
  if (Number.isNaN(num)) {
    return `${amount} €`;
  }
  return `${num.toFixed(2)} €`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("es-ES", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
