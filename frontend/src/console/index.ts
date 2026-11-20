/**
 * Test Console (PLATFORM-STANDARDS §6.2) — dev/test/demo only.
 * Console code must never be imported by product code; the shell mounts it
 * under /console only when meta.env ∈ dev|test|demo.
 */

export default {
  id: "console",
  routePath: "/console",
};
