import { useState } from 'react';
import { Download } from 'lucide-react';
import { Button } from '../components/Button';
import { Page, PageHeader } from '../components/Card';
import { Select } from '../components/Field';
import * as bridge from '../lib/bridge';
import { api } from '../lib/api';
import { shortDate } from '../lib/format';
import { useCategoryReport, useMerchants, useOverview } from '../lib/queries';
import { periodBounds, REPORT_PERIODS, trendRange, type ReportPeriod } from '../lib/reportRange';
import type { Account, CategoryRow, MovFilters, MovementKind } from '../lib/types';
import { Categorias } from './ReportesCategorias';
import { Comercios } from './ReportesComercios';
import { Insights } from './ReportesInsights';
import { FlujoYAhorro, Patrimonio } from './ReportesTendencias';

interface Props {
  accounts: Account[];
  notify: { success: (text: string) => void; error: (text: string) => void };
  onGoToMovements: (filters: MovFilters) => void;
}

const TREND_LABEL: Record<ReportPeriod, string> = {
  month: 'Últimos 6 meses',
  '3m': 'Últimos 6 meses',
  '6m': 'Últimos 6 meses',
  year: 'Este año',
  all: 'Todo el historial',
};

/**
 * How the money has moved, over a period you pick and an account if you like.
 * The category and merchant blocks follow the period exactly; the month-by-month
 * charts need a few months to show a trend, so "este mes" and "3 meses" still
 * draw the last six.
 */
export function Reportes({ accounts, notify, onGoToMovements }: Props) {
  const [period, setPeriod] = useState<ReportPeriod>('6m');
  const [accountId, setAccountId] = useState('');
  const [kind, setKind] = useState<MovementKind>('expense');
  const account = accountId || undefined;

  const overview = useOverview(trendRange(period), account);
  const bounds = periodBounds(period, overview.data?.months[0]?.month);

  const expenses = useCategoryReport(bounds && { ...bounds, kind: 'expense', account_id: account });
  const breakdown = useCategoryReport(bounds && { ...bounds, kind, account_id: account });
  const merchants = useMerchants(bounds && { ...bounds, limit: 15, account_id: account });

  function openCategory(row: CategoryRow) {
    if (!bounds) return;
    const filters: MovFilters = { date_from: bounds.from, date_to: bounds.to, kind };
    if (row.category_id) filters.category_id = row.category_id;
    else filters.uncategorized = true;
    if (account) filters.account_id = account;
    onGoToMovements(filters);
  }

  function openMerchant(key: string) {
    if (!bounds) return;
    onGoToMovements({
      search: key,
      date_from: bounds.from,
      date_to: bounds.to,
      kind: 'expense',
      ...(account ? { account_id: account } : {}),
    });
  }

  async function exportCsv() {
    if (!bounds) return;
    try {
      const saved = await bridge.exportMovements(bounds.from, bounds.to, account);
      if (!saved.available) {
        // `npm run dev`: no native dialog, so let the browser download it.
        window.location.assign(api.exportUrl({ ...bounds, account_id: account }));
      } else if (saved.error) {
        notify.error(saved.error);
      } else if (saved.path) {
        notify.success(`Guardado en ${saved.path.split('/').slice(-2).join('/')}.`);
      }
    } catch {
      notify.error('No se pudo guardar el archivo.');
    }
  }

  return (
    <div className="@container">
      <Page>
        <PageHeader
          title="Reportes"
          hint={
            bounds
              ? `${shortDate(bounds.from)} – ${shortDate(bounds.to)}`
              : 'Cómo se ha movido tu dinero.'
          }
          action={
            <div className="flex items-center gap-2">
              <Select
                aria-label="Período"
                value={period}
                onChange={(event) => setPeriod(event.target.value as ReportPeriod)}
                className="h-9 w-44 text-xs"
              >
                {REPORT_PERIODS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </Select>
              <Select
                aria-label="Cuenta"
                value={accountId}
                onChange={(event) => setAccountId(event.target.value)}
                className="h-9 w-44 text-xs"
              >
                <option value="">Todas las cuentas</option>
                {accounts.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </Select>
              <Button
                size="sm"
                className="h-9"
                icon={<Download size={13} />}
                disabled={!bounds}
                onClick={exportCsv}
                title="Guarda los gastos e ingresos de este período en un archivo para Excel o Numbers"
              >
                Exportar CSV
              </Button>
            </div>
          }
        />

        <Insights overview={overview.data} expenses={expenses.data} />

        <Categorias
          report={breakdown.data}
          loading={breakdown.isLoading}
          kind={kind}
          onKind={setKind}
          onSelect={openCategory}
        />
        <FlujoYAhorro overview={overview.data} label={TREND_LABEL[period]} />
        <Patrimonio overview={overview.data} label={TREND_LABEL[period]} />
        <Comercios report={merchants.data} onSelect={openMerchant} />
      </Page>
    </div>
  );
}
