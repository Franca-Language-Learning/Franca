import { Switch as AriaSwitch } from "react-aria-components";
import type { Components } from "../../../../contracts/ui/components";
import { useControlLabel } from "./useControlLabel";
import "./controls.css";

/**
 * An on or off setting that takes effect at once, from React Aria Components (story E13-004). The EN mark is beside the
 * switch and not inside its label, so that pressing the mark does not turn the switch on or off.
 */
export function Switch({ label, isSelected, onChange }: Components["Switch"]) {
  const { label: text, mark } = useControlLabel(label);
  return (
    <span className="choice">
      <AriaSwitch className="choice__control switch" isSelected={isSelected} onChange={onChange}>
        <span className="switch__track" aria-hidden="true">
          <span className="switch__handle" />
        </span>
        <span className="choice__text">{text}</span>
      </AriaSwitch>
      {mark}
    </span>
  );
}
