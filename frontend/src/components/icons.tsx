// Набор линейных иконок (24×24, обводка 1.8) — без сторонних зависимостей.
import type { ReactNode } from "react";

function I({ children, size = 18 }: { children: ReactNode; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {children}
    </svg>
  );
}

type P = { size?: number };
export const IcHerd = (p: P) => <I {...p}><path d="M3 20V10l9-6 9 6v10" /><path d="M9 20v-6h6v6" /></I>;
export const IcList = (p: P) => <I {...p}><path d="M8 6h13M8 12h13M8 18h13" /><circle cx="3.5" cy="6" r="1" /><circle cx="3.5" cy="12" r="1" /><circle cx="3.5" cy="18" r="1" /></I>;
export const IcTasks = (p: P) => <I {...p}><rect x="4" y="4" width="16" height="17" rx="2" /><path d="M8 2v4M16 2v4M8 12l2.5 2.5L16 9" /></I>;
export const IcShield = (p: P) => <I {...p}><path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z" /><path d="M9 12l2 2 4-4" /></I>;
export const IcMerge = (p: P) => <I {...p}><path d="M6 3v6a6 6 0 006 6h6" /><path d="M15 12l3 3-3 3" /><circle cx="6" cy="19" r="2" /><path d="M6 15v2" /></I>;
export const IcQuality = (p: P) => <I {...p}><path d="M4 20h16" /><path d="M7 16V9M12 16V5M17 16v-4" /></I>;
export const IcLog = (p: P) => <I {...p}><path d="M6 3h9l4 4v14H6z" /><path d="M14 3v5h5M9 13h7M9 17h5" /></I>;
export const IcUpload = (p: P) => <I {...p}><path d="M12 16V4M7 9l5-5 5 5" /><path d="M4 16v3a2 2 0 002 2h12a2 2 0 002-2v-3" /></I>;
export const IcSearch = (p: P) => <I {...p}><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></I>;
export const IcMilk = (p: P) => <I {...p}><path d="M9 2h6M10 2v3l-3 4v11a2 2 0 002 2h6a2 2 0 002-2V9l-3-4V2" /><path d="M7 13h10" /></I>;
export const IcAlert = (p: P) => <I {...p}><path d="M12 3l10 18H2z" /><path d="M12 10v5M12 18h.01" /></I>;
export const IcDoc = (p: P) => <I {...p}><path d="M6 3h9l4 4v14H6z" /><path d="M9 13l2 2 4-4" /></I>;
export const IcPlus = (p: P) => <I {...p}><path d="M12 5v14M5 12h14" /></I>;
export const IcSpark = (p: P) => <I {...p}><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6" /></I>;
export const IcBack = (p: P) => <I {...p}><path d="M15 18l-6-6 6-6" /></I>;
export const IcPrint = (p: P) => <I {...p}><path d="M7 8V3h10v5" /><rect x="3" y="8" width="18" height="9" rx="2" /><path d="M7 14h10v7H7z" /></I>;
