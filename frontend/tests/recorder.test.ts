import { beforeEach, expect, test, vi } from "vitest";
import { micMessage, Recorder } from "../src/live/recorder";
import { FakeMediaRecorder, installFakeMedia } from "./fakeMedia";

let media: ReturnType<typeof installFakeMedia>;
beforeEach(() => {
  media = installFakeMedia();
});

const noWait = async () => {};
const text = (b: Blob) =>
  new Promise<string>((done) => {
    const r = new FileReader();
    r.onload = () => done(r.result as string);
    r.readAsText(b);
  });

test("uploads every chunk in order and releases the microphone", async () => {
  const sent: [number, string][] = [];
  const r = new Recorder(async (seq, data) => void sent.push([seq, await text(data)]), noWait);
  await r.start();
  const m = FakeMediaRecorder.instances[0]!;
  expect(m.timeslice).toBe(10_000);
  expect(m.options).toEqual({ mimeType: "audio/webm;codecs=opus", audioBitsPerSecond: 32_000 });
  m.emit("a");
  m.emit("b");
  expect(await r.stop()).toBe(3);
  expect(sent).toEqual([[0, "a"], [1, "b"], [2, "end"]]);
  expect(media.track.stop).toHaveBeenCalled();
});

test("empty chunks are not numbered", async () => {
  const seqs: number[] = [];
  const r = new Recorder(async (seq) => void seqs.push(seq), noWait);
  await r.start();
  FakeMediaRecorder.instances[0]!.emit("");
  expect(await r.stop()).toBe(1);
  expect(seqs).toEqual([0]);
});

test("a failed upload is retried", async () => {
  let calls = 0;
  const r = new Recorder(async () => {
    if (++calls < 3) throw new Error("network");
  }, noWait);
  await r.start();
  expect(await r.stop()).toBe(1);
  expect(calls).toBe(3);
});

test("stop can be called again after the network came back", async () => {
  let online = false;
  const upload = vi.fn(async () => {
    if (!online) throw new Error("network");
  });
  const r = new Recorder(upload, noWait);
  await r.start();
  FakeMediaRecorder.instances[0]!.emit("a");
  await expect(r.stop()).rejects.toThrow("could not be uploaded");
  online = true;
  expect(await r.stop()).toBe(2);
});

test("resend sends the chunks the server asked for", async () => {
  const seqs: number[] = [];
  const r = new Recorder(async (seq) => void seqs.push(seq), noWait);
  await r.start();
  FakeMediaRecorder.instances[0]!.emit("a");
  await r.stop();
  seqs.length = 0;
  await r.resend([1, 7]);
  expect(seqs).toEqual([1]);
});

test("pause and resume reach the MediaRecorder", async () => {
  const r = new Recorder(noWait, noWait);
  await r.start();
  const m = FakeMediaRecorder.instances[0]!;
  r.pause();
  expect(m.state).toBe("paused");
  r.resume();
  expect(m.state).toBe("recording");
});

test("cancel drops the recording and releases the microphone", async () => {
  const upload = vi.fn(noWait);
  const r = new Recorder(upload, noWait);
  await r.start();
  r.cancel();
  await Promise.resolve();
  expect(upload).not.toHaveBeenCalled();
  expect(media.track.stop).toHaveBeenCalled();
});

test("cancel while the permission prompt is open", async () => {
  const r = new Recorder(noWait, noWait);
  const starting = r.start();
  r.cancel();
  await starting;
  expect(FakeMediaRecorder.instances).toHaveLength(0);
  expect(media.track.stop).toHaveBeenCalled();
});

test("microphone errors are explained", () => {
  expect(micMessage({ name: "NotAllowedError" })).toContain("blocked the microphone");
  expect(micMessage({ name: "NotFoundError" })).toContain("No microphone");
  expect(micMessage(new Error("boom"))).toBe("boom");
});
