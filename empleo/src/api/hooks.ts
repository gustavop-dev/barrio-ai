import { useMutation, useQueryClient } from '@tanstack/react-query';
export const empleoKeys = {
  all: ['empleo'] as const,
  ofertas: ['empleo', 'ofertas'] as const,
  postulaciones: ['empleo', 'postulaciones'] as const,
  resumen: ['empleo', 'resumen'] as const,
  preguntas: ['empleo', 'preguntas'] as const,
  entrevistas: ['empleo', 'entrevistas'] as const,
  curriculums: ['empleo', 'curriculums'] as const,
};
export function useEmpleoMutation<T, V>(mutationFn: (variables: V) => Promise<T>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn,
    retry: false,
    networkMode: 'always',
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: empleoKeys.all });
    },
  });
}
