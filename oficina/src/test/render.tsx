import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { useEffect, type ReactElement } from 'react';
import { MemoryRouter, Route, Routes, useLocation, useNavigate, useNavigationType, type NavigateFunction } from 'react-router-dom';
import { SessionBridge } from '../auth/session';
import { ToastProvider } from '../components/ui/Toast';

export function testQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } } });
}

/** The router's navigate and the last navigation type, for tests that move around the app like a person would. */
export const latestNavigate: { current: NavigateFunction | null } = { current: null };
export const latestNavigationType: { current: string | null } = { current: null };

/** Shows the current location so tests can assert navigation. */
export function LocationProbe() {
  const location = useLocation();
  const navigate = useNavigate();
  const navigationType = useNavigationType();
  useEffect(() => {
    latestNavigate.current = navigate;
    latestNavigationType.current = navigationType;
  });
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>;
}

export function renderAt(path: string, routes: { path: string; element: ReactElement }[], client = testQueryClient()) {
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <MemoryRouter initialEntries={[path]}>
            <SessionBridge>
              <Routes>
                {routes.map((route) => (
                  <Route key={route.path} path={route.path} element={route.element} />
                ))}
              </Routes>
              <LocationProbe />
            </SessionBridge>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    ),
  };
}
