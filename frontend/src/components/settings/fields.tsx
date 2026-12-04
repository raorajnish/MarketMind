import type { InputHTMLAttributes, ReactNode } from 'react';
import { cx } from '../../lib/cx';

const inputCls =
  'w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-100 dark:bg-zinc-900 px-3 py-2 text-sm text-zinc-900 dark:text-zinc-100 placeholder:text-zinc-600 dark:placeholder:text-zinc-500 focus:border-sage-400 focus:outline-none focus:ring-1 focus:ring-sage-400/40';

interface FieldProps {
  label: string;
  hint?: string;
  children: ReactNode;
  className?: string;
}

/** Labeled form field wrapper (dark mission-control styling). */
export function Field({ label, hint, children, className }: FieldProps) {
  return (
    <label className={cx('block', className)}>
      <span className="mb-1.5 block text-xs font-medium text-zinc-700 dark:text-zinc-300">
        {label}
      </span>
      {children}
      {hint && <span className="mt-1 block text-[11px] text-zinc-600 dark:text-zinc-500">{hint}</span>}
    </label>
  );
}

export function TextInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={cx(inputCls, props.className)} />;
}

export function PasswordInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      type="password"
      autoComplete="new-password"
      {...props}
      className={cx(inputCls, 'font-mono', props.className)}
    />
  );
}

interface TempSliderProps {
  value: number;
  onChange: (v: number) => void;
}

/** Temperature slider (0–1) with numeric readout. */
export function TempSlider({ value, onChange }: TempSliderProps) {
  return (
    <div className="flex items-center gap-3">
      <input
        type="range"
        min={0}
        max={1}
        step={0.05}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-1.5 w-full cursor-pointer appearance-none rounded-full bg-zinc-200 dark:bg-zinc-700 accent-sage-400"
        aria-label="Temperature"
      />
      <span className="w-10 shrink-0 rounded-md border border-zinc-300 dark:border-zinc-700 bg-zinc-100 dark:bg-zinc-900 px-1.5 py-1 text-center font-mono text-xs text-zinc-800 dark:text-zinc-200">
        {value.toFixed(2)}
      </span>
    </div>
  );
}

interface SwitchProps {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  disabled?: boolean;
}

/** Accessible toggle switch. */
export function Switch({ checked, onChange, label, disabled }: SwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cx(
        'relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors',
        'disabled:cursor-wait disabled:opacity-60',
        checked ? 'bg-sage-500' : 'bg-zinc-200 dark:bg-zinc-700',
      )}
    >
      <span
        className={cx(
          'inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform',
          checked ? 'translate-x-6' : 'translate-x-1',
        )}
      />
    </button>
  );
}
