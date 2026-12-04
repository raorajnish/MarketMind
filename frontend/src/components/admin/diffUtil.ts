export interface DiffOp {
  type: 'eq' | 'del' | 'add';
  text: string;
}

/**
 * Minimal line-based diff (LCS, O(n*m) — fine for asset-sized texts).
 * Returns independent op streams for the before and after sides so each
 * can be rendered as its own column.
 */
export function diffLines(
  before: string,
  after: string,
): { beforeOps: DiffOp[]; afterOps: DiffOp[] } {
  const a = before.split('\n');
  const b = after.split('\n');
  const n = a.length;
  const m = b.length;

  const dp: number[][] = Array.from({ length: n + 1 }, () =>
    new Array<number>(m + 1).fill(0),
  );
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] =
        a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }

  const beforeOps: DiffOp[] = [];
  const afterOps: DiffOp[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      beforeOps.push({ type: 'eq', text: a[i] });
      afterOps.push({ type: 'eq', text: b[j] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      beforeOps.push({ type: 'del', text: a[i] });
      i++;
    } else {
      afterOps.push({ type: 'add', text: b[j] });
      j++;
    }
  }
  while (i < n) beforeOps.push({ type: 'del', text: a[i++] });
  while (j < m) afterOps.push({ type: 'add', text: b[j++] });
  return { beforeOps, afterOps };
}

export function contentToString(content: unknown): string {
  if (typeof content === 'string') return content;
  try {
    return JSON.stringify(content, null, 2);
  } catch {
    return String(content);
  }
}
