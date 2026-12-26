import { useCallback, useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Sidebar, type View } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { AppOverlays, type NewKind, type Overlay } from './components/AppOverlays';
import { Toaster, useToasts } from './components/Toaster';
import { Bienvenida } from './views/Bienvenida';
import { Resumen } from './views/Resumen';
import { Movimientos } from './views/Movimientos';
import { Conciliar } from './views/Conciliar';
import { Cuentas } from './views/Cuentas';
import { Reportes } from './views/Reportes';
import { Importar } from './views/Importar';
import { Deudas } from './views/Deudas';
import { Rendiciones } from './views/Rendiciones';
import { Reglas } from './views/Reglas';
import { Ajustes } from './views/Ajustes';
import { Recurrentes } from './views/Recurrentes';
import { api, ApiError } from './lib/api';
import * as bridge from './lib/bridge';
import { focusTarget, useCommands, type Command } from './lib/commands';
import { invalidateMoney, useCategories, useDebts, useSummary } from './lib/queries';
import type { DatabaseStatus, MovFilters } from './lib/types';

export default function App() {
  const client = useQueryClient();
  const notify = useToasts();
  const [database, setDatabase] = useState<DatabaseStatus | null>(null);
  const [booting, setBooting] = useState(true);
  const [view, setView] = useState<View>('resumen');
  const [reconcileId, setReconcileId] = useState<string | null>(null);
  const [movFilters, setMovFilters] = useState<MovFilters>({});
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const closeOverlay = useCallback(() => setOverlay(null), []);
  const quickAdd = useCallback((kind: NewKind) => setOverlay({ type: 'new', kind }), []);

  const isOpen = Boolean(database?.is_open);
  const summaryQuery = useSummary(isOpen);
  const summary = summaryQuery.data;
  const categories = useCategories(isOpen).data ?? [];
  const owed = useDebts(isOpen).data?.filter((debt) => !debt.paid_at).length ?? 0;

  const loadDatabase = useCallback(async () => {
    const status = await api.databaseStatus();
    setDatabase(status);
    applyTheme(status.theme);
    return status;
  }, []);

  // First paint: find out whether a database is open; the queries do the rest.
  useEffect(() => {
    loadDatabase().finally(() => setBooting(false));
  }, [loadDatabase]);

  // The database went away underneath us: fall back to the setup screen.
  useEffect(() => {
    const failure = summaryQuery.error;
    if (failure instanceof ApiError && failure.status === 400) void loadDatabase();
  }, [summaryQuery.error, loadDatabase]);

  const goToMovements = useCallback((filters: MovFilters) => {
    setMovFilters(filters);
    setView('movimientos');
  }, []);

  const reconcile = useCallback((accountId: string) => {
    setReconcileId(accountId);
    setView('conciliar');
  }, []);

  const manageCategories = useCallback(() => {
    setView('ajustes');
    focusTarget('categories');
  }, []);

  useCommands((command: Command) => {
    if (command.startsWith('go:')) setView(command.slice(3) as View);
    else if (command === 'new') quickAdd('expense');
    else if (command === 'palette') setOverlay({ type: 'palette' });
    else if (command === 'shortcuts') setOverlay({ type: 'shortcuts' });
    else if (command === 'find') {
      setView('movimientos');
      focusTarget('find');
    }
  }, Boolean(summary));

  const refresh = useCallback(() => invalidateMoney(client), [client]);

  async function afterDatabaseChange(message?: string) {
    const status = await loadDatabase();
    // Everything cached belongs to the previous file.
    if (status.is_open) await client.resetQueries();
    else client.clear();
    if (message) notify.success(message);
  }

  async function toggleTheme() {
    if (!database) return;
    const next = database.theme === 'dark' ? 'light' : 'dark';
    applyTheme(next);
    setDatabase({ ...database, theme: next });
    try {
      await api.setTheme(next);
    } catch {
      // Purely cosmetic: the theme is already applied, so a failed save is silent.
    }
  }

  if (booting || (isOpen && summaryQuery.isLoading)) {
    return <div className="h-full grid place-items-center text-xs text-text-subtle bg-canvas">…</div>;
  }

  if (!database || !database.is_open || !summary) {
    return (
      <>
        {database && (
          <Bienvenida status={database} onReady={(message) => afterDatabaseChange(message)} />
        )}
        <Toaster toasts={notify.toasts} onDismiss={notify.dismiss} />
      </>
    );
  }

  const reconcileAccount = summary.accounts.find((account) => account.id === reconcileId);

  // Cash accounts first, then cards: the same order the money is spent in.
  const sidebarAccounts = [...summary.accounts].sort(
    (a, b) => Number(a.kind === 'credit') - Number(b.kind === 'credit'),
  );

  return (
    <div className="h-full flex">
      <Sidebar
        view={view}
        onNavigate={(next) => {
          if (next === 'movimientos') setMovFilters({});
          setView(next);
        }}
        accounts={sidebarAccounts}
        activeAccount={movFilters.account_id}
        onSelectAccount={(id) => goToMovements({ account_id: id })}
        onNewAccount={() => setOverlay({ type: 'account' })}
        toReview={summary.to_review}
        toClaim={summary.to_claim}
        owed={owed}
        database={database}
        theme={database.theme}
        onToggleTheme={toggleTheme}
      />

      <div className="flex-1 min-w-0 flex flex-col bg-canvas">
        <TopBar onOpenPalette={() => setOverlay({ type: 'palette' })} onNew={() => quickAdd('expense')} />

        <main
          className={`flex-1 min-h-0 px-8 pb-8 ${
            view === 'movimientos' ? 'overflow-hidden' : 'overflow-y-auto pt-2'
          }`}
        >
          {view === 'resumen' && (
            <Resumen
              summary={summary}
              onEdit={(item) => setOverlay({ type: 'edit', item })}
              onFirstAccounts={() => {
                refresh();
                setView('importar');
              }}
              onNewAccount={() => setOverlay({ type: 'account' })}
              onGoToMovements={goToMovements}
              onGoToReports={() => setView('reportes')}
              onReconcile={reconcile}
            />
          )}
          {view === 'movimientos' && (
            <Movimientos
              filters={movFilters}
              onFilters={setMovFilters}
              accounts={summary.accounts}
              categories={categories}
              notify={notify}
              onManageCategories={manageCategories}
            />
          )}
          {(view === 'cuentas' || (view === 'conciliar' && !reconcileAccount)) && (
            <Cuentas summary={summary} onChanged={refresh} onReconcile={reconcile} notify={notify} />
          )}
          {view === 'conciliar' && reconcileAccount && (
            <Conciliar
              key={reconcileAccount.id}
              account={reconcileAccount}
              categories={categories}
              onBack={() => setView('cuentas')}
              onEdit={(item) => setOverlay({ type: 'edit', item })}
              onChanged={refresh}
              notify={notify}
            />
          )}
          {view === 'reportes' && (
            <Reportes
              accounts={summary.accounts}
              notify={notify}
              onGoToMovements={goToMovements}
            />
          )}
          {view === 'rendiciones' && (
            <Rendiciones
              categories={categories}
              notify={notify}
              onEdit={(item) => setOverlay({ type: 'edit', item })}
              onGoToMovements={() => goToMovements({})}
            />
          )}
          {view === 'deudas' && <Deudas notify={notify} />}
          {view === 'importar' && (
            <Importar
              accounts={summary.accounts}
              notify={notify}
              onGoToMovements={() => goToMovements({})}
            />
          )}
          {view === 'reglas' && (
            <Reglas accounts={summary.accounts} categories={categories} notify={notify} />
          )}
          {view === 'recurrentes' && <Recurrentes notify={notify} onGoToMovements={goToMovements} />}
          {view === 'ajustes' && (
            <Ajustes
              database={database}
              onDatabaseChanged={() => afterDatabaseChange()}
              notify={notify}
            />
          )}
        </main>
      </div>

      <AppOverlays
        overlay={overlay}
        onClose={closeOverlay}
        summary={summary}
        categories={categories}
        accounts={sidebarAccounts}
        theme={database.theme}
        notify={notify}
        onChanged={refresh}
        onShortcuts={() => setOverlay({ type: 'shortcuts' })}
        palette={{
          go: setView,
          filterAccount: (id) => goToMovements({ account_id: id }),
          filterCategory: (id) => goToMovements({ category_id: id }),
          search: (text) => goToMovements({ search: text }),
          newMovement: quickAdd,
          manageCategories,
          toggleTheme,
        }}
      />

      <Toaster toasts={notify.toasts} onDismiss={notify.dismiss} />
    </div>
  );
}

function applyTheme(theme: 'dark' | 'light') {
  document.documentElement.dataset.theme = theme;
  void bridge.setAppearance(theme);
}
