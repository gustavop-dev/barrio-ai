// Extraído de oficina/src/pages/turno/QuestionForm.tsx.
import type { Question, QuestionAnswer } from '../api/types';
export function buildAnswer(
  question: Question,
  value: string,
  text: string,
  publicUse: boolean,
): QuestionAnswer | null {
  const detail = text.trim();
  if (question.kind === 'confirm')
    return detail ? { text: detail, public_use: publicUse } : { accept: true, public_use: publicUse };
  switch (question.answer_type) {
    case 'yes_no':
      if (value !== 'si' && value !== 'no') return null;
      return detail ? { value, text: detail, public_use: publicUse } : { value, public_use: publicUse };
    case 'choice':
      return value ? { value, public_use: publicUse } : null;
    case 'number':
      return value.trim() !== '' && Number.isFinite(Number(value))
        ? { value: value.trim(), public_use: publicUse }
        : null;
    case 'date':
      return /^\d{4}-\d{2}-\d{2}$/.test(value) ? { value, public_use: publicUse } : null;
    default:
      return detail ? { text: detail, public_use: publicUse } : null;
  }
}
