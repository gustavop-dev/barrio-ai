// Ajustes › Lo que el equipo sabe de ti (link) and Sesión y Acerca de (logout, version, art credit).
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ART_CREDIT, ART_CREDIT_URL, factsLabel, sessionLabel } from '../../../../compartido/src/logic/ajustes';
import { logout } from '../../api/endpoints';
import { useAjustes, useYo } from '../../api/hooks';
import { keys } from '../../api/queryClient';
import { forgetOpenSession, SIGNED_OUT, useSession } from '../../auth/session';
import { disablePushForLogout } from '../../push/push';
import { IconChevronRight } from '../../components/icons';
import { Button, Card, ConfirmModal, ExternalLink, Section } from '../../components/ui';
import { Row } from './shared';

/** Same as package.json. */
export const APP_VERSION = '0.1.0';

export function SabeLink() {
  const ajustes = useAjustes();
  const count = ajustes.data?.facts_count;
  return (
    <section id="sabe" aria-label="Lo que el equipo sabe de ti">
      <Link to="/tu-turno/sabe" className="card aj-linkcard">
        <span className="aj-linkcard-text">
          <span className="t-cuerpo">Lo que el equipo sabe de ti</span>
          <span className="t-detalle text-suave">
            {factsLabel(count)}
          </span>
        </span>
        <IconChevronRight size={22} />
      </Link>
    </section>
  );
}

export function SesionSection() {
  const session = useSession();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [leaving, setLeaving] = useState(false);
  // As the native app: this device's push goes first (while the session can still tell the server), then the session.
  const signOut = useMutation({
    mutationFn: async () => {
      await disablePushForLogout();
      await logout();
    },
    onSuccess: () => {
      forgetOpenSession();
      queryClient.clear();
      queryClient.setQueryData(keys.session, SIGNED_OUT);
      navigate('/login', { replace: true });
    },
  });
  const user = session.data?.user;
  const yo = useYo(); // her member and organization (GET /api/v1/yo), never a fixed name

  return (
    <Section label="Sesión y Acerca de" id="sesion">
      <Card className="aj-card">
        <p className="t-cuerpo">{user ? sessionLabel(user.username, yo.data) : 'Sin sesión.'}</p>
        <Button
          variant="secondary"
          block
          onClick={() => {
            signOut.reset();
            setLeaving(true);
          }}
        >
          Cerrar sesión
        </Button>
        <p className="t-detalle text-suave">Cerrar sesión en este dispositivo también apaga sus avisos.</p>
      </Card>
      {leaving ? (
        <ConfirmModal
          title="Cerrar sesión"
          tone="danger"
          confirmLabel="Cerrar sesión"
          busyLabel="Cerrando…"
          busy={signOut.isPending}
          error={signOut.error}
          onConfirm={() => signOut.mutate()}
          onClose={() => setLeaving(false)}
        >
          <p>Este dispositivo deja de recibir avisos. Para volver, entra con tu usuario y contraseña.</p>
        </ConfirmModal>
      ) : null}
      <Card className="aj-card aj-card-tight">
        <Row label="Versión">oficina {APP_VERSION}</Row>
        <div className="aj-credit">
          <p className="t-detalle text-suave">{ART_CREDIT}</p>
          <ExternalLink href={ART_CREDIT_URL} className="aj-credit-link">
            <span className="vh">LimeZu en itch.io</span>
          </ExternalLink>
        </div>
      </Card>
    </Section>
  );
}
