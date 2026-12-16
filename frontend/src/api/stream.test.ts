import { describe, expect, it } from "vitest";

import { parseSseFrames } from "./client";

describe("parseSseFrames", () => {
  it("parses complete frames and keeps an unfinished tail", () => {
    const { frames, rest } = parseSseFrames(
      'event: text\ndata: {"type":"text","text":"Hi"}\n\nevent: text\ndata: {"type":"text","text":"!"',
    );
    expect(frames).toEqual([{ type: "text", text: "Hi" }]);
    expect(rest).toBe('event: text\ndata: {"type":"text","text":"!"');
  });

  it("completes a frame split across network chunks", () => {
    const first = parseSseFrames('event: done\ndata: {"type":"done","answer":"A');
    expect(first.frames).toEqual([]);
    const second = parseSseFrames(first.rest + '"}\n\n');
    expect(second.frames).toEqual([{ type: "done", answer: "A" }]);
    expect(second.rest).toBe("");
  });

  it("ignores frames without data lines", () => {
    const { frames } = parseSseFrames(": keep-alive\n\n");
    expect(frames).toEqual([]);
  });
});
