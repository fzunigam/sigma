import { Card, SectionHeader } from '../components/Card';
import { RankBars } from '../components/charts/RankBars';
import { EmptyState } from '../components/EmptyState';
import { Money } from '../components/Money';
import type { MerchantReport } from '../lib/types';

/** The places that weigh most in spending, with how often you went and what each visit cost. */
export function Comercios({
  report,
  onSelect,
}: {
  report: MerchantReport | undefined;
  onSelect: (key: string) => void;
}) {
  const items = report?.items ?? [];

  return (
    <Card>
      <SectionHeader
        title="Top comercios"
        hint="Lo que más pesa en tus gastos, agrupando las variantes de un mismo lugar"
      />
      <div className="mt-3">
        {items.length === 0 ? (
          <EmptyState compact title="Sin gastos en este período" />
        ) : (
          <RankBars
            rows={items.map((item) => ({
              id: item.key,
              label: (
                <>
                  {item.name}
                  <span className="text-label text-text-subtle">
                    {' · '}
                    {item.count} {item.count === 1 ? 'visita' : 'visitas'}
                    {item.count > 1 && (
                      <>
                        {' · '}
                        <Money amount={item.average} className="text-label" /> c/u
                      </>
                    )}
                  </span>
                </>
              ),
              amount: item.total,
              color: 'var(--cat-slate)',
              hint: `${Math.round(item.share)}%`,
            }))}
            onSelect={onSelect}
            actionLabel={(row) => `Ver los movimientos de ${items.find((i) => i.key === row.id)?.name}`}
          />
        )}
      </div>
    </Card>
  );
}
