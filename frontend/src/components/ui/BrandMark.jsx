export function BrandMark({
  size = 36,
  showWordmark = true,
  variant = 'light',
  className = '',
  wordmarkClassName = '',
}) {
  const isDark = variant === 'dark';

  // Uses the actual approved logo file (frontend/public/logo.png, 1536x1024).
  // Artwork occupies x: 413..1122 (~46% width), y: 188..843 (~64% height) on #FDF6E1 cream.
  // Scaling the image inside a tight rounded viewport crops excess blank padding visually
  // without altering, redrawing, or recoloring the source asset.
  return (
    <span className={`inline-flex items-center gap-2.5 select-none ${className}`}>
      <span
        className={`relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-xl ${
          isDark
            ? 'bg-logo-cream border border-golden-sand/35 shadow-xs'
            : 'bg-transparent'
        }`}
        style={{ width: size, height: size }}
      >
        <img
          src="/logo.png"
          alt={showWordmark ? '' : 'Kathayantra logo'}
          aria-hidden={showWordmark ? 'true' : undefined}
          draggable="false"
          className={`max-w-none pointer-events-none select-none ${
            isDark ? '' : 'mix-blend-multiply'
          }`}
          style={{
            width: `${size * 2.15}px`,
            height: `${size * 1.43}px`,
            objectFit: 'contain',
          }}
        />
      </span>
      {showWordmark && (
        <span
          className={`font-display text-[22px] leading-none tracking-[-0.015em] ${
            isDark ? 'text-canvas' : 'text-ink'
          } ${wordmarkClassName}`}
        >
          Kathayantra
        </span>
      )}
    </span>
  );
}
