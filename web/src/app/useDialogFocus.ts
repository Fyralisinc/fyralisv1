import { useLayoutEffect, useRef, type RefObject } from "react";

// Keep source inspection in its own keyboard layer and return to the same control.
export function useDialogFocus(
  ref: RefObject<HTMLElement | null>,
  open: boolean | string | undefined,
  onClose: () => void,
) {
  const close = useRef(onClose);
  close.current = onClose;
  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!open || !dialog) return;
    const previous = document.activeElement as HTMLElement | null;
    const previousPanel = previous?.closest<HTMLElement>(
      '[role="dialog"], .inspector',
    );
    const controls = () =>
      [
        ...dialog.querySelectorAll<HTMLElement>(
          'button:not(:disabled), a[href], input, textarea, select, summary, [tabindex="0"]',
        ),
      ].filter((element) => {
        const closed = element.closest("details:not([open])");
        return (
          !closed ||
          (element.tagName === "SUMMARY" && element.parentElement === closed)
        );
      });
    (
      dialog.querySelector<HTMLElement>("[data-dialog-initial-focus]") ??
      controls()[0] ??
      dialog
    ).focus({ preventScroll: true });
    const keydown = (event: KeyboardEvent) => {
      if (!dialog.contains(document.activeElement)) return;
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopImmediatePropagation();
        close.current();
      } else if (event.key === "Tab") {
        const items = controls();
        const first = items[0] ?? dialog;
        const last = items.at(-1) ?? dialog;
        if (
          event.shiftKey &&
          (document.activeElement === first ||
            document.activeElement === dialog)
        ) {
          event.preventDefault();
          last.focus();
        } else if (
          !event.shiftKey &&
          (document.activeElement === last || document.activeElement === dialog)
        ) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", keydown, true);
    return () => {
      window.removeEventListener("keydown", keydown, true);
      if (previous?.isConnected) previous.focus({ preventScroll: true });
      else if (previousPanel?.isConnected)
        previousPanel.focus({ preventScroll: true });
    };
  }, [open, ref]);
}
