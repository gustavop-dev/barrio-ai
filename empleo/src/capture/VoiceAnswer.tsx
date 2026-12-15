import { useEffect, useState } from 'react';
import { Recorder, useRecorder, audioFilename, mmss, type RecordedAudio } from './recorder';
import { Wave, useAudioPlayback } from './parts';
import { ErrorNote } from '../components/ui';
import { createCaptura, getCaptura, isProcessing } from '../api/empleo';
import { CAPTURE_LIMITS } from '../api/capturas';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { empleoKeys, useEmpleoMutation } from '../api/hooks';
function Preview({ audio }: { audio: RecordedAudio }) {
  const playback = useAudioPlayback(audio.blob);
  return (
    <div className="row">
      <Wave levels={audio.levels} />
      <button type="button" onClick={playback.toggle}>
        {playback.playing ? 'Pausar audio' : 'Escuchar audio'}
      </button>
      <span>{mmss(audio.duration)}</span>
    </div>
  );
}
export function VoiceAnswer({ questionId, onClose }: { questionId: string; onClose: () => void }) {
  const [recorder, setRecorder] = useState<Recorder | null>(null);
  const [audio, setAudio] = useState<RecordedAudio | null>(null);
  const snapshot = useRecorder(recorder);
  const client = useQueryClient();
  useEffect(
    () => () => {
      void recorder?.discard();
    },
    [recorder],
  );
  const recorded = audio || recorder?.autoStopped;
  const mutation = useEmpleoMutation(async () => {
    if (!recorded) throw new Error('Graba una respuesta primero.');
    if (!recorded.blob.size || recorded.blob.size > CAPTURE_LIMITS.audioBytes)
      throw new Error('El audio está vacío o supera 25 MB. Vuelve a grabarlo.');
    return createCaptura({
      audio: {
        blob: recorded.blob,
        filename: audioFilename(recorded.mime),
        durationS: recorded.duration,
      },
      para: 'respuesta',
      contexto: { tipo: 'pregunta', id: questionId },
      publicUse: false,
    });
  });
  const capture = useQuery({
    queryKey: ['captura-empleo', mutation.data?.id],
    queryFn: () => getCaptura(mutation.data!.id),
    enabled: Boolean(mutation.data),
    initialData: mutation.data,
    refetchInterval: (query) => (query.state.data && isProcessing(query.state.data.state) ? 2500 : false),
  });
  const finished = capture.data && !isProcessing(capture.data.state) && capture.data.state !== 'error';
  useEffect(() => {
    if (finished) void client.invalidateQueries({ queryKey: empleoKeys.all });
  }, [finished, client]);
  return (
    <div
      className="voice"
      data-unsaved={Boolean(recorded || recorder?.active) && !mutation.isSuccess}
      aria-busy={mutation.isPending}
    >
      <p className="small muted">Tu nota se envía al equipo al tocar «Enviar audio». Máximo 30 minutos.</p>
      {!mutation.isSuccess && (
        <>
          {!recorder && (
            <button type="button" onClick={() => setRecorder(Recorder.start())}>
              Empezar grabación
            </button>
          )}
          {recorder?.active && (
            <>
              <div className="row">
                <Wave levels={snapshot.levels} />
                <span role="status">
                  {snapshot.state === 'starting' ? 'Abriendo micrófono…' : `Grabando ${mmss(snapshot.elapsed)}`}
                </span>
              </div>
              <button
                type="button"
                disabled={snapshot.state === 'starting'}
                onClick={() => {
                  void recorder.stop().then(setAudio);
                }}
              >
                Detener grabación
              </button>
            </>
          )}
          <ErrorNote error={recorder?.problem} />
          {recorder?.problem && (
            <>
              {recorder.problem.problem === 'denied' && (
                <p className="small muted">
                  Para desbloquearlo, toca el candado junto a la dirección (o Ajustes del navegador → Permisos del
                  sitio), permite el micrófono para 02 y vuelve a intentarlo.
                </p>
              )}
              <button type="button" className="primary" onClick={() => setRecorder(Recorder.start())}>
                Intentar de nuevo
              </button>
            </>
          )}
          {recorded && (
            <>
              <Preview audio={recorded} />
              <button type="button" className="primary" disabled={mutation.isPending} onClick={() => mutation.mutate()}>
                {mutation.isPending ? 'Enviando…' : 'Enviar audio'}
              </button>
            </>
          )}
          <ErrorNote error={mutation.error} />
          <button type="button" disabled={mutation.isPending} onClick={onClose}>
            {recorder?.problem ? 'Responder con texto' : 'Cancelar audio'}
          </button>
        </>
      )}
      {mutation.isSuccess && (
        <>
          <p role="status">
            {finished
              ? 'Respuesta de audio procesada.'
              : capture.data?.state === 'error'
                ? 'No se pudo procesar el audio. Puedes volver a responder.'
                : 'Audio recibido. El equipo está procesando tu respuesta…'}
          </p>
          {capture.data?.state === 'error' && <p role="alert">{capture.data.error}</p>}
          <ErrorNote
            error={capture.error}
            onRetry={() => {
              void capture.refetch();
            }}
          />
          <button type="button" onClick={onClose}>
            Volver a la pregunta
          </button>
        </>
      )}
    </div>
  );
}
