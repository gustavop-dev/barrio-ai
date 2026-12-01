// The recorder's audio mode on each platform: on iOS the app's audio also plays with the ring/silent switch on silent.
import { act, render } from '@testing-library/react-native';
import { setAudioModeAsync } from 'expo-audio';
import { resetFakeAudio } from '@/test/fakeAudio';
import { PLAYBACK_MODE, RecorderProvider, useRecorder, type RecorderApi } from './recorder';

function Probe({ onApi }: { onApi: (api: RecorderApi) => void }) {
  onApi(useRecorder());
  return null;
}

/** Mounts the provider as if on `os`; returns the latest recorder API. */
async function mountOn(os: 'ios' | 'android'): Promise<() => RecorderApi> {
  const { Platform } = require('react-native');
  Platform.OS = os;
  let api: RecorderApi | null = null;
  await render(
    <RecorderProvider>
      <Probe onApi={(value) => (api = value)} />
    </RecorderProvider>,
  );
  return () => api!;
}

describe('audio mode of the recorder', () => {
  const { Platform } = require('react-native');
  const os = Platform.OS;
  beforeEach(() => resetFakeAudio());
  afterEach(() => {
    Platform.OS = os;
  });

  it('on iOS plays in silent mode from the start, records, and goes back to playing in silent mode', async () => {
    const api = await mountOn('ios');
    expect(setAudioModeAsync).toHaveBeenCalledTimes(1);
    expect(setAudioModeAsync).toHaveBeenLastCalledWith({ allowsRecording: false, playsInSilentMode: true });

    await act(async () => {
      await expect(api().start()).resolves.toBe(true);
    });
    expect(setAudioModeAsync).toHaveBeenLastCalledWith({ allowsRecording: true, playsInSilentMode: true });

    await act(async () => {
      await expect(api().stop()).resolves.toMatchObject({ uri: 'file:///cache/captura.m4a', mime: 'audio/mp4' });
    });
    expect(setAudioModeAsync).toHaveBeenLastCalledWith(PLAYBACK_MODE);
  });

  it('on Android leaves expo-audio alone until a recording starts, as before', async () => {
    const api = await mountOn('android');
    expect(setAudioModeAsync).not.toHaveBeenCalled();

    await act(async () => {
      await api().start();
    });
    await act(async () => {
      await api().stop();
    });
    expect(jest.mocked(setAudioModeAsync).mock.calls).toEqual([[{ allowsRecording: true, playsInSilentMode: true }], [PLAYBACK_MODE]]);
  });
});
