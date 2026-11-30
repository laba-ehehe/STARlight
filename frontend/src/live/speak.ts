/** Read a prompt aloud, where the browser can. */
export function speak(text: string): void {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
}

export function hush(): void {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}
