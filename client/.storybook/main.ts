// Storybook for the component library (story E13-004). It runs in development (`pnpm --filter @franca/client storybook`)
// and in the pipeline, where its stories are run as tests with an axe check (src/components/stories/stories.test.tsx)
// and the static Storybook is built to check that it builds. The app does not serve it.
import type { StorybookConfig } from "@storybook/react-vite";

const config: StorybookConfig = {
  framework: { name: "@storybook/react-vite", options: { builder: { viteConfigPath: ".storybook/vite.config.ts" } } },
  stories: ["../src/**/*.stories.tsx"],
  addons: ["@storybook/addon-a11y"],
  // No usage data is sent, and no check for a newer version is made.
  core: { disableTelemetry: true, disableWhatsNewNotifications: true },
};

export default config;
