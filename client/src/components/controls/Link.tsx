import { Link as AriaLink } from "react-aria-components";
import type { Components, MessageKey } from "../../../../contracts/ui/components";
import { useMessage } from "../messages";
import { BelongingText, useControlLabel } from "./useControlLabel";
import "./controls.css";

const OPENS_IN_A_NEW_TAB = { messageKey: "control.opens_in_new_tab" as MessageKey };

/**
 * A link from React Aria Components (story E13-004), with its EN mark beside it. An address outside the app opens in a
 * new tab, with no referrer. Its accessible name says that it opens in a new tab, and an arrow after the text shows it.
 *
 * The link is an ordinary <a href>, so a path in the app loads the page again until the app wraps its routes in React
 * Aria's RouterProvider.
 */
export function Link({ label, to, isExternal = false }: Components["Link"]) {
  const { label: text, mark, inEnglish } = useControlLabel(label);
  const newTab = useMessage(OPENS_IN_A_NEW_TAB);
  return (
    <span className="control-unit">
      <AriaLink className={isExternal ? "link link--external" : "link"} href={to} {...(isExternal && { target: "_blank", rel: "noopener noreferrer" })}>
        {text}
        {isExternal && (
          <>
            {" "}
            <span className="visually-hidden">
              (<BelongingText message={newTab} inEnglish={inEnglish} />)
            </span>
          </>
        )}
      </AriaLink>
      {mark}
    </span>
  );
}
