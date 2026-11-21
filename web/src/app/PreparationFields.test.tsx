import { render, screen, fireEvent } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { PreparationFields } from "./PreparationFields";

it("corrects literal scalar/list inputs using the native contract without JSON syntax", () => {
  const submit = vi.fn();
  render(
    <PreparationFields
      feedback={{
        status: "needs_clarification",
        message: "Choose inputs",
        inputs: {
          slots: [
            {
              key: "delivery_locations",
              type: "reference",
              required: true,
              many: true,
            },
            { key: "sample_limit", type: "integer", required: true },
            { key: "include_closed", type: "boolean", required: true },
          ],
          values: {},
          locked_values: {},
          unknown_keys: ["unbound_label"],
        },
      }}
      onSubmit={submit}
    />,
  );
  fireEvent.change(
    screen.getByRole("textbox", { name: /delivery locations/ }),
    { target: { value: "a\nb" } },
  );
  fireEvent.change(screen.getByRole("spinbutton", { name: "sample limit" }), {
    target: { value: "3" },
  });
  fireEvent.change(screen.getByRole("combobox", { name: "include closed" }), {
    target: { value: "false" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Use these inputs" }));
  expect(submit).toHaveBeenCalledWith({
    delivery_locations: ["a", "b"],
    sample_limit: 3,
    include_closed: false,
  });
});

it.each(["denied", "unavailable"] as const)(
  "keeps %s feedback visible without a misleading correction form",
  (status) => {
    render(
      <PreparationFields
        feedback={{ status, message: "Restore the actual current permission" }}
        onSubmit={vi.fn()}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Restore the actual current permission",
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  },
);

it("explains declared meaning and constraints before accepting an explicit correction", () => {
  const submit = vi.fn();
  render(
    <PreparationFields
      feedback={{
        status: "needs_clarification",
        message: "Choose the current source scope",
        slot: "delivery_locations",
        alternatives: ["Original orders", "Reviewed receipts"],
        inputs: {
          slots: [
            {
              key: "delivery_locations",
              description:
                "Sources whose original records should be inspected.",
              type: "reference",
              reference_kind: "resource",
              required: true,
              many: true,
              max_items: 2,
            },
            {
              key: "sample_limit",
              description: "Number of records to inspect from each source.",
              type: "integer",
              required: true,
              minimum: "1",
              maximum: "5",
            },
          ],
          values: {},
          locked_values: {},
          unknown_keys: [],
        },
      }}
      onSubmit={submit}
    />,
  );
  const sources = screen.getByRole("textbox", { name: "delivery locations" });
  const count = screen.getByRole("spinbutton", { name: "sample limit" });
  expect(sources).toHaveAccessibleDescription(/Sources whose original records/);
  expect(sources).toHaveAccessibleDescription(/current resource name or ID/);
  expect(sources).toHaveAccessibleDescription(/at most 2/);
  expect(count).toHaveAccessibleDescription(/Number of records/);
  expect(count).toHaveAttribute("min", "1");
  expect(count).toHaveAttribute("max", "5");
  expect(
    screen.getByRole("list", {
      name: "Current choices for delivery locations",
    }),
  ).toHaveTextContent("Original orders");
  fireEvent.change(sources, {
    target: { value: "Original orders\nReviewed receipts\nOther" },
  });
  fireEvent.change(count, { target: { value: "3" } });
  fireEvent.submit(sources.closest("form")!);
  expect(submit).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toHaveTextContent(/at most 2/);
  expect(sources).toHaveValue("Original orders\nReviewed receipts\nOther");
  fireEvent.change(sources, {
    target: { value: "Original orders\nReviewed receipts" },
  });
  fireEvent.change(count, { target: { value: "6" } });
  fireEvent.submit(sources.closest("form")!);
  expect(submit).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toHaveTextContent(/at most 5/);
  fireEvent.change(count, { target: { value: "3" } });
  fireEvent.submit(sources.closest("form")!);
  expect(submit).toHaveBeenCalledWith({
    delivery_locations: ["Original orders", "Reviewed receipts"],
    sample_limit: 3,
  });
});

it("preserves exact decimal/date text and excludes locked native terms", () => {
  const submit = vi.fn();
  render(
    <PreparationFields
      feedback={{
        status: "needs_clarification",
        message: "Confirm the case values",
        inputs: {
          slots: [
            { key: "work_id", type: "string", required: true },
            {
              key: "amount",
              type: "decimal",
              required: true,
              minimum: "0.01",
              maximum: "100",
            },
            { key: "as_of", type: "datetime", required: true },
          ],
          values: {},
          locked_values: { work_id: "issued-native-work" },
          unknown_keys: [],
        },
      }}
      onSubmit={submit}
    />,
  );
  expect(
    screen.queryByRole("textbox", { name: "work id" }),
  ).not.toBeInTheDocument();
  const amount = screen.getByRole("textbox", { name: "amount" });
  expect(amount).toHaveAttribute("inputmode", "decimal");
  expect(amount).toHaveAccessibleDescription(/Minimum: 0.01.*Maximum: 100/);
  const date = screen.getByRole("textbox", { name: "as of" });
  expect(date).toHaveAccessibleDescription(/date, time and time zone/);
  fireEvent.change(amount, { target: { value: "12.3400" } });
  fireEvent.change(date, { target: { value: "2026-11-09T17:00:00+05:45" } });
  fireEvent.submit(amount.closest("form")!);
  expect(submit).toHaveBeenCalledWith({
    amount: "12.3400",
    as_of: "2026-11-09T17:00:00+05:45",
  });
});
