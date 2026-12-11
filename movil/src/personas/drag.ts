// Pure rules of the opportunity drag (Personas › Oportunidades), run on the UI thread while the finger moves: which
// stage group is under the finger, and how far the list scrolls near its edges. They live in compartido, since the
// PWA's touch drag on the phone uses the same ones.
export { autoScrollDelta, stageAt, type DropZone } from '@compartido/logic/drag';
