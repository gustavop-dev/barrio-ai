// Paints the office in two steps. First the whole plan at 1× (one logical pixel per canvas pixel) into an offscreen
// canvas: every sprite and rectangle of the shared art sits on whole logical pixels, so this picture is exact. Then that
// picture goes onto the visible canvas through the view (where the plan is and how big), with nearest-neighbour sampling:
// the pixel art stays crisp at the desktop's integer scale and at the phone's fractional one (the plan fills the width,
// as in the native app), and moving the camera only repeats the second step. The offscreen canvas is created once.
import type { AtlasImage } from './atlas';
import type { OfficeEngine } from './engine';
import { PLAN_HEIGHT, PLAN_WIDTH } from './plan';
import { DEFAULT_PALETTE, drawScene, readPalette, type Palette } from './render';
import type { CharacterId, ZoneId } from './roles';

export interface SceneView {
  /** Top-left of the plan on the canvas, in CSS px. */
  x: number;
  y: number;
  /** CSS px per logical pixel. */
  scale: number;
}

/** Where the plan lands on the canvas, in device pixels: whole pixels, so nothing in it is resampled twice. */
export function planRect(view: SceneView, ratio: number): { x: number; y: number; width: number; height: number } {
  return {
    x: Math.round(view.x * ratio),
    y: Math.round(view.y * ratio),
    width: Math.round(PLAN_WIDTH * view.scale * ratio),
    height: Math.round(PLAN_HEIGHT * view.scale * ratio),
  };
}

export class SceneRenderer {
  private plan: HTMLCanvasElement | null = null;
  private planContext: CanvasRenderingContext2D | null = null;
  private palette: Palette | null = null;
  private painted = false;

  constructor(private readonly engine: OfficeEngine) {}

  private context(): CanvasRenderingContext2D | null {
    if (this.planContext) return this.planContext;
    if (typeof document === 'undefined') return null;
    this.plan ??= document.createElement('canvas');
    this.plan.width = PLAN_WIDTH;
    this.plan.height = PLAN_HEIGHT;
    this.planContext = this.plan.getContext('2d');
    return this.planContext;
  }

  /** Draws the scene as it is now (people, lights, bubbles, the selection) at 1×. */
  paint(atlas: AtlasImage | null, selectedRole: CharacterId | null, selectedZone: ZoneId | null) {
    const context = this.context();
    if (!context) return;
    this.palette ??= readPalette();
    drawScene(context, atlas, this.engine, { scale: 1, selectedRole, selectedZone, palette: this.palette });
    this.painted = true;
  }

  /**
   * Copies the 1× picture onto `canvas` through `view`; `ratio` is device pixels per CSS px of that canvas. Whatever the
   * plan does not cover shows the page's papel (a plan shorter than the scene, a pull past its top).
   */
  present(canvas: HTMLCanvasElement, view: SceneView, ratio: number) {
    if (!this.painted || !this.plan) return;
    const context = canvas.getContext('2d');
    if (!context) return;
    const rect = planRect(view, ratio);
    context.setTransform(1, 0, 0, 1, 0, 0);
    context.imageSmoothingEnabled = false;
    context.globalAlpha = 1;
    if (rect.x > 0 || rect.y > 0 || rect.x + rect.width < canvas.width || rect.y + rect.height < canvas.height) {
      context.fillStyle = this.palette?.papel ?? DEFAULT_PALETTE.papel;
      context.fillRect(0, 0, canvas.width, canvas.height);
    }
    context.drawImage(this.plan, 0, 0, PLAN_WIDTH, PLAN_HEIGHT, rect.x, rect.y, rect.width, rect.height);
  }
}
