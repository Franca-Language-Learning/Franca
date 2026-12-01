// The Vite configuration of Storybook: the React plugin only. The client's own configuration has the licence file and
// the security headers of the app, which Storybook does not need.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({ plugins: [react()] });
