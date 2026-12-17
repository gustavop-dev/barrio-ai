import { APP_NAME } from './ui/Page';

/**
 * The screen shown while the app finds out who is there, drawn as the launch image iOS shows before it
 * (public/icons/arranque: papel with the isotype in the middle, 112 px wide), so opening the installed app is one still
 * picture until the first view is ready. The words sit under the mark without moving it.
 */
export function Splash({ label }: { label: string }) {
  return (
    <div className="splash" role="status" aria-live="polite">
      <img src="/brand/isotipo.svg" alt={APP_NAME} width={112} height={112} />
      <div className="splash-status">
        <p>{label}</p>
        <div className="splash-dots" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
      </div>
    </div>
  );
}
