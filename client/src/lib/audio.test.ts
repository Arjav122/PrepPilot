import { expect, test } from "vitest";
import { encodeWav } from "./audio";

async function bytes(blob: Blob): Promise<DataView> {
  const reader = new FileReader();
  const done = new Promise((resolve) => (reader.onload = resolve));
  reader.readAsArrayBuffer(blob); // jsdom has no blob.arrayBuffer()
  await done;
  return new DataView(reader.result as ArrayBuffer);
}

test("a WAV file as the server reads it", async () => {
  const data = await bytes(encodeWav(new Float32Array([0, 1, -1, 5])));
  const text = (from: number, to: number) =>
    String.fromCharCode(...Array.from({ length: to - from }, (_, i) => data.getUint8(from + i)));
  expect([text(0, 4), text(8, 16), text(36, 40)]).toEqual(["RIFF", "WAVEfmt ", "data"]);
  expect(data.byteLength).toBe(52);
  expect(data.getUint32(4, true)).toBe(44); // the rest of the file
  expect([data.getUint16(22, true), data.getUint32(24, true)]).toEqual([1, 16_000]);
  expect(data.getUint32(40, true)).toBe(8); // four samples
  const samples = [44, 46, 48, 50].map((offset) => data.getInt16(offset, true));
  expect(samples).toEqual([0, 32767, -32767, 32767]); // too loud is cut off, not wrapped around
});
