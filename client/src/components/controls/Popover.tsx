import { useId } from "react";
import { Dialog, DialogTrigger, Popover as AriaPopover, useLocale } from "react-aria-components";
import type { Components } from "../../../../contracts/ui/components";
import { useEnglishLayer } from "../en-marks";
import { useMessage } from "../messages";
import { HiddenName } from "./useControlLabel";
import "./controls.css";

/**
 * A small panel attached to its trigger, such as the word card, from React Aria Components (story E13-004). The
 * trigger is a pressable element from React Aria, such as a Button or a tappable word. The panel opens when the
 * trigger is pressed, by a click, a tap, Enter or Space, and closes with Escape or a click outside it. Focus goes into
 * the panel while it is open. The label names the panel for screen readers and is not shown.
 */
export function Popover({ trigger, label, children }: Components["Popover"]) {
  const { showAllEnglish } = useEnglishLayer();
  const name = useMessage(label);
  const nameId = useId();
  const { direction } = useLocale();
  return (
    <DialogTrigger>
      {trigger}
      <AriaPopover className="popover" dir={direction}>
        <Dialog className="popover__dialog" aria-labelledby={nameId}>
          <HiddenName id={nameId} message={name} inEnglish={showAllEnglish} />
          {children}
        </Dialog>
      </AriaPopover>
    </DialogTrigger>
  );
}
