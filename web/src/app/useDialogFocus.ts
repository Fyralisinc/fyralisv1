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
    const visible = (element: HTMLElement) => {
      if (
        element.closest(
          '[hidden], [inert], [aria-hidden="true"], .workspace-hidden',
        )
      )
        return false;
      for (
        let parent: HTMLElement | null = element;
        parent;
        parent = parent.parentElement
      ) {
        const style = getComputedStyle(parent);
        if (style.display === "none" || style.visibility === "hidden")
          return false;
        if (
          parent instanceof HTMLDetailsElement &&
          !parent.open &&
          !parent.querySelector(":scope > summary")?.contains(element)
        )
          return false;
      }
      return true;
    };
    const controls = () =>
      [
        ...dialog.querySelectorAll<HTMLElement>(
          'button, a[href], input:not([type="hidden"]), textarea, select, summary, [tabindex="0"]',
        ),
      ].filter(
        (element) =>
          !element.matches(":disabled") &&
          !element.matches('[tabindex^="-"]') &&
          visible(element),
      );
    const initial = controls();
    (
      initial.find((element) =>
        element.hasAttribute("data-dialog-initial-focus"),
      ) ??
      initial[0] ??
      dialog
    ).focus({ preventScroll: true });
    let focused = document.activeElement as HTMLElement | null;
    const rememberFocus = (event: FocusEvent) => {
      if (!(event.target instanceof HTMLElement)) return;
      if (dialog.contains(event.target)) focused = event.target;
      else if (event.target !== document.body) focused = null;
    };
    // Disabling/removing the clicked submitter can leave native focus on body.
    // Recover only that lost control; an explicit handoff to another surface wins.
    const recoverFocus = () => {
      if (!focused || !dialog.isConnected || !visible(dialog)) return;
      const active = document.activeElement;
      if (active !== document.body && active !== focused) return;
      if (
        focused.isConnected &&
        !focused.matches(":disabled") &&
        visible(focused)
      )
        return;
      (controls()[0] ?? dialog).focus({ preventScroll: true });
    };
    const changes = new MutationObserver(recoverFocus);
    changes.observe(dialog, {
      attributes: true,
      attributeFilter: ["disabled"],
      childList: true,
      subtree: true,
    });
    window.addEventListener("focusin", rememberFocus, true);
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
      changes.disconnect();
      window.removeEventListener("focusin", rememberFocus, true);
      window.removeEventListener("keydown", keydown, true);
      const active = document.activeElement;
      if (
        active !== document.body &&
        active?.isConnected &&
        !dialog.contains(active)
      )
        return;
      const available = (element: HTMLElement | null | undefined) =>
        element?.isConnected &&
        !element.closest(
          '[hidden], [inert], [aria-hidden="true"], .workspace-hidden',
        );
      const closedMenu = previous?.closest<HTMLDetailsElement>(
        "details:not([open])",
      );
      const target =
        closedMenu?.querySelector<HTMLElement>("summary") ?? previous;
      if (available(target)) target?.focus({ preventScroll: true });
      else if (available(previousPanel))
        previousPanel?.focus({ preventScroll: true });
    };
  }, [open, ref]);
}
