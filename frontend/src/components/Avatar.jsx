import React from 'react';

const PALETTE = [
  '#6B214A',
  '#4C1D95',
  '#0F766E',
  '#9A3412',
  '#1E40AF',
  '#831843',
  '#3F6212',
  '#7C2D12',
];

export function getInitials(name = '') {
  const letters = name.replace(/[^a-zA-Z]/g, '');
  if (letters.length >= 2) return letters.slice(0, 2).toUpperCase();
  if (letters.length === 1) return `${letters.toUpperCase()}A`;
  return 'AV';
}

export function getAvatarColor(seed = 'AVLGI') {
  let sum = 0;
  for (let i = 0; i < seed.length; i += 1) {
    sum += seed.charCodeAt(i);
  }
  return PALETTE[sum % PALETTE.length];
}

export default function Avatar({ name, initials, color, size = 'md' }) {
  const text = initials || getInitials(name);
  const bg = color || getAvatarColor(name);
  const sizes = {
    sm: 'w-8 h-8 text-xs',
    md: 'w-10 h-10 text-sm',
    lg: 'w-14 h-14 text-lg',
    xl: 'w-20 h-20 text-2xl',
  };

  return (
    <div
      style={{ backgroundColor: bg }}
      className={`${sizes[size] || sizes.md} rounded-full text-white font-semibold flex items-center justify-center shrink-0 tracking-wide shadow-sm`}
      aria-label={name}
    >
      {text}
    </div>
  );
}
