// A page for the browser tests with React Aria components that the client's screens do not use yet, built and served
// under the security headers of infra/caddy/Caddyfile (vite.config.ts in this folder). The number field clears React
// Aria's live announcer each time its value changes while it has focus.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Group, Input, Label, NumberField } from "react-aria-components";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no element with id root");
createRoot(root).render(
  <StrictMode>
    <main>
      <NumberField defaultValue={0}>
        <Label>Number</Label>
        <Group>
          <Input />
        </Group>
      </NumberField>
    </main>
  </StrictMode>,
);
