/** Turns a recording of any browser into the one format the server accepts. */

export const MAX_SECONDS = 120;
const SAMPLE_RATE = 16_000; // enough for speech, and 32 kB per second

/** Browsers record WebM or MP4. Decoding with this context also changes the sample rate. */
export async function toWav(recording: Blob): Promise<Blob> {
  const context = new OfflineAudioContext(1, 1, SAMPLE_RATE);
  const audio = await context.decodeAudioData(await recording.arrayBuffer());
  return encodeWav(audio.getChannelData(0).subarray(0, MAX_SECONDS * SAMPLE_RATE));
}

/** Mono, 16 bits. `samples` are between -1 and 1. */
export function encodeWav(samples: Float32Array): Blob {
  const data = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (offset: number, value: string) =>
    Array.from(value).forEach((char, i) => data.setUint8(offset + i, char.charCodeAt(0)));
  text(0, "RIFF");
  data.setUint32(4, data.byteLength - 8, true);
  text(8, "WAVEfmt ");
  data.setUint32(16, 16, true); // length of this block
  data.setUint16(20, 1, true); // not compressed
  data.setUint16(22, 1, true); // channels
  data.setUint32(24, SAMPLE_RATE, true);
  data.setUint32(28, SAMPLE_RATE * 2, true); // bytes per second
  data.setUint16(32, 2, true); // bytes per sample
  data.setUint16(34, 16, true); // bits per sample
  text(36, "data");
  data.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, index) => {
    data.setInt16(44 + index * 2, Math.max(-1, Math.min(1, sample)) * 0x7fff, true);
  });
  return new Blob([data], { type: "audio/wav" });
}
