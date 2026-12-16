// Display helper for answers that contain inline citation markers such as "[3]" (spec 004).
// The markers are internal: the Sources list shows the evidence, so readers should not see the numbers.

const COMPLETE_MARKER = /(\s*)\[\d+\]/g;
// A marker still arriving while the answer streams, e.g. "[" or "[12". Hidden until it completes.
const PARTIAL_MARKER_AT_END = /\s*\[\d*$/;
const BEFORE_A_CITATION = /[\s.,;:!?)\]]/;

/**
 * The answer text as a reader should see it. A marker is removed when it follows a space, punctuation,
 * or another marker. A bracket written straight after a word, such as arr[0] in code, is kept.
 */
export function displayText(text: string): string {
  return text
    .replace(COMPLETE_MARKER, (match, space: string, offset: number, whole: string) => {
      const before = offset > 0 ? whole.charAt(offset - 1) : "";
      return space !== "" || before === "" || BEFORE_A_CITATION.test(before) ? "" : match;
    })
    .replace(PARTIAL_MARKER_AT_END, "");
}
