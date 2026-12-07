
import { spawn } from "node:child_process";
import { cpSync, existsSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";

const root = process.cwd();
const standalone = resolve(root, ".next/standalone");
const staticAssets = resolve(root, ".next/static");
const publicAssets = resolve(root, "public");

const standaloneNext = resolve(standalone, ".next");

// Verify the production build exists.
const server = resolve(standalone, "server.js");

if (!existsSync(server)) {
  throw new Error(
    "Standalone server not found. Run npm run build first.",
  );
}

// Prepare the same asset structure used by the Dockerfile.
mkdirSync(standaloneNext, { recursive: true });

if (existsSync(staticAssets)) {
  cpSync(
    staticAssets,
    resolve(standaloneNext, "static"),
    { recursive: true },
  );
}

if (existsSync(publicAssets)) {
  cpSync(
    publicAssets,
    resolve(standalone, "public"),
    { recursive: true },
  );
}

// Launch the actual Next.js standalone server.
const child = spawn(process.execPath, [server], {
  cwd: standalone,
  env: {
    ...process.env,
    NODE_ENV: "production",
    HOSTNAME: "127.0.0.1",
    PORT: process.env.PORT ?? "3100",
  },
  stdio: "inherit",
});

child.on("error", (error) => {
  console.error("Failed to start standalone server:", error);
  process.exitCode = 1;
});

child.on("exit", (code, signal) => {
  if (signal) {
    console.error(`Standalone server stopped by ${signal}`);
    process.exitCode = 1;
  } else {
    process.exitCode = code ?? 1;
  }
});

// Forward shutdown signals so Playwright can clean up the server.
for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => {
    if (!child.killed) {
      child.kill(signal);
    }
  });
}
