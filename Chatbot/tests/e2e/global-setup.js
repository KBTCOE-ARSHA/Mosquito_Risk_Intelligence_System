const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");

const PORT = 8765;

function delay(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function waitForServer(child) {
  const deadline = Date.now() + 120_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      throw new Error(`ARSHA E2E server exited before readiness (code ${child.exitCode}).`);
    }
    try {
      const response = await fetch(`http://127.0.0.1:${PORT}/health/live`);
      if (response.ok) return;
    } catch (_error) {
      // Expected while Uvicorn is importing and binding its socket.
    }
    await delay(250);
  }
  throw new Error("Timed out waiting for the ARSHA E2E server.");
}

async function serverAlreadyRunning() {
  try {
    const response = await fetch(`http://127.0.0.1:${PORT}/health/live`);
    return response.ok;
  } catch (_error) {
    return false;
  }
}

async function waitForExit(child, timeoutMs) {
  if (child.exitCode !== null) return true;
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), timeoutMs);
    child.once("exit", () => {
      clearTimeout(timer);
      resolve(true);
    });
  });
}

module.exports = async () => {
  if (await serverAlreadyRunning()) {
    throw new Error(`Port ${PORT} is already serving an application; refusing to reuse non-isolated state.`);
  }
  const projectRoot = path.resolve(__dirname, "..", "..");
  const stopFile = path.join(
    os.tmpdir(),
    `arsha-playwright-stop-${process.pid}-${Date.now()}`,
  );
  const child = spawn(process.env.ARSHA_TEST_PYTHON || "python", ["tests/e2e/server.py"], {
    cwd: projectRoot,
    env: {
      ...process.env,
      ARSHA_E2E_PORT: String(PORT),
      ARSHA_E2E_STOP_FILE: stopFile,
      PYTHONUNBUFFERED: "1",
    },
    shell: false,
    stdio: ["ignore", "inherit", "inherit"],
    windowsHide: true,
  });

  try {
    await waitForServer(child);
  } catch (error) {
    child.kill();
    throw error;
  }

  return async () => {
    try {
      await fs.writeFile(stopFile, "stop\n", "utf8");
      const exitedCleanly = await waitForExit(child, 10_000);
      if (!exitedCleanly && child.exitCode === null) child.kill();
    } finally {
      await fs.rm(stopFile, { force: true });
    }
  };
};
