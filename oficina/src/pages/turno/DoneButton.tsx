import { IconCheck } from '../../components/icons';

/**
 * The button that resolved a card turns into a check (the app's DoneButton): same size, filled in 0ff1ce-hondo, the
 * label gives way to a check that grows in. Screen readers still hear the action, now disabled.
 */
export function DoneButton({ label, block, testId }: { label: string; block?: boolean; testId?: string }) {
  return (
    <button type="button" className={['btn', 'turno-done', block ? 'block' : ''].filter(Boolean).join(' ')} aria-label={label} aria-disabled="true" data-testid={testId ?? 'turno-done'}>
      <IconCheck size={20} />
    </button>
  );
}
