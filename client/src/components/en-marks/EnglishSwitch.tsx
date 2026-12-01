import { useState } from "react";
import { Switch } from "react-aria-components";
import { EnMark } from "./EnMark";
import { hasEnMark, useEnglishLayer } from "./EnglishLayer";
import { enMarkLabel } from "./text";
import "./en-marks.css";

export interface EnglishSwitchProps {
  /** The element name `english_switch` from the API (ElementName): tl is null when the pack has no name for it. */
  name: { tl: string | null; en: string };
  /** The BCP 47 code of the course language. */
  lang: string;
}

/**
 * The header switch that shows the English of every element (story E13-003), a switch from React Aria Components. Its
 * state is the learner's, from the EnglishLayerProvider. The switch's name is interface text on every screen, so its
 * EN mark is faded. The mark is beside the switch and not inside its label, so that pressing the mark does not turn
 * the switch on.
 */
export function EnglishSwitch({ name, lang }: EnglishSwitchProps) {
  const { enMarkSetting, showAllEnglish, onShowAllEnglishChange } = useEnglishLayer();
  const [isPressed, setPressed] = useState(false);
  const withMark = name.tl !== null && hasEnMark(enMarkSetting, "interface");
  const inEnglish = name.tl === null || showAllEnglish || (withMark && isPressed);

  return (
    <span className="english-switch">
      <Switch className="english-switch__control" isSelected={showAllEnglish} onChange={onShowAllEnglishChange}>
        <span className="english-switch__track" aria-hidden="true">
          <span className="english-switch__handle" />
        </span>
        {inEnglish ? <span lang="en">{name.en}</span> : <span lang={lang}>{name.tl}</span>}
      </Switch>
      {withMark && (
        <EnMark english={name.en} kind="label" emphasis="faded" isPressed={isPressed} onPressedChange={setPressed} label={enMarkLabel(name.tl ?? name.en)} />
      )}
    </span>
  );
}
