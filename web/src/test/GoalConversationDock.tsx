import { useState, type ComponentProps } from "react";
import { GoalConversation } from "../app/GoalConversation";
// Exercise the retained Goal/version conversation controller at its only composer location.
export function GoalConversationDock(
  props: ComponentProps<typeof GoalConversation>,
) {
  const [host, setHost] = useState<HTMLDivElement | null>(null);
  const [open, setOpen] = useState(false);
  return (
    <>
      <GoalConversation
        {...props}
        dock={{ host, open, present: open, close: () => setOpen(false) }}
      />
      <footer className="ask-dock">
        <button hidden={open} onClick={() => setOpen(true)}>
          Ask Fyralis
        </button>
        <section aria-label="Ask Fyralis" hidden={!open}>
          <div ref={setHost} />
        </section>
      </footer>
    </>
  );
}
