// A path the app does not have (an old link, a typo, a view of a later version): it says so inside the shell, with the
// bars still there, as the native app's +not-found screen; before, it sent to the office without a word.
import { ButtonLink, EmptyState, Page } from '../components/ui';

export function NoEncontrada() {
  return (
    <Page title="Esta vista no existe" width="narrow" hideTitle>
      <EmptyState
        title="Esta vista no existe"
        action={
          <ButtonLink to="/" replace variant="primary">
            Ir a la Oficina
          </ButtonLink>
        }
      >
        <p>El enlace apunta a algo que la app no tiene (o todavía no).</p>
      </EmptyState>
    </Page>
  );
}
