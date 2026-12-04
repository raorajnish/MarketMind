let activeTransition: ViewTransition | undefined;

export function runThemeTransition(button: HTMLElement, apply: () => void) {
  activeTransition?.skipTransition();
  if (
    typeof document.startViewTransition !== 'function' ||
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  ) {
    apply();
    return;
  }

  const rect = button.getBoundingClientRect();
  const x = rect.left + rect.width / 2;
  const y = rect.top + rect.height / 2;
  const radius = Math.hypot(
    Math.max(x, window.innerWidth - x),
    Math.max(y, window.innerHeight - y),
  );
  const root = document.documentElement;
  root.style.setProperty('--theme-wipe-x', `${x}px`);
  root.style.setProperty('--theme-wipe-y', `${y}px`);
  root.style.setProperty('--theme-wipe-radius', `${radius}px`);
  root.classList.add('theme-wipe');

  const clearWipe = () => {
    root.classList.remove('theme-wipe');
    for (const name of ['--theme-wipe-x', '--theme-wipe-y', '--theme-wipe-radius']) {
      root.style.removeProperty(name);
    }
  };

  try {
    const transition = document.startViewTransition(apply);
    activeTransition = transition;
    const finish = () => {
      if (activeTransition !== transition) return;
      activeTransition = undefined;
      clearWipe();
    };
    void transition.ready.catch(() => undefined);
    void transition.finished.then(finish, finish);
  } catch {
    activeTransition = undefined;
    clearWipe();
    apply();
  }
}
