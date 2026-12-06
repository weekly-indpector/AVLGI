import React from 'react';

/**
 * Replaceable AVLGI Logo Placeholder.
 * Swap the inner SVG or replace with <img src="/avlgi-logo.png" alt="AVLGI" /> when final PNG icon is supplied.
 */
export default function AvlgiLogo({ size = 36, showText = true, light = false }) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div
        style={{ width: size, height: size }}
        className={`rounded-xl flex items-center justify-center shrink-0 border ${
          light
            ? 'bg-white/15 border-white/25 text-white'
            : 'bg-plum-700 border-plum-800 text-white shadow-sm'
        }`}
        title="AVLGI Logo Placeholder (replaceable PNG icon)"
      >
        <svg
          width={Math.round(size * 0.6)}
          height={Math.round(size * 0.6)}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M12 21c-4.5-3-7.5-6.6-7.5-10.8C4.5 6.8 7.3 4 10.7 4c1.2 0 2.3.4 3.3 1.1C15 4.4 16.1 4 17.3 4 20.7 4 23.5 6.8 23.5 10.2c0 4.2-3 7.8-7.5 10.8" transform="translate(-2 0)" />
          <circle cx="12" cy="10" r="2.2" />
        </svg>
      </div>
      {showText && (
        <div className="leading-tight">
          <div className={`font-bold tracking-wide text-base ${light ? 'text-white' : 'text-slate-900'}`}>
            AVLGI
          </div>
          <div className={`text-[11px] font-medium ${light ? 'text-plum-200' : 'text-slate-500'}`}>
            Bengaluru Women&apos;s NGO
          </div>
        </div>
      )}
    </div>
  );
}
