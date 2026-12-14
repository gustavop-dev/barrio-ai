import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NARRATION, OfficeNarration } from './OfficeNarration';

const LINE = { text: 'Operación: ejecutando comentario aprobado', role: 'operador_cuenta' } as const;
const OTHER = { text: 'Copy A escribe el borrador', role: 'copywriter_a' } as const;

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

const advance = (ms: number) => act(() => void vi.advanceTimersByTime(ms));

describe('OfficeNarration', () => {
  it('uses the native app\'s timings', () => {
    expect(NARRATION).toEqual({ enterDelayMs: 60, enterMs: 180, exitMs: 120, holdMs: 3500, retireMs: 180 });
  });

  it('shows the line, holds it 3.5 s and retires the box after its exit', () => {
    render(<OfficeNarration line={LINE} revision={1} reduced={false} />);
    expect(screen.getByTestId('office-narration')).toHaveClass('animated');
    expect(screen.getByText(LINE.text)).toBeInTheDocument();
    advance(NARRATION.holdMs + NARRATION.retireMs - 1);
    expect(screen.getByTestId('office-narration')).toBeInTheDocument();
    advance(1);
    expect(screen.queryByTestId('office-narration')).not.toBeInTheDocument();
    // The live region stays, so the next line is read out.
    expect(document.querySelector('.of-now-region')).toHaveAttribute('aria-live', 'polite');
  });

  it('replaces the text while the old one leaves, and holds the new one its full time', () => {
    const { rerender } = render(<OfficeNarration line={LINE} revision={1} reduced={false} />);
    advance(2000);
    rerender(<OfficeNarration line={OTHER} revision={2} reduced={false} />);
    expect(screen.getByText(OTHER.text)).toBeInTheDocument();
    const leaving = screen.getByText(LINE.text).closest('.of-now-line');
    expect(leaving).toHaveClass('leaving');
    expect(leaving).toHaveAttribute('aria-hidden', 'true');
    advance(NARRATION.exitMs);
    expect(screen.queryByText(LINE.text)).not.toBeInTheDocument();
    // The first line's clock does not retire the second one.
    advance(NARRATION.holdMs - NARRATION.exitMs);
    expect(screen.getByText(OTHER.text)).toBeInTheDocument();
    advance(NARRATION.retireMs);
    expect(screen.queryByTestId('office-narration')).not.toBeInTheDocument();
  });

  it('shows the same words again when the engine narrates them again', () => {
    const { rerender } = render(<OfficeNarration line={LINE} revision={1} reduced={false} />);
    advance(NARRATION.holdMs + NARRATION.retireMs);
    expect(screen.queryByTestId('office-narration')).not.toBeInTheDocument();
    rerender(<OfficeNarration line={LINE} revision={2} reduced={false} />);
    expect(screen.getByText(LINE.text)).toBeInTheDocument();
    // Nothing leaves: the box had already retired.
    expect(document.querySelector('.of-now-line.leaving')).toBeNull();
  });

  it('with reduced motion it neither moves nor retires', () => {
    const { rerender } = render(<OfficeNarration line={LINE} revision={1} reduced />);
    expect(screen.getByTestId('office-narration')).not.toHaveClass('animated');
    advance(60_000);
    expect(screen.getByText(LINE.text)).toBeInTheDocument();
    rerender(<OfficeNarration line={OTHER} revision={2} reduced />);
    expect(screen.queryByText(LINE.text)).not.toBeInTheDocument();
    expect(screen.getByText(OTHER.text)).toBeInTheDocument();
  });

  it('shows nothing without a line', () => {
    render(<OfficeNarration line={null} revision={0} reduced={false} />);
    expect(screen.queryByTestId('office-narration')).not.toBeInTheDocument();
  });
});
