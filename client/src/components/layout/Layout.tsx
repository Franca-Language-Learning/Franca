import { useId } from "react";
import type { Components, ControlText } from "../../../../contracts/ui/components";
import { useControlLabel } from "../controls";
import "./layout.css";

/** The widest minimum column, in rem, that the style sheet has a rule for. */
const WIDEST_COLUMN_STEP = 40;

/**
 * The step of the style sheet for a minimum column width: the width rounded up to a whole rem, so that a column is at
 * least as wide as asked, from 1 to 40 rem. There are no style attributes under the Content-Security-Policy, so the
 * width is a data attribute with a rule for each step in layout.css.
 */
export function gridColumnStep(minColumn: `${number}rem`): number {
  const rem = Number.parseFloat(minColumn);
  return Math.min(WIDEST_COLUMN_STEP, Math.max(1, Math.ceil(rem)));
}

/** Children one above the other, with a space from the design tokens between them (story E13-004). */
export function Stack({ gap, children }: Components["Stack"]) {
  return (
    <div className="stack" data-gap={gap}>
      {children}
    </div>
  );
}

/** Children side by side, wrapping onto new lines as needed (story E13-004). */
export function Cluster({ gap, align = "center", justify = "start", children }: Components["Cluster"]) {
  return (
    <div className="cluster" data-gap={gap} data-align={align} data-justify={justify}>
      {children}
    </div>
  );
}

/** Columns at least minColumn wide, and one column when two do not fit (story E13-004). */
export function Grid({ gap, minColumn, children }: Components["Grid"]) {
  return (
    <div className="grid" data-gap={gap} data-min-column={gridColumnStep(minColumn)}>
      {children}
    </div>
  );
}

/** The heading of a panel, with its EN mark beside it. */
function PanelHeading({ id, label }: { id: string; label: ControlText }) {
  const { label: text, mark } = useControlLabel(label);
  return (
    <span className="panel__heading-row">
      <h2 id={id} className="panel__heading">
        {text}
      </h2>
      {mark}
    </span>
  );
}

/**
 * A region with one of the surfaces of the design language (story E13-004). With a label, it is a section with a
 * second-level heading that names it, so screen readers list it as a landmark.
 */
export function Panel({ surface, label, children }: Components["Panel"]) {
  const headingId = useId();
  if (!label) return <div className={`panel panel--${surface}`}>{children}</div>;
  return (
    <section className={`panel panel--${surface}`} aria-labelledby={headingId}>
      <PanelHeading id={headingId} label={label} />
      {children}
    </section>
  );
}
