import { Dialog as AriaDialog, Heading, Modal, ModalOverlay, useLocale } from "react-aria-components";
import type { Components, ControlText } from "../../../../contracts/ui/components";
import { useControlLabel } from "./useControlLabel";
import "./controls.css";

/** The dialog's title as its heading, with the EN mark beside it. */
function Title({ title }: { title: ControlText }) {
  const { label, mark } = useControlLabel(title);
  return (
    <span className="dialog__title-row">
      <Heading slot="title" className="dialog__title">
        {label}
      </Heading>
      {mark}
    </span>
  );
}

/**
 * A modal dialog from React Aria Components (story E13-004), named by its title. Focus is kept inside it while it is
 * open and goes back to where it was after it closes. A dialog closes with Escape or a click outside it. An alert
 * dialog needs an answer, so it closes only through the buttons the screen puts in it.
 */
export function Dialog({ title, isOpen, onClose, children, role = "dialog" }: Components["Dialog"]) {
  const isAlert = role === "alertdialog";
  const { direction } = useLocale();
  return (
    <ModalOverlay
      className="dialog-overlay"
      isOpen={isOpen}
      onOpenChange={(open) => !open && onClose()}
      isDismissable={!isAlert}
      isKeyboardDismissDisabled={isAlert}
      dir={direction}
    >
      <Modal className="dialog-modal">
        <AriaDialog className="dialog" role={role}>
          <Title title={title} />
          {children}
        </AriaDialog>
      </Modal>
    </ModalOverlay>
  );
}
