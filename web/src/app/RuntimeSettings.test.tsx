import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import {
  runtimeSettingsApi,
  type RuntimeSettingsDocument,
} from "../api/runtimeSettings";
import { RuntimeSettingsDialog } from "./RuntimeSettings";

afterEach(() => vi.restoreAllMocks());

function fixture(): RuntimeSettingsDocument {
  const settings = {
    automation: { enabled: false, learning_every_batches: 10 },
    assimilation: { batch_size: 30 },
    provider: { native_tool_calls: 128 },
    learning: { max_transitions: 64 },
    work: { max_model_calls: 10 },
    semantics: {
      assimilation: { max_search_rounds: 4 },
      ask: { max_search_rounds: 4 },
      goals: { max_search_rounds: 4 },
      learning: { max_search_rounds: 4 },
    },
  };
  return {
    revision: 1,
    active_revision: 1,
    restart_required: false,
    settings,
    active_settings: structuredClone(settings),
    automation_status: { status: "not_authorized" },
    schema: {
      properties: { automation: { $ref: "#/$defs/Automation" } },
      $defs: {
        Automation: {
          properties: {
            enabled: { title: "Enabled", type: "boolean" },
            learning_every_batches: {
              title: "Learning Every Batches",
              type: "integer",
              minimum: 1,
            },
          },
        },
      },
    },
    semantic_fields: {
      max_search_rounds: {
        title: "Max Search Rounds",
        type: "integer",
        minimum: 0,
        maximum: 4,
      },
    },
  };
}

it("saves only edited fields, shows active versus saved, and keeps draft through close and revision correction", async () => {
  const user = userEvent.setup(),
    doc = fixture();
  const read = vi.spyOn(runtimeSettingsApi, "read").mockResolvedValue(doc);
  const update = vi
    .spyOn(runtimeSettingsApi, "update")
    .mockRejectedValueOnce(
      new ApiError(
        409,
        "settings_changed",
        "Read the current revision and retry your edits.",
      ),
    );
  const close = vi.fn();
  const view = render(<RuntimeSettingsDialog open onClose={close} />);
  const cadence = await screen.findByLabelText(
    "Automatic work · Learning Every Batches",
  );
  expect(cadence).toHaveValue(10);
  expect(screen.getByText("Automatic work: not authorized.")).toBeVisible();
  await user.clear(cadence);
  await user.type(cadence, "12");
  await user.click(screen.getByRole("button", { name: "Save settings" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "current revision",
  );
  expect(update).toHaveBeenCalledWith(1, {
    "automation.learning_every_batches": 12,
  });
  const newer = fixture();
  newer.revision = 2;
  read.mockResolvedValue(newer);
  await user.click(
    screen.getByRole("button", { name: "Reload current settings" }),
  );
  await waitFor(() => expect(cadence).not.toBeDisabled());
  expect(cadence).toHaveValue(12);
  const saved = fixture();
  saved.revision = 3;
  saved.restart_required = true;
  saved.settings.automation = { enabled: false, learning_every_batches: 12 };
  update.mockResolvedValue(saved);
  await user.click(screen.getByRole("button", { name: "Save settings" }));
  expect(update).toHaveBeenLastCalledWith(2, {
    "automation.learning_every_batches": 12,
  });
  expect(
    await screen.findByText(/Saved revision 3 is pending restart/),
  ).toBeVisible();
  expect(screen.getAllByText(/Active: 10/).length).toBeGreaterThan(0);
  await user.click(screen.getByText("Ask search and reasoning"));
  const rounds = screen.getByLabelText(
    "Ask search and reasoning · Max Search Rounds",
  );
  expect(rounds).toHaveAttribute("max", "4");
  await user.clear(rounds);
  await user.type(rounds, "2");
  view.rerender(<RuntimeSettingsDialog open={false} onClose={close} />);
  read.mockResolvedValue(saved);
  view.rerender(<RuntimeSettingsDialog open onClose={close} />);
  await waitFor(() => expect(rounds).not.toBeDisabled());
  expect(
    screen.getByLabelText("Ask search and reasoning · Max Search Rounds"),
  ).toHaveValue(2);
  await user.keyboard("{Escape}");
  expect(close).toHaveBeenCalled();
});

it("retains inputs after server validation and clears privileged data when the grant is revoked", async () => {
  const user = userEvent.setup();
  const read = vi
    .spyOn(runtimeSettingsApi, "read")
    .mockResolvedValue(fixture());
  vi.spyOn(runtimeSettingsApi, "update").mockRejectedValue(
    new ApiError(422, "invalid_settings", "Use a positive cadence"),
  );
  render(<RuntimeSettingsDialog open onClose={() => {}} />);
  const cadence = await screen.findByLabelText(
    "Automatic work · Learning Every Batches",
  );
  await user.clear(cadence);
  await user.type(cadence, "11");
  await user.click(screen.getByRole("button", { name: "Save settings" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "positive cadence",
  );
  expect(cadence).toHaveValue(11);
  read.mockRejectedValue(new ApiError(403, "settings_denied"));
  await user.click(
    screen.getByRole("button", { name: "Reload current settings" }),
  );
  await waitFor(() =>
    expect(
      screen.queryByLabelText("Automatic work · Learning Every Batches"),
    ).not.toBeInTheDocument(),
  );
});
