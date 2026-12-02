import type { LessonActivity } from "../../api/client";
import { useControlLabel } from "../../components/controls";
import { pageText } from "./text";

export type ActivityKind = LessonActivity["content"]["kind"];

/** The activity's name as its heading, with its EN mark beside it. */
export function ActivityHeading({ kind }: { kind: ActivityKind }) {
  const { label, mark } = useControlLabel(pageText(`activity.${kind}`));
  return (
    <span className="activity__heading-row">
      <h3 className="activity__heading">{label}</h3>
      {mark}
    </span>
  );
}
