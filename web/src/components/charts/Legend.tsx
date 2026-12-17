/** What each colour in a chart stands for; a line series gets a short bar, the rest a swatch. */
export function Legend({
  items,
}: {
  items: { label: string; color: string; line?: boolean }[];
}) {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-label text-text-subtle">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span
            aria-hidden
            className={item.line ? 'h-0.5 w-3 rounded-full' : 'size-2 rounded-[3px]'}
            style={{ background: item.color }}
          />
          {item.label}
        </li>
      ))}
    </ul>
  );
}
