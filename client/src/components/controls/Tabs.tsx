import { Tab as AriaTab, TabList, TabPanel, Tabs as AriaTabs } from "react-aria-components";
import type { Tab, TabsProps } from "../../../../contracts/ui/components";
import { useEnglishLayer } from "../en-marks";
import { shownText, useMessage } from "../messages";
import { BelongingText } from "./useControlLabel";
import "./controls.css";

/** The name of a tab. A tab cannot hold a button, so it has no EN mark; it is in English while the header switch is on. */
function TabName<Id extends string>({ tab, inEnglish }: { tab: Tab<Id>; inEnglish: boolean }) {
  return (
    <AriaTab className="tabs__tab" id={tab.id}>
      <BelongingText message={useMessage(tab.label)} inEnglish={inEnglish} />
    </AriaTab>
  );
}

/**
 * Tabs from React Aria Components (story E13-004). The label names the tab list for screen readers and is not shown.
 * The learner moves between the tabs with the arrow keys, and the panel of the selected tab is shown under them.
 */
export function Tabs<Id extends string>({ label, tabs, selected, onSelect }: TabsProps<Id>) {
  const { showAllEnglish } = useEnglishLayer();
  const name = shownText(useMessage(label), showAllEnglish);
  return (
    <AriaTabs className="tabs" selectedKey={selected} onSelectionChange={(id) => onSelect(String(id) as Id)}>
      <TabList className="tabs__list" aria-label={name.text}>
        {tabs.map((tab) => (
          <TabName key={tab.id} tab={tab} inEnglish={showAllEnglish} />
        ))}
      </TabList>
      {tabs.map((tab) => (
        <TabPanel key={tab.id} className="tabs__panel" id={tab.id}>
          {tab.panel}
        </TabPanel>
      ))}
    </AriaTabs>
  );
}
