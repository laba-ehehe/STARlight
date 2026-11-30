/**
 * Records one answer turn and uploads it in 10 s chunks while the student speaks.
 * One MediaRecorder per turn, because only the first chunk carries the file header.
 */
export const CHUNK_MS = 10_000;
export const RETRIES = 3;
const MIME_TYPES = ["audio/webm;codecs=opus", "audio/mp4"];

export type Upload = (seq: number, data: Blob) => Promise<void>;

export const MIC: MediaStreamConstraints = {
  audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
};

export class Recorder {
  private media: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private readonly chunks: Blob[] = [];
  private readonly failed = new Set<number>();
  private queue: Promise<void> = Promise.resolve();
  private stopped: Promise<void> | null = null;
  private cancelled = false;

  constructor(
    private readonly upload: Upload,
    private readonly wait: (ms: number) => Promise<void> = (ms) =>
      new Promise((done) => setTimeout(done, ms)),
  ) {}

  get recording(): boolean {
    return this.media !== null && this.media.state !== "inactive";
  }

  get chunkCount(): number {
    return this.chunks.length;
  }

  /** Resolves when the microphone is really recording. */
  async start(): Promise<void> {
    const mimeType = MIME_TYPES.find((m) => MediaRecorder.isTypeSupported(m));
    const stream = await navigator.mediaDevices.getUserMedia(MIC);
    if (this.cancelled) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    this.stream = stream;
    const media = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 32_000 });
    this.media = media;
    media.ondataavailable = (e) => {
      if (e.data.size > 0) this.add(e.data);
    };
    this.stopped = new Promise((done) => {
      media.onstop = () => {
        this.release();
        done();
      };
    });
    await new Promise<void>((started) => {
      media.onstart = () => started();
      media.start(CHUNK_MS);
    });
  }

  pause(): void {
    if (this.media?.state === "recording") this.media.pause();
  }

  resume(): void {
    if (this.media?.state === "paused") this.media.resume();
  }

  /** Stop, wait for the last upload and return the number of chunks. Safe to call again. */
  async stop(): Promise<number> {
    if (this.recording) this.media!.stop();
    await this.stopped;
    await this.queue;
    // Anything that failed while recording gets another round before we give up.
    for (const seq of [...this.failed]) await this.send(seq);
    if (this.failed.size > 0) throw new Error("Part of the recording could not be uploaded.");
    return this.chunks.length;
  }

  /** Send chunks again that the server reports missing. */
  async resend(seqs: number[]): Promise<void> {
    for (const seq of seqs) {
      if (seq < this.chunks.length) await this.send(seq);
    }
    if (this.failed.size > 0) throw new Error("Part of the recording could not be uploaded.");
  }

  /** Throw the recording away. */
  cancel(): void {
    this.cancelled = true;
    if (this.recording) this.media!.stop();
    this.release();
  }

  private add(data: Blob): void {
    const seq = this.chunks.push(data) - 1;
    this.queue = this.queue.then(() => this.send(seq));
  }

  private async send(seq: number): Promise<void> {
    for (let attempt = 0; attempt < RETRIES && !this.cancelled; attempt++) {
      if (attempt > 0) await this.wait(500 * 2 ** (attempt - 1));
      try {
        await this.upload(seq, this.chunks[seq]!);
        this.failed.delete(seq);
        return;
      } catch {
        this.failed.add(seq);
      }
    }
  }

  private release(): void {
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
  }
}

export function micMessage(e: unknown): string {
  const name = (e as { name?: string })?.name;
  if (name === "NotAllowedError" || name === "SecurityError")
    return "The browser blocked the microphone. Allow it in the address bar, then try again.";
  if (name === "NotFoundError") return "No microphone was found.";
  if (name === "NotReadableError") return "Another program is using the microphone.";
  return e instanceof Error ? e.message : "The microphone could not be started.";
}
