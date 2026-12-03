import { useRef, useState } from "react";
import { render, screen, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { useDialogFocus } from "./useDialogFocus";
function Fixture({
  handoff = false,
  menu = false,
}: {
  handoff?: boolean;
  menu?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLElement>(null);
  const next = useRef<HTMLInputElement>(null);
  useDialogFocus(ref, open, () => setOpen(false));
  const opener = (
    <button
      onClick={(e) => {
        if (menu) e.currentTarget.closest("details")!.open = false;
        setOpen(true);
      }}
    >
      Open review
    </button>
  );
  return (
    <>
      {menu ? (
        <details open>
          <summary>More</summary>
          {opener}
        </details>
      ) : (
        opener
      )}
      <input ref={next} aria-label="Ask input" />
      {open && (
        <section role="dialog" aria-label="Review" ref={ref} tabIndex={-1}>
          <button
            onClick={() => {
              if (handoff) next.current?.focus();
              setOpen(false);
            }}
          >
            Done
          </button>
          <button>Last action</button>
        </section>
      )}
    </>
  );
}
it("returns to the original opener and contains ordinary keyboard navigation", async () => {
  const user = userEvent.setup();
  render(<Fixture />);
  await user.click(screen.getByRole("button", { name: "Open review" }));
  expect(screen.getByRole("button", { name: "Done" })).toHaveFocus();
  await user.tab({ shift: true });
  expect(screen.getByRole("button", { name: "Last action" })).toHaveFocus();
  await user.tab();
  expect(screen.getByRole("button", { name: "Done" })).toHaveFocus();
  await user.keyboard("{Escape}");
  expect(screen.getByRole("button", { name: "Open review" })).toHaveFocus();
});
it("respects an explicit input handoff rather than restoring the old opener", async () => {
  const user = userEvent.setup();
  render(<Fixture handoff />);
  await user.click(screen.getByRole("button", { name: "Open review" }));
  await user.click(screen.getByRole("button", { name: "Done" }));
  expect(screen.getByRole("textbox", { name: "Ask input" })).toHaveFocus();
});
it("returns a phone review to More when its original menu has closed", async () => {
  const user = userEvent.setup();
  render(<Fixture menu />);
  await user.click(screen.getByRole("button", { name: "Open review" }));
  await user.keyboard("{Escape}");
  expect(screen.getByText("More")).toHaveFocus();
});
