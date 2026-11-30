import starlight from "@astrojs/starlight";
import { defineConfig } from "astro/config";

const repo = "https://github.com/oseiasdfarias/secure-agentic-supply-chain";

export default defineConfig({
  site: "https://oseiasdfarias.github.io",
  base: "/secure-agentic-supply-chain",
  integrations: [
    starlight({
      title: "Secure Agentic Supply Chain",
      description: "A local-first, AgentCore-ready multi-agent system with security and LGPD privacy by design.",
      logo: { light: "./src/assets/logo-light.svg", dark: "./src/assets/logo-dark.svg", replacesTitle: true },
      social: [{ icon: "github", label: "GitHub", href: repo }],
      editLink: { baseUrl: `${repo}/edit/develop/` },
      sidebar: [
        { label: "Start here", items: ["index", "getting-started"] },
        { label: "How it works", items: ["architecture", "security"] },
        { label: "How it was built", items: [{ autogenerate: { directory: "journal" } }] },
        { label: "Decisions (ADRs)", items: [{ autogenerate: { directory: "decisions" } }] },
      ],
    }),
  ],
});
