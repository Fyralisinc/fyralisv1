import { useId, useState } from "react";
import { FyralisMark } from "./ProductIcon";

export type GoalExplainRequest = {
  label: string;
  question: string;
  passage: string;
  evidenceId?: string;
};

export function GoalExplainButton({
  label,
  disabled = false,
  disabledReason,
  onClick,
}: {
  label: string;
  disabled?: boolean;
  disabledReason?: string;
  onClick: () => void;
}) {
  const tooltip = useId();
  const [visible, setVisible] = useState(false);
  return (
    <span
      className="goal-explain-control"
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
    >
      <button
        type="button"
        className="goal-explain-button"
        aria-label={`Explain more: ${label}`}
        aria-describedby={tooltip}
        aria-disabled={disabled}
        onFocus={() => setVisible(true)}
        onBlur={() => setVisible(false)}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            setVisible(false);
            event.stopPropagation();
          }
        }}
        onClick={() => {
          if (!disabled) {
            setVisible(false);
            onClick();
          }
        }}
      >
        <span className="goal-explain-mark" aria-hidden="true">
          <FyralisMark size={18} />
        </span>
      </button>
      <span
        id={tooltip}
        role="tooltip"
        className="goal-explain-tooltip"
        hidden={!visible}
      >
        {disabled
          ? `Explain more · ${disabledReason ?? "Ask is unavailable."}`
          : "Explain more"}
      </span>
    </span>
  );
}
