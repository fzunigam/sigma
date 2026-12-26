const CLP = new Intl.NumberFormat('es-CL', { maximumFractionDigits: 0 });

const MONTH_NAMES = [
  'enero',
  'febrero',
  'marzo',
  'abril',
  'mayo',
  'junio',
  'julio',
  'agosto',
  'septiembre',
  'octubre',
  'noviembre',
  'diciembre',
];

/** `$1.240.500`, with the minus sign kept outside the symbol. */
export function money(amount: number): string {
  const sign = amount < 0 ? '−' : '';
  return `${sign}$${CLP.format(Math.abs(amount))}`;
}

/** Same as `money` but always shows the sign, for deltas. */
export function signedMoney(amount: number): string {
  if (amount === 0) return money(0);
  return `${amount > 0 ? '+' : '−'}$${CLP.format(Math.abs(amount))}`;
}

/** `$1,2M`, `$340K`: for axis ticks and tight spaces. Whole pesos below a thousand. */
export function compactMoney(amount: number): string {
  const sign = amount < 0 ? '−' : '';
  const value = Math.abs(amount);
  if (value >= 1_000_000) {
    const millions = (value / 1_000_000).toFixed(1).replace('.0', '').replace('.', ',');
    return `${sign}$${millions}M`;
  }
  if (value >= 1_000) return `${sign}$${Math.round(value / 1_000)}K`;
  return `${sign}$${value}`;
}

/** `65,8%`, `−12%`: a share or a rate, never an amount of money. */
export function percent(value: number): string {
  const text = String(Math.abs(value)).replace('.', ',');
  return `${value < 0 ? '−' : ''}${text}%`;
}

export function plainNumber(amount: number): string {
  return CLP.format(amount);
}

/**
 * How a row of the timeline reads. A movement is its description; a transfer is
 * the word "Transferencia" with the note, if there is one, hanging off it.
 * Mirrors `TRANSFER_LABEL` in `sigma/db/movements.py`, which is what the search
 * on the backend matches against.
 */
export function activityLabel(item: { record: string; description: string }): string {
  if (item.record !== 'transfer') return item.description;
  return item.description ? `Transferencia: ${item.description}` : 'Transferencia';
}

/** `2026-07-24` → `24 jul`, or `24 jul 2025` when it is not the current year. */
export function shortDate(iso: string): string {
  const [year, month, day] = iso.split('-').map(Number);
  if (!year || !month || !day) return iso;
  const label = `${day} ${MONTH_NAMES[month - 1].slice(0, 3)}`;
  return year === new Date().getFullYear() ? label : `${label} ${year}`;
}

/** `Rendido el 24 jul en «Viaje»`: which claim took a movement. */
export function claimedLabel(item: { claim_name: string | null; claim_date: string | null }): string {
  const day = item.claim_date ? ` el ${shortDate(item.claim_date)}` : '';
  return `Rendido${day}${item.claim_name ? ` en «${item.claim_name}»` : ''}`;
}

/** `2026-07` → `julio 2026` */
export function monthLabel(period: string): string {
  const [year, month] = period.split('-').map(Number);
  if (!year || !month) return period;
  return `${MONTH_NAMES[month - 1]} ${year}`;
}

/** `2026-07` → `jul`, or `jul 25` when it is not the current year. */
export function monthShort(period: string): string {
  const [year, month] = period.split('-').map(Number);
  if (!year || !month) return period;
  const name = MONTH_NAMES[month - 1].slice(0, 3);
  return year === new Date().getFullYear() ? name : `${name} ${String(year).slice(2)}`;
}

/** The last day of a `YYYY-MM` month, as `YYYY-MM-DD`. */
export function monthEnd(period: string): string {
  const [year, month] = period.split('-').map(Number);
  return `${period}-${String(new Date(year, month, 0).getDate()).padStart(2, '0')}`;
}

export function currentPeriod(): string {
  const today = new Date();
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}`;
}

/** `2026-07-24` → `24/07/2026`, the DD/MM/AAAA order used in Chile. */
export function dateInputLabel(iso: string): string {
  const [year, month, day] = iso.split('-');
  if (!year || !month || !day) return '';
  return `${day}/${month}/${year}`;
}

export function todayIso(): string {
  const today = new Date();
  const month = String(today.getMonth() + 1).padStart(2, '0');
  const day = String(today.getDate()).padStart(2, '0');
  return `${today.getFullYear()}-${month}-${day}`;
}

/** `finanzas_2026-07-24_1830.db` → `24 jul, 18:30` */
export function backupLabel(name: string): string {
  const match = name.match(/(\d{4})-(\d{2})-(\d{2})_(\d{2})(\d{2})/);
  if (!match) return name;
  const [, year, month, day, hour, minute] = match;
  const date = shortDate(`${year}-${month}-${day}`);
  return `${date}, ${hour}:${minute}`;
}

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Shortens a long path for display: `…/Drive/Sigma/finanzas.db` */
export function shortPath(path: string, segments = 3): string {
  const parts = path.split('/').filter(Boolean);
  if (parts.length <= segments) return path;
  return `…/${parts.slice(-segments).join('/')}`;
}

const WEEKDAYS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];

/** `2026-12-17` → `Hoy`, `Ayer`, or `miércoles 9 dic` (with the year when it is not this one). */
export function dayLabel(iso: string): string {
  const [year, month, day] = iso.split('-').map(Number);
  if (!year || !month || !day) return iso;
  const today = todayIso();
  if (iso === today) return 'Hoy';
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  const y = `${yesterday.getFullYear()}-${String(yesterday.getMonth() + 1).padStart(2, '0')}-${String(yesterday.getDate()).padStart(2, '0')}`;
  if (iso === y) return 'Ayer';
  const weekday = WEEKDAYS[new Date(year, month - 1, day).getDay()];
  return `${weekday} ${shortDate(iso)}`;
}

/** Where the date `monthsBack` months before today's month starts, as `YYYY-MM-01`. */
export function monthsAgoStart(monthsBack: number): string {
  const date = new Date();
  date.setDate(1);
  date.setMonth(date.getMonth() - monthsBack);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-01`;
}
