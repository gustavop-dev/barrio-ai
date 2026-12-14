import { Outlet, useMatch, useSearchParams } from 'react-router-dom';
import { EmptyState, Page, TabBar } from '../components/ui';
import { PHONE_LAYOUT, useMedia } from '../lib/media';
import { Barrio } from './personas/Barrio';
import { Conexiones } from './personas/Conexiones';
import { Oportunidades } from './personas/Oportunidades';
import { Referentes } from './personas/Referentes';
import { Comunidad } from './personas/Comunidad';
import './personas/personas.css';

/** The first tab: Conexiones on the phone (as the native app), Barrio (the whole funnel) on the desktop. */
type People = 'conexiones' | 'barrio';
type Tab = People | 'oportunidades' | 'referentes' | 'comunidad';

const OTHER_TABS: readonly { value: Tab; label: string }[] = [
  { value: 'oportunidades', label: 'Oportunidades' },
  { value: 'referentes', label: 'Referentes' },
  { value: 'comunidad', label: 'Comunidad' },
];

function readTab(value: string | null, people: People): Tab {
  return value === 'oportunidades' || value === 'referentes' || value === 'comunidad' ? value : people;
}

/**
 * /personas: Conexiones (phone) or Barrio (desktop), Oportunidades, Referentes and Comunidad. The person card
 * (/personas/:contactId) is the nested route: next to the list from 1100px, its own screen below.
 */
export function Personas() {
  const [params, setParams] = useSearchParams();
  const match = useMatch('/personas/:contactId');
  const contactId = match?.params.contactId ?? '';
  const phone = useMedia(PHONE_LAYOUT);
  const people: People = phone ? 'conexiones' : 'barrio';
  const tabs: readonly { value: Tab; label: string }[] = [{ value: people, label: phone ? 'Conexiones' : 'Barrio' }, ...OTHER_TABS];
  const tab = contactId ? people : readTab(params.get('pestana'), people);

  // Each tab starts clean: the list's filters do not apply to the others.
  const choose = (next: Tab) => setParams(next === people ? {} : { pestana: next });

  return (
    <div className={contactId ? 'personas has-detail' : 'personas'}>
      <Page title="Personas">
        <div className="personas-tabs">
          <TabBar label="Personas" tabs={tabs} value={tab} onChange={choose} idPrefix="personas" />
        </div>
        <div id={`personas-${tab}-panel`} role="tabpanel" aria-labelledby={`personas-${tab}`} className="personas-panel">
          {tab === people ? (
            <div className="split list-detail personas-split">
              <div className="personas-list">{phone ? <Conexiones selectedId={contactId} /> : <Barrio selectedId={contactId} />}</div>
              <div className="personas-detail">
                {contactId ? (
                  <Outlet />
                ) : (
                  <div className="personas-placeholder">
                    <EmptyState title="Elige a alguien de la lista">Verás su recorrido, el siguiente paso, por qué encaja y tus notas.</EmptyState>
                  </div>
                )}
              </div>
            </div>
          ) : null}
          {tab === 'oportunidades' ? <Oportunidades /> : null}
          {tab === 'referentes' ? <Referentes /> : null}
          {tab === 'comunidad' ? <Comunidad /> : null}
        </div>
      </Page>
    </div>
  );
}
