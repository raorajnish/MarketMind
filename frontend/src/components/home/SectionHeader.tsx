interface SectionHeaderProps {
  kicker: string;
  title: string;
  sub?: string;
  align?: 'left' | 'center';
}

export default function SectionHeader({
  kicker,
  title,
  sub,
  align = 'left',
}: SectionHeaderProps) {
  const centered = align === 'center';
  return (
    <div className={centered ? 'mx-auto max-w-2xl text-center' : 'max-w-2xl'}>
      <p className="font-mono text-[11px] font-medium uppercase tracking-[0.18em] text-emerald-800 dark:text-sage-300">
        {kicker}
      </p>
      <h2 className="mt-3 text-3xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50 sm:text-4xl">
        {title}
      </h2>
      {sub && (
        <p className="mt-4 text-base leading-relaxed text-zinc-600 dark:text-zinc-400">{sub}</p>
      )}
    </div>
  );
}
