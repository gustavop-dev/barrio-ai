// /calendario: day by day, what the team did, what it has scheduled and what is Gustavo's (DISENO-VISTAS «3. Calendario»).
//
// On the phone it is the app's calendar (movil/src/calendario/CalendarioScreen.tsx): the period on screen (the week or
// the month) and the selected day are apart (period.ts). Swiping the week or the month turns only the period, following
// the finger (Pager.tsx); the selected day changes only when Gustavo taps one, and its panel, under the calendar, enters
// from the side the date moved to. «Hoy» brings today back (the web's own shortcut); screen readers and keyboards have
// «Semana anterior» / «Semana siguiente». Semana ends with «La semana» (PlanSemana.tsx). The desktop keeps its grids with
// the ‹ Hoy › buttons, which move the selected day. The URL keeps the selected day (`replace`, as always).
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getCalendario } from '../api/endpoints';
import { REFRESH, useActividad, useCalendario, useOverview } from '../api/hooks';
import { keys } from '../api/queryClient';
import type { ActividadTipo, CalendarLayer, CalendarioDay } from '../api/types';
import { CALENDAR_LAYERS } from '../api/types';
import { IconChevronLeft, IconChevronRight } from '../components/icons';
import { Button, ChipStrip, ErrorRetry, FilterChip, LAYER_COLOR, LAYER_LABEL, Note, Page, Segmented } from '../components/ui';
import { CALENDAR_TZ, deviceDiffers, isIsoDay, monthOf, monthTitle, todayIn, weekRangeLabel } from './calendario/dates';
import { DayPanel } from './calendario/DayPanel';
import { DEFAULT_VISTA, isLayer, isTipo, isVista, monthIsEmpty, toggledLayers, VISTAS, visibleLayers, type Vista } from './calendario/events';
import { MonthDots, MonthGrid, WeekGrid, WeekStrip } from './calendario/Grids';
import { ListView } from './calendario/ListView';
import { Pager, type PageOffset } from './calendario/Pager';
import { rangeOf, shifted, useVisiblePeriod } from './calendario/period';
import { PlanSemana } from './calendario/PlanSemana';
import { useIsDesktop, useNow } from './calendario/useMedia';
import './calendario/calendario.css';

/** URL state: `?vista=mes|semana|lista&fecha=AAAA-MM-DD&capas=tuyo,publicaciones` (plus `tipo` and `no_salio` in Lista). */
function useCalendarParams() {
  const [params, setParams] = useSearchParams();
  const rawVista = params.get('vista');
  const vista: Vista = isVista(rawVista) ? rawVista : DEFAULT_VISTA;
  const rawFecha = params.get('fecha');
  const fecha = isIsoDay(rawFecha) ? rawFecha : null;
  const rawCapas = params.get('capas');
  const capas = rawCapas === null ? null : new Set(rawCapas.split(',').filter(isLayer));
  const rawTipo = params.get('tipo');
  const tipo: ActividadTipo = isTipo(rawTipo) ? rawTipo : 'todo';
  const noSalio = params.get('no_salio') === '1';
  const update = (changes: Record<string, string | null>) =>
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        for (const [key, value] of Object.entries(changes)) {
          if (value === null) next.delete(key);
          else next.set(key, value);
        }
        return next;
      },
      { replace: true },
    );
  return { vista, fecha, capas, tipo, noSalio, update };
}

/** A neighbour page's data, if it is cached (the page prefetches both neighbours). Never fetches by itself. */
function useCachedRange(vista: Vista, fecha: string) {
  const [desde, hasta] = rangeOf(vista, fecha);
  return useQuery({ queryKey: keys.calendario(desde, hasta), queryFn: () => getCalendario(desde, hasta), enabled: false });
}

/** Which way the selected day last moved (1: later, -1: earlier, 0: not since the panel appeared). */
function useDayDirection(selected: string): 1 | -1 | 0 {
  const [memory, setMemory] = useState<{ shown: string; dir: 1 | -1 | 0 }>({ shown: selected, dir: 0 });
  if (memory.shown === selected) return memory.dir;
  const next = { shown: selected, dir: selected > memory.shown ? (1 as const) : (-1 as const) };
  setMemory(next);
  return next.dir;
}

