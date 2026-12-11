import { useId } from 'react';

export interface Option<T extends string> {
  value: T;
  label: string;
  hint?: string;
}

export interface OptionListProps<T extends string> {
  legend: string;
  options: readonly Option<T>[];
  value: T | null;
  onChange: (value: T) => void;
  disabled?: boolean;
}

/** The app's `Options` on the web: the choices in view as a list of radios (no dropdown to open on the phone). */
export function OptionList<T extends string>({ legend, options, value, onChange, disabled }: OptionListProps<T>) {
  const name = useId();
  return (
    <fieldset className="turno-options" disabled={disabled}>
      <legend className="turno-legend">{legend}</legend>
      {options.map((option) => (
        <label key={option.value} className="turno-option">
          <input type="radio" name={name} value={option.value} checked={value === option.value} onChange={() => onChange(option.value)} />
          <span className="turno-option-text">
            <span>{option.label}</span>
            {option.hint ? <span className="turno-option-hint">{option.hint}</span> : null}
          </span>
        </label>
      ))}
    </fieldset>
  );
}
