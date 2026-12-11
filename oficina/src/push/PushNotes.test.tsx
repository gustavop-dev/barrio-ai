import { QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '../components/ui/Toast';
import { stubMedia } from '../test/media';
import { testQueryClient } from '../test/render';
import { InstallHint, PushPrompt, usePushBridge } from './PushNotes';
import { PUSH_RECEIVED } from './worker';

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1';

/** An iPhone: in Safari, or the installed app (standalone), with the notification permission `permission`. */
function iphone({ standalone, permission = 'default' as NotificationPermission }: { standalone: boolean; permission?: NotificationPermission }) {
  Object.defineProperty(navigator, 'userAgent', { configurable: true, value: IPHONE });
  const worker = new EventTarget();
  Object.defineProperty(navigator, 'serviceWorker', { configurable: true, value: Object.assign(worker, { ready: new Promise(() => {}) }) });
  vi.stubGlobal('PushManager', function PushManager() {});
  const requestPermission = vi.fn(async () => 'denied' as NotificationPermission);
  vi.stubGlobal('Notification', Object.assign(function Notification() {}, { permission, requestPermission }));
  stubMedia(standalone ? ['(display-mode: standalone)'] : []);
  return { requestPermission, worker };
}

function renderWith(ui: React.ReactNode, client = testQueryClient()) {
  return { client, ...render(<QueryClientProvider client={client}><ToastProvider>{ui}</ToastProvider></QueryClientProvider>) };
}

afterEach(() => {
  Reflect.deleteProperty(navigator, 'userAgent');
  Reflect.deleteProperty(navigator, 'serviceWorker');
  localStorage.removeItem('oficina.instalar.descartado');
  localStorage.removeItem('oficina.avisos.descartado');
});

describe('InstallHint', () => {
  it('explains how to install in Safari on an iPhone, until it is dismissed', async () => {
    iphone({ standalone: false });
    const user = userEvent.setup();
    const { unmount } = renderWith(<InstallHint />);
    expect(screen.getByText('Instala 0ff1ce en tu iPhone')).toBeInTheDocument();
    expect(screen.getByText('Toca Compartir y elige «Añadir a pantalla de inicio».')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Ahora no' }));
    expect(screen.queryByText('Instala 0ff1ce en tu iPhone')).not.toBeInTheDocument();
    unmount();
    renderWith(<InstallHint />);
    expect(screen.queryByText('Instala 0ff1ce en tu iPhone')).not.toBeInTheDocument();
  });

  it('says nothing in the installed app or on a computer', () => {
    iphone({ standalone: true });
    renderWith(<InstallHint />);
    expect(screen.queryByText('Instala 0ff1ce en tu iPhone')).not.toBeInTheDocument();
  });
});

describe('PushPrompt', () => {
  it('in the installed app with the permission never asked, asks for it inside the tap', async () => {
    const { requestPermission } = iphone({ standalone: true });
    renderWith(<PushPrompt />);
    expect(screen.getByText('Activa las notificaciones')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Activar notificaciones' }));
    // Synchronously, in the click: iOS shows its prompt only then.
    expect(requestPermission).toHaveBeenCalledOnce();
    expect(await screen.findByText(/Las notificaciones están bloqueadas/)).toBeInTheDocument();
  });

  it('stays away once dismissed', async () => {
    iphone({ standalone: true });
    const user = userEvent.setup();
    const first = renderWith(<PushPrompt />);
    await user.click(screen.getByRole('button', { name: 'Ahora no' }));
    expect(screen.queryByText('Activa las notificaciones')).not.toBeInTheDocument();
    first.unmount();
    renderWith(<PushPrompt />);
    expect(screen.queryByText('Activa las notificaciones')).not.toBeInTheDocument();
  });

  it('does not show when the permission is already granted or the app is not installed', () => {
    iphone({ standalone: true, permission: 'granted' });
    const granted = renderWith(<PushPrompt />);
    expect(screen.queryByText('Activa las notificaciones')).not.toBeInTheDocument();
    granted.unmount();
    iphone({ standalone: false });
    renderWith(<PushPrompt />);
    expect(screen.queryByText('Activa las notificaciones')).not.toBeInTheDocument();
  });
});

describe('usePushBridge', () => {
  function Bridge() {
    usePushBridge(false);
    return null;
  }

  it('reloads Notificaciones and the Bandeja when a push arrives with the app open', () => {
    const { worker } = iphone({ standalone: true, permission: 'granted' });
    const client = testQueryClient();
    const invalidate = vi.spyOn(client, 'invalidateQueries');
    renderWith(<Bridge />, client);
    act(() => {
      worker.dispatchEvent(new MessageEvent('message', { data: { type: PUSH_RECEIVED, tag: '0ff1ce-question' } }));
    });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['notificaciones'] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['tu-turno'] });
  });
});
