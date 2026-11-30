import { vi } from "vitest";

/** A MediaRecorder the test drives: emit() hands over a chunk. */
export class FakeMediaRecorder {
  static instances: FakeMediaRecorder[] = [];
  static isTypeSupported = (m: string) => m.startsWith("audio/webm");
  state = "inactive";
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstart: (() => void) | null = null;
  onstop: (() => void) | null = null;
  final: Blob | null = new Blob(["end"]);
  timeslice = 0;
  constructor(
    readonly stream: unknown,
    readonly options: { mimeType?: string; audioBitsPerSecond?: number },
  ) {
    FakeMediaRecorder.instances.push(this);
  }
  start(timeslice: number) {
    this.timeslice = timeslice;
    this.state = "recording";
    queueMicrotask(() => this.onstart?.());
  }
  pause() {
    this.state = "paused";
  }
  resume() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    queueMicrotask(() => {
      if (this.final) this.ondataavailable?.({ data: this.final });
      this.onstop?.();
    });
  }
  emit(text: string) {
    this.ondataavailable?.({ data: new Blob([text]) });
  }
}

export function installFakeMedia() {
  FakeMediaRecorder.instances = [];
  const track = { stop: vi.fn() };
  const getUserMedia = vi.fn(async () => ({ getTracks: () => [track] }));
  vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
  vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia } });
  return { track, getUserMedia };
}
