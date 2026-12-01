import { Button as AriaButton } from "react-aria-components";
import type { Components } from "../../../../contracts/ui/components";
import { useControlLabel } from "./useControlLabel";
import "./controls.css";

/**
 * A button from React Aria Components (story E13-004), named by its label in the course language. The EN mark is beside
 * the button, and the two wrap as one unit. The primary variant is for the one main action in the your-turn surface.
 */
export function Button({ label, variant, onPress, type = "button", isDisabled, icon }: Components["Button"]) {
  const { label: text, mark } = useControlLabel(label);
  return (
    <span className="control-unit">
      <AriaButton className={`button button--${variant}`} type={type} onPress={onPress} isDisabled={isDisabled}>
        {icon !== undefined && (
          <span className="button__icon" aria-hidden="true">
            {icon}
          </span>
        )}
        {text}
      </AriaButton>
      {mark}
    </span>
  );
}