export function Calendario() {
  const { vista, fecha: urlFecha, capas, tipo, noSalio, update } = useCalendarParams();
  const isDesktop = useIsDesktop();
  const phone = !isDesktop;
  const now = useNow();
  const overview = useOverview();
  const client = useQueryClient();
  const clientToday = todayIn(CALENDAR_TZ, now);
  /** The selected day: the URL's, or today. */
  const selected = urlFecha ?? clientToday;
  // The phone keeps its own period (a swipe turns it, the selection stays); the desktop shows the selected day's.
  const period = useVisiblePeriod(vista, selected);
  const anchor = phone ? period.anchor : selected;
  const [desde, hasta] = rangeOf(vista, anchor);
  const calendar = useCalendario(desde, hasta);
  // The selected day's own period: the same query while it is on screen, and what keeps its panel loaded when Gustavo
  // swipes away from it.
  const [selDesde, selHasta] = rangeOf(vista, selected);
  const sameRange = selDesde === desde && selHasta === hasta;
  const selectedCalendar = useCalendario(selDesde, selHasta);
  const actividad = useActividad();
  const upcoming = actividad.data?.pages[0]?.upcoming;
  const paging = phone && vista !== 'lista';
  const previous = useCachedRange(vista, shifted(vista, anchor, -1));
  const next = useCachedRange(vista, shifted(vista, anchor, 1));
  const direction = useDayDirection(selected);

  const data = calendar.data;
  const selectedData = selectedCalendar.data;
  const timeZone = data?.timezone || selectedData?.timezone || CALENDAR_TZ;
  const today = data?.today ?? selectedData?.today ?? clientToday;
  const layers = data?.layers ?? selectedData?.layers;
  const { available, visible } = visibleLayers(layers, capas);
  const byDate = useMemo(() => {
    const map = new Map<string, CalendarioDay>();
    for (const source of [previous.data, next.data, selectedData, data]) for (const day of source?.days ?? []) map.set(day.date, day);
    return map;
  }, [data, selectedData, previous.data, next.data]);
  const selectedDay = selectedData?.days.find((day) => day.date === selected) ?? byDate.get(selected);
  const gridLoading = calendar.isPending || calendar.isPlaceholderData;
  const dayLoading = !selectedCalendar.isError && (selectedCalendar.isPending || selectedCalendar.isPlaceholderData) && !selectedDay;
  const windowOpen = overview.data?.window?.open_now;
  const loaded = calendar.isSuccess && !calendar.isPlaceholderData;

  // The neighbours, so a swipe shows a page that already has its dots.
  useEffect(() => {
    if (!loaded || !paging) return;
    for (const step of [-1, 1]) {
      const [from, to] = rangeOf(vista, shifted(vista, anchor, step));
      void client.prefetchQuery({ queryKey: keys.calendario(from, to), queryFn: () => getCalendario(from, to), staleTime: REFRESH.calendario });
    }
  }, [client, loaded, paging, vista, anchor]);

  /** A tap on a day: only the selection (and the panel) changes. */
  const select = (day: string) => update({ fecha: day === today ? null : day });
  /** The phone turns the period (a swipe or the screen reader's buttons); the desktop moves the selected day. */
  const move = (step: 1 | -1) => (phone ? period.setAnchor(shifted(vista, anchor, step)) : select(shifted(vista, selected, step)));
  const goToday = () => {
    update({ fecha: null });
    period.setAnchor(today);
  };
  const toggleLayer = (layer: CalendarLayer) => update({ capas: toggledLayers(visible, available, layer) });
  const retry = () => {
    void calendar.refetch();
    if (!sameRange) void selectedCalendar.refetch();
  };

  const rango = vista === 'mes' ? monthTitle(anchor) : vista === 'semana' ? weekRangeLabel(anchor) : 'Línea de tiempo';
  const otherZone = deviceDiffers(timeZone, new Date(now));
  const monthEmpty = vista === 'mes' && loaded && monthIsEmpty(data?.days ?? [], monthOf(anchor));
  const arrowClass = phone ? 'cal-navbtn cal-navbtn-sr' : 'cal-navbtn';

  const nav =
    vista === 'lista' ? undefined : (
      <div className="cal-nav">
        <Button size="small" className={arrowClass} aria-label={vista === 'mes' ? 'Mes anterior' : 'Semana anterior'} onClick={() => move(-1)} icon={<IconChevronLeft size={20} />} />
        <Button size="small" onClick={goToday}>
          Hoy
        </Button>
        <Button size="small" className={arrowClass} aria-label={vista === 'mes' ? 'Mes siguiente' : 'Semana siguiente'} onClick={() => move(1)} icon={<IconChevronRight size={20} />} />
      </div>
    );

  const grid = { selected, today, byDate, visible, onSelect: select, timeZone };
  const pageOf = (offset: PageOffset) => (offset ? shifted(vista, anchor, offset) : anchor);
  const PhoneGrid = vista === 'mes' ? MonthDots : WeekStrip;
  const calendarView = phone ? (
    <Pager
      key={vista}
      pageKey={(offset) => rangeOf(vista, pageOf(offset))[0]}
      onShift={(step) => period.setAnchor(shifted(vista, anchor, step))}
      renderPage={(offset) => <PhoneGrid {...grid} fecha={pageOf(offset)} loading={offset ? false : gridLoading} preview={offset !== 0} />}
    />
  ) : vista === 'semana' ? (
    <WeekGrid {...grid} fecha={anchor} loading={gridLoading} window={overview.data?.window} now={now} />
  ) : (
    <MonthGrid {...grid} fecha={anchor} loading={gridLoading} />
  );

  const plan = vista === 'semana' ? <PlanSemana fecha={anchor} today={today} /> : null;

  return (
    <Page
      title="Calendario"
      subtitle={
        <>
          <span aria-live="polite">{rango}</span>
          {otherZone ? <span className="cal-zone"> · Horas de Bogotá</span> : null}
        </>
      }
      actions={nav}
    >
      <div className="cal-controls">
        <Segmented label="Vista" options={VISTAS} value={vista} onChange={(value) => update({ vista: value === DEFAULT_VISTA ? null : value })} />
        <ChipStrip label="Capas">
          {CALENDAR_LAYERS.map((layer) => {
            const state = layers?.[layer];
            return (
              <FilterChip
                key={layer}
                variant="layer"
                color={LAYER_COLOR[layer]}
                pressed={visible.has(layer)}
                unavailableLabel={state === false ? 'aún no disponible' : undefined}
                title={state === 'parcial' ? 'Por ahora solo las oportunidades: las conversaciones llegan con el inbox' : undefined}
                onClick={() => toggleLayer(layer)}
              >
                {state === 'parcial' ? `${LAYER_LABEL[layer]} · parcial` : LAYER_LABEL[layer]}
              </FilterChip>
            );
          })}
        </ChipStrip>
      </div>

      {vista === 'lista' ? (
        <ListView
          upcoming={upcoming}
          upcomingLoading={actividad.isPending}
          upcomingError={actividad.isError ? actividad.error : null}
          onRetryUpcoming={() => void actividad.refetch()}
          tipo={tipo}
          onTipo={(value) => update({ tipo: value === 'todo' ? null : value })}
          noSalio={noSalio}
          onNoSalio={(value) => update({ no_salio: value ? '1' : null })}
          today={today}
          timeZone={timeZone}
          visible={visible}
          windowOpen={windowOpen}
          now={now}
          phone={phone}
        />
      ) : (
        <div className="split cal-split">
          <div className="cal-main">
            <ErrorRetry error={calendar.isError ? calendar.error : null} onRetry={retry} title="No se pudo cargar el calendario" />
            {calendarView}
            {monthEmpty ? <Note tone="info">No hay nada registrado en este mes.</Note> : null}
            {phone ? null : plan}
          </div>
          <DayPanel
            key={selected}
            className={phone && direction ? `cal-panel-in ${direction > 0 ? 'from-next' : 'from-previous'}` : undefined}
            date={selected}
            day={selectedDay}
            today={today}
            timeZone={timeZone}
            leadHours={data?.lead_hours ?? selectedData?.lead_hours}
            visible={visible}
            loading={dayLoading}
            failed={selectedCalendar.isError}
            upcoming={upcoming}
            windowOpen={windowOpen}
            now={now}
            phone={phone}
          />
          {phone ? plan : null}
        </div>
      )}
    </Page>
  );
}
