import { Page, PageHeader } from '../components/Card';
import { Onboarding } from './Onboarding';
import { Bandeja, UltimosMovimientos } from './ResumenBandeja';
import { FlujoDeCaja, TopCategorias } from './ResumenCharts';
import { ResumenKpis } from './ResumenKpis';
import type { Activity, MovFilters, Summary } from '../lib/types';

interface Props {
  summary: Summary;
  onEdit: (item: Activity) => void;
  onFirstAccounts: () => void;
  onNewAccount: () => void;
  onGoToMovements: (filters: MovFilters) => void;
  onGoToReports: () => void;
  onReconcile: (accountId: string) => void;
}

/**
 * The executive view: four numbers, how the money moved, where it went and
 * what is waiting. Nothing is entered here — registering lives in "+ Nuevo"
 * (⌘N) — so the page is for reading and for jumping to where work is needed.
 */
export function Resumen({
  summary,
  onEdit,
  onFirstAccounts,
  onNewAccount,
  onGoToMovements,
  onGoToReports,
  onReconcile,
}: Props) {
  if (summary.accounts.length === 0) {
    return (
      <div className="@container">
        <Onboarding onCreated={onFirstAccounts} onOther={onNewAccount} />
      </div>
    );
  }

  return (
    <div className="@container">
      <Page>
        <PageHeader title="Resumen" hint="Cómo estás hoy y qué pasó este mes." />

        <ResumenKpis summary={summary} />

        <div className="grid gap-4 @3xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] items-start">
          <FlujoDeCaja />
          <TopCategorias onGoToMovements={onGoToMovements} onGoToReports={onGoToReports} />
        </div>

        <div className="grid gap-4 @3xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] items-start">
          <Bandeja
            summary={summary}
            onReview={() => onGoToMovements({ review: true })}
            onReconcile={onReconcile}
          />
          <UltimosMovimientos
            items={summary.recent}
            onEdit={onEdit}
            onGoToMovements={() => onGoToMovements({})}
          />
        </div>
      </Page>
    </div>
  );
}
