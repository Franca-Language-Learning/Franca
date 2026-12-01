import { Checkbox as AriaCheckbox } from "react-aria-components";
import type { Components } from "../../../../contracts/ui/components";
import { useControlLabel } from "./useControlLabel";
import "./controls.css";

/** A checkbox from React Aria Components (story E13-004), with its EN mark beside it. */
export function Checkbox({ label, isSelected, onChange }: Components["Checkbox"]) {
  const { label: text, mark } = useControlLabel(label);
  return (
    <span className="choice">
      <AriaCheckbox className="choice__control" isSelected={isSelected} onChange={onChange}>
        <span className="choice__indicator choice__indicator--checkbox" aria-hidden="true" />
        <span className="choice__text">{text}</span>
      </AriaCheckbox>
      {mark}
    </span>
  );
}
