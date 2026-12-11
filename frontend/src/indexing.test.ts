import { describe, expect, it } from "vitest";

import {
  embedDetail,
  failureMessage,
  INDEX_STAGES,
  isActive,
  stageLabel,
  stageProgress,
} from "./indexing";

describe("embedDetail", () => {
  it("shows chunks done, total, and a rounded percentage during the embed stage", () => {
    expect(embedDetail("embed", 120, 480)).toBe("120 of 480 chunks (25%)");
    expect(embedDetail("embed", 0, 480)).toBe("0 of 480 chunks (0%)");
    expect(embedDetail("embed", 480, 480)).toBe("480 of 480 chunks (100%)");
  });

  it("returns null outside the embed stage or when the total is not known", () => {
    expect(embedDetail("chunk", 10, 480)).toBeNull();
    expect(embedDetail(null, 10, 480)).toBeNull();
    expect(embedDetail("embed", null, 480)).toBeNull();
    expect(embedDetail("embed", 0, 0)).toBeNull();
  });
});

describe("failureMessage", () => {
  it("explains each known failure code in plain language", () => {
    expect(failureMessage("clone_failed")).toMatch(/download this repository from GitHub/);
    expect(failureMessage("embedding_failed")).toMatch(/Gemini free-tier quota/);
    expect(failureMessage("no_indexable_files")).toMatch(/No readable text files/);
    expect(failureMessage("repo_too_large")).toMatch(/too large/);
    expect(failureMessage("repo_too_many_files")).toMatch(/too many files/);
    expect(failureMessage("interrupted")).toMatch(/interrupted/);
  });

  it("never shows an empty message for a failed job without a reason", () => {
    expect(failureMessage(null)).toMatch(/Index it again/);
    expect(failureMessage(undefined)).toMatch(/Index it again/);
    expect(failureMessage("")).toMatch(/Index it again/);
  });

  it("keeps the raw code for an unknown reason so it can still be reported", () => {
    expect(failureMessage("some_new_code")).toBe("Indexing failed (some_new_code). Index it again to retry.");
  });
});

describe("stageLabel", () => {
  it("returns the label for every pipeline stage", () => {
    for (const stage of INDEX_STAGES) {
      expect(stageLabel(stage.key, "running")).toBe(stage.label);
    }
  });

  it("says waiting for a worker while queued, and starting while running with no stage yet", () => {
    expect(stageLabel(null, "queued")).toBe("Waiting for a worker");
    expect(stageLabel(null, "running")).toBe("Starting");
  });

  it("does not throw on an unknown stage", () => {
    expect(stageLabel("mystery", "running")).toBe("Starting");
  });
});

describe("stageProgress", () => {
  it("counts the current stage as completed, so the first stage is step 1", () => {
    expect(stageProgress("clone")).toEqual({ done: 1, total: INDEX_STAGES.length });
    expect(stageProgress("publish")).toEqual({ done: INDEX_STAGES.length, total: INDEX_STAGES.length });
  });

  it("reports zero completed stages when the stage is not known yet", () => {
    expect(stageProgress(null)).toEqual({ done: 0, total: INDEX_STAGES.length });
    expect(stageProgress("mystery")).toEqual({ done: 0, total: INDEX_STAGES.length });
  });

  it("moves forward through the pipeline in order", () => {
    const steps = INDEX_STAGES.map((s) => stageProgress(s.key).done);
    expect(steps).toEqual([...steps].sort((a, b) => a - b));
    expect(new Set(steps).size).toBe(steps.length);
  });
});

describe("isActive", () => {
  it("is true only for queued and running jobs", () => {
    expect(isActive("queued")).toBe(true);
    expect(isActive("running")).toBe(true);
    expect(isActive("done")).toBe(false);
    expect(isActive("failed")).toBe(false);
    expect(isActive(null)).toBe(false);
  });
});
