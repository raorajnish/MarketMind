import { useMemo, useState } from 'react';
import type { Asset, TimingRow } from '../api/types';
import { assetTitle, platformBadge } from './assets';
import { Badge } from './ui';

type CalendarRow = Pick<TimingRow, 'date' | 'platform' | 'region' | 'slot'> &
  Partial<Pick<TimingRow, 'asset_id' | 'rationale'>>;

const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const monthFormat = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric', timeZone: 'UTC' });
const dayFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'full', timeZone: 'UTC' });
const monthDate = (month: string) => new Date(`${month}-01T00:00:00Z`);
const monthAfter = (month: string, offset: number) => {
  const date = monthDate(month);
  date.setUTCMonth(date.getUTCMonth() + offset);
  return date.toISOString().slice(0, 7);
};

export default function PublishingCalendar({
  rows,
  assets = [],
  onOpen,
  compact = false,
}: {
  rows: CalendarRow[];
  assets?: Asset[];
  onOpen?: (asset: Asset) => void;
  compact?: boolean;
}) {
  const [requestedMonth, setMonth] = useState('');
  const [selectedDate, setDate] = useState('');
  const [channel, setChannel] = useState('');
  const [market, setMarket] = useState('');
  const schedule = useMemo(() => {
    const dates = new Map<string, CalendarRow[]>();
    for (const row of rows) {
      if (!row || typeof row.date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(row.date)) continue;
      const date = new Date(`${row.date}T00:00:00Z`);
      if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== row.date) continue;
      const entries = dates.get(row.date) ?? [];
      entries.push(row);
      dates.set(row.date, entries);
    }
    return dates;
  }, [rows]);
  const dates = [...schedule.keys()].sort();
  if (dates.length === 0) return <p className="text-sm text-zinc-500 dark:text-zinc-400">No posts scheduled yet.</p>;

  const first = dates[0].slice(0, 7);
  const last = dates[dates.length - 1].slice(0, 7);
  const month = requestedMonth >= first && requestedMonth <= last ? requestedMonth : first;
  const monthStart = monthDate(month);
  const days = new Date(monthDate(monthAfter(month, 1)).getTime() - 1).getUTCDate();
  const matching = (date: string) => (schedule.get(date) ?? []).filter(
    (row) => (!channel || row.platform === channel) && (!market || row.region === market),
  );
  const monthDays = dates.filter((date) => date.startsWith(month) && matching(date).length);
  const active = monthDays.includes(selectedDate) ? selectedDate : monthDays[0];
  const lineup = active ? matching(active) : [];
  const platforms = [...new Set(rows.map((row) => row?.platform).filter(Boolean))].sort();
  const markets = [...new Set(rows.map((row) => row?.region).filter(Boolean))].sort();
  const control = 'rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-800 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100';
  const arrow = `${control} min-w-8 text-base leading-none hover:border-indigo-400 disabled:cursor-default disabled:opacity-40`;

  const visibleRows = rows.filter(
    (row) => (!channel || row.platform === channel) && (!market || row.region === market),
  );

  function downloadFile(filename: string, content: string, mime: string) {
    const url = URL.createObjectURL(new Blob([content], { type: mime }));
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  function exportCsv() {
    const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const header = ['date', 'region', 'platform', 'slot', 'asset_id', 'rationale'].join(',');
    const lines = visibleRows.map((r) =>
      [r.date, r.region, r.platform, r.slot, r.asset_id, r.rationale].map(esc).join(','),
    );
    downloadFile('publishing-calendar.csv', [header, ...lines].join('\n'), 'text/csv;charset=utf-8');
  }

  function exportIcs() {
    const slotHour: Record<string, string> = { morning: '090000', afternoon: '130000', evening: '180000' };
    const events = visibleRows.map((r, i) => {
      const d = (r.date || '').replace(/-/g, '');
      const hhmmss = slotHour[(r.slot || '').toLowerCase()] ?? '100000';
      const summary = `${r.platform} (${r.region}): ${r.asset_id}`.replace(/[,;\\]/g, ' ');
      const desc = String(r.rationale || '').replace(/[\r\n]+/g, ' ').replace(/[,;\\]/g, ' ');
      return [
        'BEGIN:VEVENT',
        `UID:mmai-${d}-${i}@marketmind.ai`,
        `DTSTART:${d}T${hhmmss}`,
        `DTEND:${d}T${hhmmss}`,
        `SUMMARY:${summary}`,
        `DESCRIPTION:${desc}`,
        'END:VEVENT',
      ].join('\r\n');
    });
    const ics = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      'PRODID:-//MarketMind AI//Campaign Calendar//EN',
      ...events,
      'END:VCALENDAR',
    ].join('\r\n');
    downloadFile('publishing-calendar.ics', ics, 'text/calendar;charset=utf-8');
  }

  return (
    <div className="min-w-0 overflow-hidden rounded-2xl border border-zinc-200 bg-white text-zinc-900 shadow-sm dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-200 p-3 sm:p-4 dark:border-zinc-800">
        <div>
          <h3 className="text-base font-semibold tracking-tight">{monthFormat.format(monthStart)}</h3>
          <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">{monthDays.reduce((total, date) => total + matching(date).length, 0)} scheduled posts</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {platforms.length > 1 && <select className={control} aria-label="Filter by channel" value={channel} onChange={(event) => setChannel(event.target.value)}>
            <option value="">All channels</option>
            {platforms.map((platform) => <option key={platform}>{platform}</option>)}
          </select>}
          {markets.length > 1 && <select className={control} aria-label="Filter by market" value={market} onChange={(event) => setMarket(event.target.value)}>
            <option value="">All markets</option>
            {markets.map((region) => <option key={region}>{region}</option>)}
          </select>}
          <button type="button" onClick={exportCsv} className={`${control} hover:border-indigo-400`}>Export CSV</button>
          <button type="button" onClick={exportIcs} className={`${control} hover:border-indigo-400`}>Export .ics</button>
          <button type="button" className={arrow} aria-label="Previous month" disabled={month === first} onClick={() => setMonth(monthAfter(month, -1))}>‹</button>
          <button type="button" className={arrow} aria-label="Next month" disabled={month === last} onClick={() => setMonth(monthAfter(month, 1))}>›</button>
        </div>
      </div>
      <div className={compact ? '' : 'xl:grid xl:grid-cols-[minmax(0,1fr)_minmax(260px,0.62fr)]'}>
        <div className={`grid grid-cols-7 gap-1 self-start p-2 text-center sm:p-3 ${compact ? 'grid-rows-[1.25rem_repeat(6,2rem)]' : 'grid-rows-[1.25rem_repeat(6,2.5rem)] sm:grid-rows-[1.25rem_repeat(6,3rem)]'}`}>
          {weekdays.map((weekday) => <div key={weekday} className="pb-1 text-[10px] font-semibold uppercase text-zinc-500 dark:text-zinc-400">{weekday}</div>)}
          {Array.from({ length: monthStart.getUTCDay() }, (_, index) => <span key={`blank-${index}`} />)}
          {Array.from({ length: days }, (_, index) => {
            const day = index + 1;
            const date = `${month}-${String(day).padStart(2, '0')}`;
            const count = matching(date).length;
            const dayClass = 'flex flex-col items-center justify-center gap-0.5 rounded-lg border text-xs';
            if (!count) return <span key={date} className={`${dayClass} border-transparent bg-zinc-50 text-zinc-500 dark:bg-zinc-900/60 dark:text-zinc-400`}>{day}</span>;
            return <button key={date} type="button" aria-pressed={active === date}
              aria-label={`${dayFormat.format(new Date(date))}, ${count} scheduled ${count === 1 ? 'post' : 'posts'}`}
              onClick={() => setDate(date)}
              className={`${dayClass} font-semibold ${active === date ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-indigo-200 bg-indigo-50 text-indigo-800 hover:border-indigo-500 dark:border-indigo-900 dark:bg-indigo-950 dark:text-indigo-200'}`}>
              {day}<span className="text-[10px] font-medium">{count}</span>
            </button>;
          })}
        </div>
        <div className={`flex min-w-0 flex-col border-t border-zinc-200 bg-zinc-50 p-3 sm:p-4 dark:border-zinc-800 dark:bg-zinc-900/40 ${compact ? 'max-h-80' : 'max-h-96 xl:h-[22.25rem] xl:max-h-none xl:border-l xl:border-t-0'}`}>
          <h4 className="shrink-0 text-sm font-semibold" aria-live="polite">{active ? dayFormat.format(new Date(active)) : 'No matching posts this month'}</h4>
          <ul key={active} aria-label="Scheduled posts for selected day" tabIndex={lineup.length ? 0 : undefined} className={`mt-2 grid min-h-0 flex-1 grid-cols-1 gap-2 overflow-y-auto overscroll-contain pr-1 [scrollbar-gutter:stable] ${compact ? 'sm:grid-cols-2 lg:grid-cols-3' : 'sm:grid-cols-2 xl:grid-cols-1'}`}>
            {lineup.map((row, index) => {
              const asset = assets.find((item) => item.id === row.asset_id && item.region === row.region) ??
                assets.find((item) => item.id === row.asset_id && !item.region);
              return <li key={index} className="flex flex-col justify-between rounded-xl border border-zinc-200 bg-white p-2.5 dark:border-zinc-800 dark:bg-zinc-950">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant={platformBadge[row.platform?.toLowerCase()] ?? 'neutral'}>{row.platform}</Badge>
                  <span className="text-[11px] text-zinc-600 capitalize dark:text-zinc-400">{row.slot}</span>
                  <span className="ml-auto text-[11px] font-medium text-zinc-500 dark:text-zinc-400">{row.region}</span>
                </div>
                {asset && (onOpen ?
                  <button type="button" className="mt-1.5 truncate text-left text-xs font-semibold text-indigo-700 hover:underline dark:text-indigo-300" onClick={() => onOpen(asset)}>{assetTitle(asset)}</button> :
                  <p className="mt-1.5 truncate text-xs font-semibold">{assetTitle(asset)}</p>
                )}
                {row.rationale && <p className="mt-1 line-clamp-2 text-[11px] leading-snug text-zinc-600 dark:text-zinc-400">{row.rationale}</p>}
              </li>;
            })}
          </ul>
        </div>
      </div>
    </div>
  );
}
